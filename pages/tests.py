import json
from datetime import timedelta
from io import BytesIO

from django.contrib.auth.models import User
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .access import add_calendar_months, has_module_access
from .models import AnimalProfile, BusinessCardProfile, Page, PaymentPage, PremiumPlan, QRCodeIdentity, UserSubscription, Visit
from .models import PremiumModule, PremiumOffer, QRCodeModulePurchase, StudioBlock, StudioPage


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


class PremiumAccessTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='premium-owner', password='Secur3-pass-2026!')
        self.other_user = User.objects.create_user(username='other-owner', password='Secur3-pass-2026!')
        self.analytics = PremiumModule.objects.get(code=PremiumModule.Code.ANALYTICS)
        self.constructor = PremiumModule.objects.get(code=PremiumModule.Code.CONSTRUCTOR)

    def test_account_subscription_grants_module_then_expires(self):
        plan = PremiumPlan.objects.get(code=PremiumPlan.Code.CONSTRUCTOR)
        subscription = UserSubscription.objects.create(
            user=self.user,
            plan=plan,
            status=UserSubscription.Status.ACTIVE,
            acquisition_type=UserSubscription.AcquisitionType.TEST,
            ends_at=timezone.now() + timedelta(days=2),
        )
        self.assertTrue(has_module_access(self.user, 'constructor'))
        subscription.ends_at = timezone.now() - timedelta(minutes=1)
        subscription.save(update_fields=['ends_at'])
        self.assertTrue(has_module_access(self.user, 'constructor'))

    def test_qr_purchase_is_scoped_to_owner_and_qr(self):
        page = Page.objects.create(owner=self.user, name='QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        purchase = QRCodeModulePurchase.objects.create(
            owner=self.user,
            qr_code=page.qr_identity,
            module=self.analytics,
            status=QRCodeModulePurchase.Status.ACTIVE,
            acquisition_type=QRCodeModulePurchase.AcquisitionType.TEST,
        )
        self.assertTrue(has_module_access(self.user, 'analytics', page.qr_identity))
        self.assertFalse(has_module_access(self.other_user, 'analytics', page.qr_identity))
        purchase.ends_at = timezone.now() - timedelta(minutes=1)
        purchase.save(update_fields=['ends_at'])
        self.assertFalse(has_module_access(self.user, 'analytics', page.qr_identity))

    def test_constructor_is_free_for_registered_users(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('create_typed_page', args=[Page.PageType.BUSINESS_CARD]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(has_module_access(self.user, 'constructor'))

    def test_demo_activation_requires_allowed_account_and_creates_30_day_subscription(self):
        self.client.force_login(self.user)
        denied = self.client.post(reverse('activate_demo_premium'), {'plan_code': PremiumPlan.Code.ANALYTICS})
        self.assertRedirects(denied, reverse('analytics_overview'))
        self.assertFalse(UserSubscription.objects.filter(user=self.user).exists())

        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        response = self.client.post(reverse('activate_demo_premium'), {'plan_code': PremiumPlan.Code.ANALYTICS})
        self.assertRedirects(response, reverse('analytics_overview'))
        subscription = UserSubscription.objects.get(user=self.user)
        self.assertEqual(subscription.plan.code, PremiumPlan.Code.ANALYTICS)
        self.assertEqual(subscription.status, UserSubscription.Status.ACTIVE)
        self.assertFalse(subscription.auto_renew)
        self.assertGreaterEqual((subscription.ends_at - subscription.started_at).days, 29)
        self.assertContains(self.client.get(reverse('premium')), 'Загальна кількість сканувань')

    def test_demo_plan_change_closes_previous_subscription(self):
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        self.client.force_login(self.user)
        self.client.post(reverse('activate_demo_premium'), {'plan_code': PremiumPlan.Code.ANALYTICS})
        previous = UserSubscription.objects.get(user=self.user)
        self.client.post(reverse('activate_demo_premium'), {'plan_code': PremiumPlan.Code.ANALYTICS})
        previous.refresh_from_db()
        current = UserSubscription.objects.get(user=self.user, status=UserSubscription.Status.ACTIVE)
        self.assertEqual(previous.status, UserSubscription.Status.CANCELLED)
        self.assertEqual(current.plan.code, PremiumPlan.Code.ANALYTICS)

    def test_qr_offer_is_owner_scoped_and_uses_calendar_terms(self):
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        page = Page.objects.create(owner=self.user, name='Analytics QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        offer = PremiumOffer.objects.get(code='analytics-qr')
        self.client.force_login(self.user)
        response = self.client.post(reverse('activate_demo_premium'), {'offer_id': offer.pk, 'qr_code_id': page.qr_identity.pk})
        self.assertRedirects(response, reverse('analytics_overview'))
        purchase = QRCodeModulePurchase.objects.get(qr_code=page.qr_identity, module=self.analytics)
        self.assertEqual(purchase.offer_id, offer.pk)
        self.assertEqual(purchase.ends_at, add_calendar_months(purchase.started_at, 6))
        self.assertTrue(has_module_access(self.user, 'analytics', page.qr_identity))
        self.assertFalse(has_module_access(self.other_user, 'analytics', page.qr_identity))

    def test_analytics_offer_rejects_foreign_qr_and_constructor_is_free(self):
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        own_page = Page.objects.create(owner=self.user, name='Own QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        foreign_page = Page.objects.create(owner=self.other_user, name='Foreign QR', page_type=Page.PageType.REDIRECT, target_url='https://example.org', is_activated=True)
        offer = PremiumOffer.objects.get(code='analytics-qr')
        self.client.force_login(self.user)
        denied = self.client.post(reverse('activate_demo_premium'), {'offer_id': offer.pk, 'qr_code_id': foreign_page.qr_identity.pk})
        self.assertEqual(denied.status_code, 404)
        self.assertFalse(QRCodeModulePurchase.objects.filter(qr_code=foreign_page.qr_identity).exists())
        self.client.post(reverse('activate_demo_premium'), {'offer_id': offer.pk, 'qr_code_id': own_page.qr_identity.pk})
        analytics_purchase = QRCodeModulePurchase.objects.get(qr_code=own_page.qr_identity, module=self.analytics)
        self.assertEqual(analytics_purchase.ends_at, add_calendar_months(analytics_purchase.started_at, 6))
        self.assertTrue(has_module_access(self.user, 'constructor', own_page.qr_identity))

    def test_account_subscription_applies_to_new_qr_and_qr_purchase_survives_expiry(self):
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        self.client.force_login(self.user)
        account_offer = PremiumOffer.objects.get(code='analytics-account')
        self.client.post(reverse('activate_demo_premium'), {'offer_id': account_offer.pk})
        new_page = Page.objects.create(owner=self.user, name='New QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        self.assertTrue(has_module_access(self.user, 'analytics', new_page.qr_identity))
        subscription = UserSubscription.objects.get(user=self.user, status=UserSubscription.Status.ACTIVE)
        subscription.ends_at = timezone.now() - timedelta(minutes=1)
        subscription.save(update_fields=['ends_at'])
        self.assertFalse(has_module_access(self.user, 'analytics', new_page.qr_identity))
        qr_offer = PremiumOffer.objects.get(code='analytics-qr')
        self.client.post(reverse('activate_demo_premium'), {'offer_id': qr_offer.pk, 'qr_code_id': new_page.qr_identity.pk})
        self.assertTrue(has_module_access(self.user, 'analytics', new_page.qr_identity))

    def test_auto_renew_can_be_cancelled(self):
        plan = PremiumPlan.objects.get(code=PremiumPlan.Code.ANALYTICS)
        subscription = UserSubscription.objects.create(
            user=self.user,
            plan=plan,
            status=UserSubscription.Status.ACTIVE,
            acquisition_type=UserSubscription.AcquisitionType.TEST,
            ends_at=timezone.now() + timedelta(days=30),
            auto_renew=True,
        )
        self.client.force_login(self.user)
        response = self.client.post(reverse('cancel_auto_renew'))
        self.assertRedirects(response, reverse('premium'))
        subscription.refresh_from_db()
        self.assertFalse(subscription.auto_renew)

    def test_analytics_ui_hides_retired_constructor_and_business_offers(self):
        self.client.force_login(self.user)
        response = self.client.get(reverse('premium'))
        self.assertContains(response, 'Individual Analytics')
        self.assertContains(response, 'Account Analytics')
        self.assertNotContains(response, 'Constructor Premium')
        self.assertNotContains(response, 'Business Premium')
        overview = self.client.get(reverse('analytics_overview'))
        self.assertEqual(overview.status_code, 200)
        self.assertContains(overview, 'Аналітика')

    def test_retired_constructor_offer_cannot_be_demo_activated(self):
        self.user.is_staff = True
        self.user.save(update_fields=['is_staff'])
        offer = PremiumOffer.objects.get(code='constructor-account')
        self.client.force_login(self.user)
        response = self.client.post(reverse('activate_demo_premium'), {'offer_id': offer.pk})
        self.assertRedirects(response, reverse('analytics_overview'))
        self.assertFalse(UserSubscription.objects.filter(user=self.user).exists())


class QRActivationTests(TestCase):
    password = 'Secur3-pass-2026!'

    def test_dashboard_shows_three_product_actions(self):
        user = self.login()
        chooser = self.client.get(reverse('dashboard'))
        self.assertEqual(chooser.status_code, 200)
        self.assertContains(chooser, 'Кабінет')
        self.assertContains(chooser, 'Переадресація')
        self.assertContains(chooser, 'Сканувати новий QR')
        self.assertContains(chooser, 'Конструктор')
        self.assertContains(chooser, 'Створіть або підключіть')
        self.assertNotContains(chooser, 'Оберіть дію')
        self.assertNotContains(chooser, 'Активуйте сторінку')
        self.assertNotContains(chooser, 'Прив’язати чистий QR-код')
        self.assertRedirects(self.client.get(reverse('create_page')), reverse('dashboard'))

        for page_type in Page.PageType.values:
            form_page = self.client.get(reverse('create_typed_page', args=[page_type]))
            self.assertEqual(form_page.status_code, 200)
            self.assertContains(form_page, 'Зберегти')
        self.assertEqual(Page.objects.count(), 0)

    def test_studio_creation_exposes_qr_actions(self):
        user = self.login()
        response = self.client.post(reverse('create_studio_page'), {'name': 'Studio Business'})
        page = Page.objects.get(owner=user)
        self.assertRedirects(response, reverse('studio_editor', args=[page.id]))
        self.assertTrue(StudioPage.objects.filter(page=page).exists())
        editor = self.client.get(reverse('studio_editor', args=[page.id]))
        self.assertContains(editor, 'Згенерувати QR для цієї сторінки')
        self.assertContains(editor, 'Прив’язати до існуючого QR')
        self.assertContains(editor, 'Переглянути сторінку')

    def test_studio_can_be_created_from_clean_qr(self):
        user = self.login()
        identity = self.blank_qr()
        response = self.client.post(reverse('activate_studio_qr'), {'qr_url': f'http://testserver/p/{identity.slug}/'})
        self.assertEqual(response.status_code, 302)
        identity.refresh_from_db()
        self.assertEqual(identity.owner, user)
        self.assertIsNotNone(identity.page)
        self.assertEqual(identity.page.destination_type, Page.DestinationType.PAGE)
        self.assertTrue(StudioPage.objects.filter(page=identity.page).exists())

    def login(self, username='owner'):
        user = User.objects.create_user(username=username, password=self.password)
        self.client.login(username=username, password=self.password)
        return user

    def grant_plan(self, user, plan_code):
        return UserSubscription.objects.create(
            user=user,
            plan=PremiumPlan.objects.get(code=plan_code),
            status=UserSubscription.Status.ACTIVE,
            acquisition_type=UserSubscription.AcquisitionType.TEST,
        )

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
        user = self.login()
        self.grant_plan(user, PremiumPlan.Code.CONSTRUCTOR)
        response = self.client.get(reverse('create_typed_page', args=[Page.PageType.PAYMENT]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Створити: Payment Details')

    def test_all_types_can_be_created_directly_without_duplicates(self):
        user = self.login()
        self.grant_plan(user, PremiumPlan.Code.BUSINESS)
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
        self.grant_plan(user, PremiumPlan.Code.CONSTRUCTOR)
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

    def test_qr_management_changes_destination_without_changing_permanent_slug(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='Redirect QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com/old', is_activated=True)
        slug = page.slug
        permanent = reverse('open_page', args=[slug])
        response = self.client.post(reverse('manage_qr_code', args=[page.id]), {
            'name': 'Updated QR',
            'destination_type': Page.DestinationType.EXTERNAL,
            'target_url': 'https://example.com/new',
            'fallback_url': '',
        })
        self.assertRedirects(response, reverse('manage_qr_code', args=[page.id]))
        page.refresh_from_db()
        self.assertEqual(page.slug, slug)
        self.assertEqual(page.name, 'Updated QR')
        self.assertEqual(page.target_url, 'https://example.com/new')
        self.assertEqual(reverse('open_page', args=[page.slug]), permanent)
        self.assertRedirects(self.client.get(permanent), 'https://example.com/new', fetch_redirect_response=False)

        blank = self.client.post(reverse('manage_qr_code', args=[page.id]), {
            'name': 'Blank QR', 'destination_type': Page.DestinationType.BLANK,
            'target_url': '', 'fallback_url': '',
        })
        self.assertRedirects(blank, reverse('manage_qr_code', args=[page.id]))
        page.refresh_from_db()
        self.assertEqual(page.destination_type, Page.DestinationType.BLANK)
        self.assertEqual(page.slug, slug)
        self.assertEqual(self.client.get(permanent).status_code, 404)

    def test_qr_management_has_tabs_modules_and_real_analytics_filter(self):
        owner = self.login()
        self.grant_plan(owner, PremiumPlan.Code.ANALYTICS)
        page = Page.objects.create(owner=owner, name='Managed QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        management = self.client.get(reverse('manage_qr_code', args=[page.id]))
        self.assertContains(management, 'Основне')
        self.assertContains(management, 'Аналітика')
        self.assertContains(management, 'Конструктор')
        self.assertContains(management, 'Друк та NFC')
        self.assertContains(management, 'Налаштування')
        Visit.objects.create(page=page)
        old = Visit.objects.create(page=page)
        Visit.objects.filter(pk=old.pk).update(visited_at=timezone.now() - timedelta(days=10))
        analytics = self.client.get(reverse('page_analytics', args=[page.id]), {'from': (timezone.localdate() - timedelta(days=2)).isoformat(), 'to': timezone.localdate().isoformat()})
        self.assertContains(analytics, 'Статистика сканувань')
        self.assertEqual(analytics.context['analytics']['total'], 1)

    def test_qr_and_premium_models_are_available_in_admin(self):
        for model in (Page, QRCodeIdentity, Visit, PremiumModule, PremiumPlan, UserSubscription, QRCodeModulePurchase, StudioPage, StudioBlock):
            self.assertIn(model, admin.site._registry)

    def test_studio_saves_publishes_and_keeps_qr_slug(self):
        owner = self.login()
        self.grant_plan(owner, PremiumPlan.Code.CONSTRUCTOR)
        page = Page.objects.create(owner=owner, name='Studio QR', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        slug = page.slug
        editor = self.client.get(reverse('studio_editor', args=[page.id]))
        self.assertEqual(editor.status_code, 200)
        payload = {
            'title': 'Моя цифрова сторінка',
            'design': {'background': '#fffaf2', 'text': '#23120b'},
            'blocks': [
                {'type': 'heading', 'content': {'text': 'Вітаємо'}, 'style': {}, 'is_visible': True},
                {'type': 'text', 'content': {'text': 'Безпечний текст'}, 'style': {}, 'is_visible': True},
                {'type': 'button', 'content': {'label': 'Сайт', 'url': 'https://example.com'}, 'style': {}, 'is_visible': True},
            ],
        }
        response = self.client.post(reverse('studio_save', args=[page.id]), data=json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 200)
        studio_page = StudioPage.objects.get(page=page)
        self.assertEqual(studio_page.status, StudioPage.Status.DRAFT)
        self.assertEqual(studio_page.blocks.count(), 3)
        published = self.client.post(reverse('studio_publish', args=[page.id]), data='{}', content_type='application/json')
        self.assertEqual(published.status_code, 200)
        studio_page.refresh_from_db(); page.refresh_from_db()
        self.assertEqual(studio_page.status, StudioPage.Status.PUBLISHED)
        self.assertEqual(page.slug, slug)
        self.assertEqual(page.destination_type, Page.DestinationType.PAGE)
        public = self.client.get(reverse('open_page', args=[slug]))
        self.assertContains(public, 'Вітаємо')
        self.assertContains(public, 'Безпечний текст')

    def test_studio_requires_constructor_access_and_rejects_unsafe_button_url(self):
        owner = self.login()
        page = Page.objects.create(owner=owner, name='Locked Studio', page_type=Page.PageType.REDIRECT, target_url='https://example.com', is_activated=True)
        denied = self.client.get(reverse('studio_editor', args=[page.id]))
        self.assertEqual(denied.status_code, 200)
        self.grant_plan(owner, PremiumPlan.Code.CONSTRUCTOR)
        payload = {'title': 'Unsafe', 'design': {}, 'blocks': [{'type': 'button', 'content': {'label': 'X', 'url': 'javascript:alert(1)'}, 'style': {}, 'is_visible': True}]}
        response = self.client.post(reverse('studio_save', args=[page.id]), data=json.dumps(payload), content_type='application/json')
        self.assertEqual(response.status_code, 400)
        self.assertFalse(StudioBlock.objects.filter(studio_page__page=page).exists())

    def test_analytics_remain_available(self):
        owner = self.login()
        self.grant_plan(owner, PremiumPlan.Code.ANALYTICS)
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
