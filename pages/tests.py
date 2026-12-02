from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import AnimalProfile, BusinessCardProfile, Page, PaymentPage, QRCodeIdentity, Visit


class PhoneAuthTests(TestCase):
    def test_phone_code_creates_user_and_logs_in(self):
        response = self.client.post(reverse('login'), {'phone': '+380 67 123 45 67'})
        self.assertRedirects(response, reverse('phone_verify'))
        self.assertContains(self.client.get(reverse('phone_verify')), '380671234567')

        response = self.client.post(reverse('phone_verify'), {'code': '0000'})
        self.assertRedirects(response, reverse('dashboard'))
        self.assertTrue(User.objects.filter(username='phone_380671234567').exists())
        self.assertTrue(self.client.session.get('_auth_user_id'))

    def test_wrong_phone_code_does_not_log_in(self):
        self.client.post(reverse('login'), {'phone': '+380671234567'})
        response = self.client.post(reverse('phone_verify'), {'code': '1234'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Неправильний код')
        self.assertFalse(response.wsgi_request.user.is_authenticated)


class QRActivationTests(TestCase):
    password = 'Secur3-pass-2026!'

    def test_create_page_shows_types_and_links_directly_to_forms(self):
        self.login()
        chooser = self.client.get(reverse('create_page'))
        self.assertEqual(chooser.status_code, 200)
        self.assertContains(chooser, 'Створити сторінку')
        self.assertContains(chooser, 'Redirect')
        self.assertContains(chooser, 'Digital Business Card')
        self.assertContains(chooser, 'Animal ID')
        self.assertContains(chooser, 'Payment Details')
        self.assertNotContains(chooser, 'Активуйте сторінку')
        self.assertNotContains(chooser, 'Прив’язати чистий QR-код')

        for page_type in Page.PageType.values:
            form_page = self.client.get(reverse('create_typed_page', args=[page_type]))
            self.assertEqual(form_page.status_code, 200)
            self.assertContains(form_page, 'Зберегти')
        self.assertEqual(Page.objects.count(), 0)

    def login(self, username='owner'):
        user = User.objects.create_user(username=username, password=self.password)
        self.client.login(username=username, password=self.password)
        return user

    def blank_qr(self):
        return QRCodeIdentity.objects.create()

    def start_activation(self, identity):
        response = self.client.post(reverse('create_page'), {'qr_url': f'http://testserver/p/{identity.slug}/'})
        self.assertRedirects(response, reverse('select_page_type'))
        return response

    def confirm_type(self, page_type):
        response = self.client.post(reverse('confirm_page_type', args=[page_type]))
        self.assertRedirects(response, reverse('create_typed_page', args=[page_type]))

    def start_generated_page(self):
        response = self.client.post(reverse('create_new_qr_page'))
        self.assertRedirects(response, reverse('select_page_type'))

    def test_clean_qr_is_scanned_then_claimed_only_after_type_confirmation(self):
        user = self.login()
        identity = self.blank_qr()
        self.start_activation(identity)
        selector = self.client.get(reverse('select_page_type'))
        for label in ('Animal ID', 'Digital Business Card', 'Payment Details', 'Redirect'):
            self.assertContains(selector, label)
        self.confirm_type(Page.PageType.REDIRECT)
        response = self.client.post(reverse('create_typed_page', args=[Page.PageType.REDIRECT]), {'name': 'Відгуки', 'target_url': 'https://example.com/reviews'})
        self.assertRedirects(response, reverse('dashboard'))
        identity.refresh_from_db()
        page = identity.page
        self.assertEqual(identity.owner, user)
        self.assertEqual(page.page_type, Page.PageType.REDIRECT)
        self.assertTrue(page.is_activated)
        self.assertEqual(page.slug, identity.slug)
        self.assertRedirects(self.client.get(reverse('open_page', args=[identity.slug])), page.target_url, fetch_redirect_response=False)

    def test_page_can_be_created_first_and_receive_a_new_qr_code(self):
        user = self.login()
        self.start_generated_page()
        self.confirm_type(Page.PageType.REDIRECT)
        response = self.client.post(reverse('create_typed_page', args=[Page.PageType.REDIRECT]), {'name': 'New QR', 'target_url': 'https://example.com/new'})
        self.assertRedirects(response, reverse('dashboard'))
        page = Page.objects.get(owner=user)
        self.assertTrue(page.is_activated)
        self.assertEqual(page.qr_identity.owner, user)
        self.assertEqual(page.qr_identity.page, page)

    def test_unknown_or_already_claimed_qr_cannot_be_activated(self):
        self.login()
        unknown = self.client.post(reverse('create_page'), {'qr_url': 'http://testserver/p/NotOurs1/'})
        self.assertIn('qr_url', unknown.context['form'].errors)
        identity = self.blank_qr()
        owner = User.objects.create_user(username='first-owner', password=self.password)
        page = Page.objects.create(owner=owner, slug=identity.slug, name='First', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        identity.owner, identity.page = owner, page
        identity.save(update_fields=['owner', 'page'])
        claimed = self.client.post(reverse('create_page'), {'qr_url': f'http://testserver/p/{identity.slug}/'})
        self.assertIn('qr_url', claimed.context['form'].errors)

    def test_direct_form_does_not_require_type_confirmation(self):
        self.login()
        response = self.client.get(reverse('create_typed_page', args=[Page.PageType.PAYMENT]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Створити: Payment Details')

    def test_all_types_can_be_created_directly_without_duplicates(self):
        user = self.login()
        scenarios = [
            (Page.PageType.REDIRECT, {'name': 'Redirect', 'target_url': 'https://example.com/redirect'}),
            (Page.PageType.BUSINESS_CARD, {'name': 'Card'}),
            (Page.PageType.ANIMAL, {'pet_name': 'Rex', 'species': 'Dog', 'owner_name': 'Olena', 'contact_phone': '+380501234567'}),
            (Page.PageType.PAYMENT, {'payment_title': 'Payment', 'recipient_name': 'Iryna', 'iban': 'UA123456789012345678901234567'}),
        ]
        for page_type, data in scenarios:
            response = self.client.get(reverse('create_typed_page', args=[page_type]))
            self.assertEqual(response.status_code, 200)
            response = self.client.post(reverse('create_typed_page', args=[page_type]), data)
            self.assertRedirects(response, reverse('dashboard'))
        self.assertEqual(Page.objects.filter(owner=user).count(), 4)
        self.assertEqual(QRCodeIdentity.objects.filter(owner=user).count(), 4)

    def test_business_card_animal_and_payment_have_own_forms_and_templates(self):
        user = self.login()
        scenarios = [
            (Page.PageType.BUSINESS_CARD, {'name': 'Klen', 'instagram': 'https://instagram.com/klen'}, BusinessCardProfile, 'Klen'),
            (Page.PageType.ANIMAL, {'pet_name': 'Rex', 'species': 'Dog', 'owner_name': 'Olena', 'contact_phone': '+380501234567'}, AnimalProfile, 'Rex'),
            (Page.PageType.PAYMENT, {'payment_title': 'Payment', 'recipient_name': 'Iryna', 'iban': 'UA123456789012345678901234567'}, PaymentPage, 'Payment'),
        ]
        for page_type, data, model, content in scenarios:
            identity = self.blank_qr()
            self.start_activation(identity)
            self.confirm_type(page_type)
            response = self.client.post(reverse('create_typed_page', args=[page_type]), data)
            self.assertRedirects(response, reverse('dashboard'))
            identity.refresh_from_db()
            self.assertEqual(identity.owner, user)
            self.assertTrue(model.objects.filter(page=identity.page).exists())
            self.assertContains(self.client.get(reverse('open_page', args=[identity.slug])), content)

    def test_type_owner_and_slug_are_immutable_on_the_server(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='Card', page_type=Page.PageType.BUSINESS_CARD, is_activated=True)
        page.page_type = Page.PageType.PAYMENT
        with self.assertRaises(ValidationError): page.save()
        page.refresh_from_db()
        page.owner = User.objects.create_user(username='other', password=self.password)
        with self.assertRaises(ValidationError): page.save()
        page.refresh_from_db(); page.slug = 'Changed1'
        with self.assertRaises(ValidationError): page.save()
        with self.assertRaises(ValidationError): Page.objects.filter(pk=page.pk).update(page_type=Page.PageType.PAYMENT)

    def test_deleted_page_keeps_identity_and_qr_cannot_be_reused(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        slug, identity = page.slug, page.qr_identity
        self.client.post(reverse('delete_page', args=[page.id]))
        identity.refresh_from_db()
        self.assertIsNone(identity.page)
        self.assertEqual(identity.owner, owner)
        replacement = Page(owner=owner, name='Reuse', slug=slug, page_type=Page.PageType.REDIRECT, target_url='https://example.com')
        with self.assertRaises(ValidationError): replacement.save()

    def test_edit_keeps_type_slug_and_permanent_qr(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='Old', page_type=Page.PageType.REDIRECT, target_url='https://example.com/old', is_activated=True)
        slug = page.slug
        response = self.client.post(reverse('edit_page', args=[page.id]), {'name': 'New', 'target_url': 'https://example.com/new', 'page_type': 'payment'})
        self.assertRedirects(response, reverse('dashboard'))
        page.refresh_from_db()
        self.assertEqual((page.slug, page.page_type, page.target_url), (slug, Page.PageType.REDIRECT, 'https://example.com/new'))

    def test_qr_download_uses_permanent_url_and_visits_are_recorded(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='Stats', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        management = self.client.get(reverse('manage_qr_code', args=[page.id]))
        self.assertContains(management, f'http://testserver/p/{page.slug}/')
        response = self.client.get(reverse('download_qr_code', args=[page.id]))
        self.assertEqual(Image.open(BytesIO(b''.join(response.streaming_content))).size, (512, 512))
        self.client.get(reverse('open_page', args=[page.slug]))
        self.assertEqual(Visit.objects.filter(page=page).count(), 1)

    def test_analytics_remain_available(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='Stats', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        Visit.objects.create(page=page)
        old = Visit.objects.create(page=page)
        Visit.objects.filter(pk=old.pk).update(visited_at=timezone.now() - timedelta(days=31))
        response = self.client.get(reverse('page_analytics', args=[page.id]))
        self.assertEqual(response.context['analytics']['total'], 2)
        self.assertEqual(response.context['analytics']['last_30_days'], 1)

    @override_settings(DEBUG=False)
    def test_404_page(self):
        self.assertContains(self.client.get('/unknown/'), 'Сторінку не знайдено', status_code=404)
