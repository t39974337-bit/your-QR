import json
import re
from io import BytesIO
from datetime import date
from math import ceil
from urllib.parse import urlencode

import qrcode
from PIL import Image
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, HttpResponseRedirect, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.db import transaction
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from urllib.parse import urlparse

from .analytics import analytics_summary, parse_user_agent
from .access import activate_demo_offer, active_subscription, current_plan, demo_payment_allowed, has_module_access, module_access, qr_module_statuses
from .forms import AnimalProfileForm, BusinessCardForm, PaymentPageForm, PhoneCodeForm, PhoneRequestForm, QRActivationForm, QRCodeManagementForm, QRCodeOptionsForm, RedirectPageForm
from .models import AnimalProfile, BusinessCardProfile, ConstructorSettings, Page, PaymentPage, PremiumModule, PremiumOffer, PremiumPlan, QRCodeIdentity, StudioBlock, StudioPage, Visit


DEMO_PHONE_CODE = '0000'


def phone_login(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    form = PhoneRequestForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        request.session['pending_phone'] = form.cleaned_data['phone']
        messages.info(request, 'Код підтвердження відправлено. У демо-режимі використайте 0000.')
        return redirect('phone_verify')
    return render(request, 'pages/register.html', {'form': form})


def phone_verify(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    phone = request.session.get('pending_phone')
    if not phone:
        return redirect('login')
    form = PhoneCodeForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        if form.cleaned_data['code'] != DEMO_PHONE_CODE:
            form.add_error('code', 'Неправильний код. У демо-режимі введіть 0000.')
        else:
            username = f'phone_{phone.lstrip("+")}'
            user, created = User.objects.get_or_create(username=username)
            if created:
                user.set_unusable_password()
                user.save(update_fields=['password'])
            login(request, user, backend='django.contrib.auth.backends.ModelBackend')
            request.session.pop('pending_phone', None)
            messages.success(request, 'Ви увійшли в акаунт.')
            return redirect('dashboard')
    return render(request, 'pages/phone_verify.html', {'form': form, 'phone': phone})


def custom_404(request, exception):
    return render(request, 'pages/404.html', status=404)


@login_required
def premium(request):
    plan = PremiumPlan.objects.filter(code=PremiumPlan.Code.ANALYTICS, is_active=True).prefetch_related('modules', 'offers').first()
    qr_codes = QRCodeIdentity.objects.filter(owner=request.user).select_related('page')
    offers = [offer for offer in (plan.offers.all() if plan else []) if offer.is_active]
    account_offer = next((offer for offer in offers if offer.scope == PremiumOffer.Scope.ACCOUNT), None)
    qr_offer = next((offer for offer in offers if offer.scope == PremiumOffer.Scope.QR), None)
    for offer in offers:
        offer.display_price = f'{offer.price} {offer.currency}' if offer.price is not None else 'Ціну буде визначено'
        offer.term_label = '30 днів для всіх QR-кодів' if offer.scope == PremiumOffer.Scope.ACCOUNT else '6 календарних місяців для одного QR-коду'
    subscription = active_subscription(request.user)
    days_left = None
    if subscription and subscription.ends_at:
        days_left = max(0, ceil((subscription.ends_at - timezone.now()).total_seconds() / 86400))
    return render(request, 'pages/premium.html', {
        'plan': plan,
        'account_offer': account_offer,
        'qr_offer': qr_offer,
        'analytics_access': module_access(request.user, PremiumModule.Code.ANALYTICS),
        'subscription': subscription,
        'days_left': days_left,
        'demo_payment_enabled': demo_payment_allowed(request.user),
        'qr_codes': qr_codes,
    })


@login_required
def analytics_overview(request):
    qr_codes = QRCodeIdentity.objects.filter(owner=request.user).select_related('page')
    analytics_items = []
    for qr in qr_codes:
        access = module_access(request.user, PremiumModule.Code.ANALYTICS, qr)
        if access['allowed']:
            visits = Visit.objects.filter(page=qr.page) if qr.page_id else Visit.objects.none()
            analytics_items.append({'qr': qr, 'access': access, 'visits': visits, 'total': visits.count()})
    account_access = module_access(request.user, PremiumModule.Code.ANALYTICS)
    return render(request, 'pages/analytics_overview.html', {
        'analytics_items': analytics_items,
        'account_access': account_access,
        'total_scans': sum(item['total'] for item in analytics_items),
        'qr_count': len(analytics_items),
    })


@login_required
@require_POST
def activate_demo_premium(request):
    offer_id = request.POST.get('offer_id')
    offer = PremiumOffer.objects.select_related('plan').filter(
        pk=offer_id,
        is_active=True,
        plan__is_active=True,
    ).first() if offer_id else None
    if offer is None:
        plan_code = request.POST.get('plan_code')
        plan = get_object_or_404(PremiumPlan, code=plan_code, is_active=True)
        offer = plan.offers.filter(scope=PremiumOffer.Scope.ACCOUNT, is_active=True).first()
    if offer is None or offer.plan.code != PremiumPlan.Code.ANALYTICS:
        messages.error(request, 'Цей варіант підключення недоступний.')
        return redirect('analytics_overview')
    if not demo_payment_allowed(request.user):
        messages.error(request, 'Demo-активація вимкнена для цього акаунта. Потрібне підтвердження оплати.')
        return redirect('analytics_overview')
    qr_identity = None
    if offer.scope == PremiumOffer.Scope.QR:
        qr_id = request.POST.get('qr_code_id')
        qr_identity = get_object_or_404(QRCodeIdentity, pk=qr_id, owner=request.user)
    result = activate_demo_offer(request.user, offer, qr_identity)
    if result is None:
        messages.error(request, 'Не вдалося активувати підписку.')
    else:
        target = 'для вибраного QR-коду' if offer.scope == PremiumOffer.Scope.QR else 'для всіх QR-кодів акаунта'
        messages.success(request, f'Тариф «{offer.plan.name}» активовано {target}.')
    next_path = request.POST.get('next')
    if next_path and url_has_allowed_host_and_scheme(next_path, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(next_path)
    return redirect('analytics_overview')


@login_required
@require_POST
def cancel_auto_renew(request):
    subscription = active_subscription(request.user)
    if not subscription:
        messages.info(request, 'Активної підписки немає.')
    elif subscription.auto_renew:
        subscription.auto_renew = False
        subscription.save(update_fields=['auto_renew'])
        messages.success(request, 'Автопродовження скасовано. Доступ залишиться до дати завершення.')
    else:
        messages.info(request, 'Автопродовження вже вимкнене.')
    return redirect('premium')


@login_required
def qr_library(request):
    qr_codes = QRCodeIdentity.objects.filter(owner=request.user).select_related('page')
    qr_items = [{'qr': qr, 'modules': qr_module_statuses(request.user, qr)} for qr in qr_codes]
    return render(request, 'pages/qr_library.html', {'qr_codes': qr_codes, 'qr_items': qr_items})


@login_required
def dashboard(request):
    pages = request.user.pages.filter(is_activated=True).prefetch_related('visits')
    visits = Visit.objects.filter(page__owner=request.user)
    return render(request, 'pages/dashboard.html', {'pages': pages, 'analytics': analytics_summary(visits), 'analytics_access': module_access(request.user, PremiumModule.Code.ANALYTICS)})


PAGE_TYPE_FORMS = {
    Page.PageType.REDIRECT: RedirectPageForm,
    Page.PageType.BUSINESS_CARD: BusinessCardForm,
    Page.PageType.ANIMAL: AnimalProfileForm,
    Page.PageType.PAYMENT: PaymentPageForm,
}

TYPE_CONFIG = {
    Page.PageType.REDIRECT: {'title': 'Redirect', 'purpose': Page.Purpose.CUSTOM_REDIRECT, 'description': 'Одразу відкриває задане зовнішнє посилання.'},
    Page.PageType.BUSINESS_CARD: {'title': 'Digital Business Card', 'purpose': Page.Purpose.BUSINESS_CARD, 'description': 'Публічна картка з контактами, описом і посиланнями.'},
    Page.PageType.ANIMAL: {'title': 'Animal ID', 'purpose': Page.Purpose.ANIMAL_ID, 'description': 'Ідентифікаційна сторінка домашньої тварини.'},
    Page.PageType.PAYMENT: {'title': 'Payment Details', 'purpose': Page.Purpose.PAYMENT_DETAILS, 'description': 'Публічні реквізити та посилання для оплати.'},
}


def save_type_specific_page(page, data, files):
    if page.page_type == Page.PageType.BUSINESS_CARD:
        page.name = data['name']
        page.save(update_fields=['name', 'updated_at'])
        BusinessCardProfile.objects.create(page=page, **{field: data[field] for field in (
            'description', 'instagram', 'telegram', 'facebook', 'tiktok', 'youtube', 'github', 'website',
            'contact_phone', 'contact_email', 'address'
        )}, profile_image=files.get('profile_image'))
    elif page.page_type == Page.PageType.ANIMAL:
        page.name = data['pet_name']
        page.save(update_fields=['name', 'updated_at'])
        AnimalProfile.objects.create(page=page, **{field: data[field] for field in (
            'pet_name', 'species', 'description', 'owner_name', 'contact_phone', 'contact_info',
            'additional_notes', 'show_owner_name', 'show_contact_phone', 'show_contact_info'
        )}, photo=files.get('photo'))
    elif page.page_type == Page.PageType.PAYMENT:
        page.name = data['payment_title']
        page.save(update_fields=['name', 'updated_at'])
        PaymentPage.objects.create(page=page, **data)


@login_required
def create_page(request):
    form = QRActivationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        parsed = urlparse(form.cleaned_data['qr_url'])
        path_parts = parsed.path.strip('/').split('/')
        if len(path_parts) != 2 or path_parts[0] != 'p':
            form.add_error('qr_url', 'Відскануйте QR-код StoatQR з адресою /p/<slug>/.')
        else:
            identity = QRCodeIdentity.objects.filter(slug=path_parts[1]).first()
            if identity is None:
                form.add_error('qr_url', 'Цей QR-код не належить StoatQR.')
            elif not identity.is_available:
                form.add_error('qr_url', 'Цей QR-код уже активовано та його не можна прив’язати повторно.')
            else:
                request.session['pending_qr_identity_id'] = identity.id
                request.session['activation_mode'] = 'scanned'
                request.session.pop('confirmed_page_type', None)
                return redirect('select_page_type')
    if request.method == 'GET':
        return redirect('dashboard')
    return render(request, 'pages/activate_qr.html', {'form': form, 'types': TYPE_CONFIG})


@login_required
def create_studio_page(request):
    if request.method == 'POST':
        name = (request.POST.get('name') or 'Нова сторінка').strip()[:120] or 'Нова сторінка'
        with transaction.atomic():
            page = Page.objects.create(owner=request.user, name=name, page_type=Page.PageType.REDIRECT, purpose=Page.Purpose.CUSTOM_REDIRECT, destination_type=Page.DestinationType.PAGE, is_activated=True)
            StudioPage.objects.create(page=page, title=name)
        return redirect('studio_editor', page_id=page.id)
    return render(request, 'pages/studio_create.html')


@login_required
def activate_studio_qr(request):
    form = QRActivationForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        parsed = urlparse(form.cleaned_data['qr_url'])
        path_parts = parsed.path.strip('/').split('/')
        identity = QRCodeIdentity.objects.filter(slug=path_parts[-1] if path_parts else '').first() if len(path_parts) == 2 and path_parts[0] == 'p' else None
        if identity is None:
            form.add_error('qr_url', 'Введіть постійне посилання StoatQR у форматі /p/<slug>/.')
        elif not identity.is_available:
            form.add_error('qr_url', 'Цей QR-код уже активовано та його не можна прив’язати повторно.')
        else:
            with transaction.atomic():
                identity = QRCodeIdentity.objects.select_for_update().get(pk=identity.pk)
                if not identity.is_available:
                    form.add_error('qr_url', 'Цей QR-код уже активовано.')
                else:
                    page = Page.objects.create(owner=request.user, name='Нова сторінка', slug=identity.slug, page_type=Page.PageType.REDIRECT, purpose=Page.Purpose.CUSTOM_REDIRECT, destination_type=Page.DestinationType.PAGE, is_activated=True)
                    StudioPage.objects.create(page=page, title=page.name)
                    return redirect('studio_editor', page_id=page.id)
    return render(request, 'pages/studio_activate_qr.html', {'form': form})


def pending_qr_identity(request, *, lock=False):
    identity_id = request.session.get('pending_qr_identity_id')
    queryset = QRCodeIdentity.objects
    if lock:
        queryset = queryset.select_for_update()
    return queryset.filter(pk=identity_id, owner__isnull=True, page__isnull=True).first()


@login_required
@require_POST
def create_new_qr_page(request):
    request.session['activation_mode'] = 'generated'
    request.session.pop('pending_qr_identity_id', None)
    request.session.pop('confirmed_page_type', None)
    return redirect('select_page_type')


@login_required
def select_page_type(request):
    mode = request.session.get('activation_mode')
    if mode == 'scanned' and pending_qr_identity(request) is None:
        messages.error(request, 'Відсканований QR-код уже недоступний. Відскануйте інший код.')
        return redirect('create_page')
    if mode not in ('scanned', 'generated'):
        messages.error(request, 'Оберіть спосіб створення сторінки.')
        return redirect('create_page')
    return render(request, 'pages/page_type_select.html', {'types': TYPE_CONFIG, 'activation_mode': mode})


@login_required
def confirm_page_type(request, page_type):
    config = TYPE_CONFIG.get(page_type)
    mode = request.session.get('activation_mode')
    if config is None or mode not in ('scanned', 'generated') or (mode == 'scanned' and pending_qr_identity(request) is None):
        return redirect('create_page')
    if request.method == 'POST':
        request.session['confirmed_page_type'] = page_type
        return redirect('create_typed_page', page_type=page_type)
    return render(request, 'pages/confirm_page_type.html', {'page_type': page_type, 'config': config, 'activation_mode': mode})


@login_required
def create_typed_page(request, page_type):
    config = TYPE_CONFIG.get(page_type)
    form_class = PAGE_TYPE_FORMS.get(page_type)
    mode = request.session.get('activation_mode')
    if config is None or form_class is None:
        return redirect('create_page')
    # Direct selection from the simplified create page starts a new generated QR flow.
    # A scanned QR flow, when initiated by a future QR-pack UI, keeps its session mode.
    if mode not in ('scanned', 'generated'):
        if request.method == 'GET':
            mode = 'generated'
            request.session['activation_mode'] = mode
            request.session.pop('pending_qr_identity_id', None)
            request.session.pop('confirmed_page_type', None)
        else:
            return redirect('create_page')
    qr_identity = pending_qr_identity(request) if mode == 'scanned' else None
    form = form_class(request.POST or None, request.FILES or None)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            identity = pending_qr_identity(request, lock=True) if mode == 'scanned' else None
            if mode == 'scanned' and identity is None:
                form.add_error(None, 'Цей QR-код уже активовано. Відскануйте інший чистий QR-код.')
            else:
                if page_type == Page.PageType.REDIRECT:
                    page = form.save(commit=False)
                    page.owner = request.user
                    page.page_type = page_type
                    page.purpose = config['purpose']
                    page.destination_type = Page.DestinationType.EXTERNAL
                    if identity:
                        page.slug = identity.slug
                    page.is_activated = True
                    page.save()
                else:
                    page_kwargs = {'owner': request.user, 'page_type': page_type, 'purpose': config['purpose'], 'destination_type': Page.DestinationType.PAGE, 'name': 'Нова сторінка', 'is_activated': True}
                    if identity:
                        page_kwargs['slug'] = identity.slug
                    page = Page.objects.create(**page_kwargs)
                    save_type_specific_page(page, form.cleaned_data, request.FILES)
                if identity:
                    identity.owner = request.user
                    identity.page = page
                    identity.save(update_fields=['owner', 'page'])
                request.session.pop('pending_qr_identity_id', None)
                request.session.pop('confirmed_page_type', None)
                request.session.pop('activation_mode', None)
                messages.success(request, 'Сторінку активовано. Тип, постійне посилання та QR-код зафіксовано.')
                return redirect('dashboard')
    return render(request, 'pages/page_form.html', {'form': form, 'title': f"Створити: {config['title']}", 'page_type': page_type})


@login_required
def edit_page(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True)
    form_class = PAGE_TYPE_FORMS[page.page_type]
    profile = None
    if page.page_type == Page.PageType.BUSINESS_CARD:
        profile = page.business_card
    elif page.page_type == Page.PageType.ANIMAL:
        profile = page.animal_profile
    elif page.page_type == Page.PageType.PAYMENT:
        profile = page.payment_details
    if request.method == 'POST':
        form = form_class(request.POST, request.FILES, instance=page) if page.page_type == Page.PageType.REDIRECT else form_class(request.POST, request.FILES)
        if form.is_valid():
            if page.page_type == Page.PageType.REDIRECT:
                form.save()
            else:
                data = form.cleaned_data
                if page.page_type == Page.PageType.BUSINESS_CARD:
                    page.name = data['name']
                    for field in ('description', 'instagram', 'telegram', 'facebook', 'tiktok', 'youtube', 'github', 'website', 'contact_phone', 'contact_email', 'address'):
                        setattr(profile, field, data[field])
                    if data.get('profile_image'):
                        profile.profile_image = data['profile_image']
                elif page.page_type == Page.PageType.ANIMAL:
                    page.name = data['pet_name']
                    for field in ('pet_name', 'species', 'description', 'owner_name', 'contact_phone', 'contact_info', 'additional_notes', 'show_owner_name', 'show_contact_phone', 'show_contact_info'):
                        setattr(profile, field, data[field])
                    if data.get('photo'):
                        profile.photo = data['photo']
                else:
                    page.name = data['payment_title']
                    for field, value in data.items():
                        setattr(profile, field, value)
                page.save(update_fields=['name', 'updated_at'])
                profile.save()
            messages.success(request, 'Вміст сторінки оновлено. Тип, постійне посилання та QR-код не змінилися.')
            return redirect('dashboard')
    else:
        if page.page_type == Page.PageType.REDIRECT:
            form = form_class(instance=page)
        elif page.page_type == Page.PageType.BUSINESS_CARD:
            form = form_class(initial={'name': page.name, **{field: getattr(profile, field) for field in ('description', 'instagram', 'telegram', 'facebook', 'tiktok', 'youtube', 'github', 'website', 'contact_phone', 'contact_email', 'address')}})
        else:
            form = form_class(initial={field: getattr(profile, field) for field in form_class.base_fields if field != 'photo'})
    return render(request, 'pages/page_form.html', {'form': form, 'title': f'Редагувати: {page.get_page_type_display()}', 'page': page, 'page_type': page.page_type})


@login_required
@require_POST
def deactivate_page(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user)
    page.is_active = False
    page.save(update_fields=['is_active', 'updated_at'])
    messages.success(request, 'Сторінку деактивовано.')
    return redirect('dashboard')


@login_required
@require_POST
def delete_page(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user)
    page.delete()
    messages.success(request, 'Сторінку видалено. Її QR-код назавжди залишається закріпленим за вашим обліковим записом.')
    return redirect('dashboard')


def permanent_url(request, page):
    return request.build_absolute_uri(reverse('open_page', kwargs={'slug': page.slug}))


ERROR_CORRECTION_LEVELS = {'L': qrcode.constants.ERROR_CORRECT_L, 'M': qrcode.constants.ERROR_CORRECT_M, 'Q': qrcode.constants.ERROR_CORRECT_Q, 'H': qrcode.constants.ERROR_CORRECT_H}
DEFAULT_QR_OPTIONS = {'size': 512, 'error_correction': 'M'}


def qr_options_from_request(request):
    form = QRCodeOptionsForm(request.GET or None)
    return (form, form.cleaned_data) if form.is_valid() else (form, DEFAULT_QR_OPTIONS)


def qr_image(url, *, size=512, error_correction='M'):
    code = qrcode.QRCode(error_correction=ERROR_CORRECTION_LEVELS[error_correction], box_size=10, border=4)
    code.add_data(url)
    code.make(fit=True)
    return code.make_image(fill_color='#111827', back_color='white').convert('RGB').resize((size, size), Image.Resampling.NEAREST)


def validate_qr_destination(request, page, url):
    if url != permanent_url(request, page) or page.target_url == url:
        raise ValueError('QR-код має містити лише постійне посилання сторінки.')


def qr_response(request, page, as_attachment=False):
    _, options = qr_options_from_request(request)
    url = permanent_url(request, page)
    validate_qr_destination(request, page, url)
    buffer = BytesIO()
    qr_image(url, **options).save(buffer, format='PNG')
    buffer.seek(0)
    response = FileResponse(buffer, content_type='image/png')
    if as_attachment:
        response['Content-Disposition'] = f'attachment; filename="stoatqr-{page.slug}.png"'
    return response


@login_required
def qr_code(request, page_id):
    return qr_response(request, get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True))


@login_required
def manage_qr_code(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True)
    if request.method == 'POST':
        management_form = QRCodeManagementForm(request.POST, instance=page)
        if management_form.is_valid():
            management_form.save()
            messages.success(request, 'Налаштування QR-коду збережено. Постійна адреса не змінилася.')
            return redirect('manage_qr_code', page_id=page.id)
    else:
        management_form = QRCodeManagementForm(instance=page)
    form, options = qr_options_from_request(request)
    query = urlencode(options)
    analytics_access = module_access(request.user, PremiumModule.Code.ANALYTICS, page.qr_identity)
    analytics_plan = PremiumPlan.objects.filter(code=PremiumPlan.Code.ANALYTICS, is_active=True).prefetch_related('offers').first()
    analytics_offers = [offer for offer in (analytics_plan.offers.all() if analytics_plan else []) if offer.is_active]
    analytics_account_offer = next((offer for offer in analytics_offers if offer.scope == PremiumOffer.Scope.ACCOUNT), None)
    analytics_qr_offer = next((offer for offer in analytics_offers if offer.scope == PremiumOffer.Scope.QR), None)
    for offer in (analytics_account_offer, analytics_qr_offer):
        if offer:
            offer.display_price = f'{offer.price} {offer.currency}' if offer.price is not None else 'Ціну буде визначено'
            offer.term_label = '30 днів для всіх QR-кодів' if offer.scope == PremiumOffer.Scope.ACCOUNT else '6 календарних місяців для цього QR-коду'
    return render(request, 'pages/qr_manage.html', {
        'page': page,
        'form': form,
        'management_form': management_form,
        'analytics_access': analytics_access,
        'analytics_account_offer': analytics_account_offer,
        'analytics_qr_offer': analytics_qr_offer,
        'analytics_demo_enabled': demo_payment_allowed(request.user),
        'permanent_url': permanent_url(request, page),
        'preview_url': f"{reverse('qr_code', args=[page.id])}?{query}",
        'download_url': f"{reverse('download_qr_code', args=[page.id])}?{query}",
        'print_url': f"{reverse('print_qr_code', args=[page.id])}?{query}",
    })


@login_required
def download_qr_code(request, page_id):
    return qr_response(request, get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True), as_attachment=True)


@login_required
def print_qr_code(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True)
    _, options = qr_options_from_request(request)
    return render(request, 'pages/qr_print.html', {'page': page, 'permanent_url': permanent_url(request, page), 'preview_url': f"{reverse('qr_code', args=[page.id])}?{urlencode(options)}"})


@login_required
def page_analytics(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True)
    if not has_module_access(request.user, 'analytics', page.qr_identity):
        return render(request, 'pages/premium_unavailable.html', {'page': page, 'module_code': 'analytics'}, status=402)
    visits = page.visits.all()
    start_date = request.GET.get('from')
    end_date = request.GET.get('to')
    try:
        start_date = date.fromisoformat(start_date) if start_date else None
    except ValueError:
        start_date = None
    try:
        end_date = date.fromisoformat(end_date) if end_date else None
    except ValueError:
        end_date = None
    filtered_visits = visits
    if start_date:
        filtered_visits = filtered_visits.filter(visited_at__date__gte=start_date)
    if end_date:
        filtered_visits = filtered_visits.filter(visited_at__date__lte=end_date)
    return render(request, 'pages/page_analytics.html', {
        'page': page,
        'analytics': analytics_summary(filtered_visits, chart_start=start_date, chart_end=end_date),
        'recent_visits': filtered_visits[:20],
        'date_from': start_date.isoformat() if start_date else '',
        'date_to': end_date.isoformat() if end_date else '',
        'manage_url': reverse('manage_qr_code', args=[page.id]),
    })


def _studio_page_for_user(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True)
    if not has_module_access(request.user, 'constructor', page.qr_identity):
        return page, None
    settings_obj, _ = ConstructorSettings.objects.get_or_create(pk=1)
    if not settings_obj.is_enabled:
        return page, None
    studio_page, _ = StudioPage.objects.get_or_create(page=page, defaults={'title': page.name})
    return page, studio_page


def _studio_block_payload(request, block):
    image_url = block.content.get('image_url', '') if isinstance(block.content, dict) else ''
    if block.image_file:
        image_url = block.image_file.url
    return {
        'id': block.pk,
        'type': block.block_type,
        'content': block.content or {},
        'style': block.style or {},
        'position': block.position,
        'is_visible': block.is_visible,
        'image_url': image_url,
    }


def _studio_snapshot(request, studio_page):
    return [_studio_block_payload(request, block) for block in studio_page.blocks.filter(is_visible=True)]


@login_required
def studio_editor(request, page_id):
    page, studio_page = _studio_page_for_user(request, page_id)
    if studio_page is None:
        return render(request, 'pages/premium_unavailable.html', {'page': page, 'module_code': 'constructor'}, status=402)
    blocks = list(studio_page.blocks.all())
    return render(request, 'pages/studio_editor.html', {
        'page': page,
        'studio_page': studio_page,
        'blocks': [_studio_block_payload(request, block) for block in blocks],
        'block_types': [
            ('heading', 'Заголовок'), ('text', 'Текст'), ('image', 'Зображення'), ('button', 'Кнопка'),
        ],
        'max_blocks': ConstructorSettings.objects.get(pk=1).max_blocks,
    })


@login_required
@require_POST
def studio_save(request, page_id):
    page, studio_page = _studio_page_for_user(request, page_id)
    if studio_page is None:
        return JsonResponse({'error': 'Constructor Premium недоступний.'}, status=403)
    try:
        payload = json.loads(request.body.decode('utf-8'))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Некоректні дані.'}, status=400)
    blocks = payload.get('blocks', [])
    settings_obj = ConstructorSettings.objects.get(pk=1)
    if not isinstance(blocks, list) or len(blocks) > settings_obj.max_blocks:
        return JsonResponse({'error': f'Максимум блоків: {settings_obj.max_blocks}.'}, status=400)
    design = payload.get('design') if isinstance(payload.get('design'), dict) else {}
    for key in ('background', 'text', 'accent'):
        if key in design and design[key] and not re.fullmatch(r'#[0-9a-fA-F]{6}', str(design[key])):
            return JsonResponse({'error': 'Колір дизайну має бути у форматі HEX.'}, status=400)
    allowed_types = {choice for choice, _ in StudioBlock.BlockType.choices}
    with transaction.atomic():
        existing = {block.pk: block for block in studio_page.blocks.all()}
        retained = set()
        for position, raw in enumerate(blocks):
            if not isinstance(raw, dict) or raw.get('type') not in allowed_types:
                return JsonResponse({'error': 'Невідомий тип блоку.'}, status=400)
            block_id = raw.get('id')
            block = existing.get(int(block_id)) if str(block_id).isdigit() else None
            if block is None:
                block = StudioBlock(studio_page=studio_page)
            block.block_type = raw['type']
            block.content = raw.get('content') if isinstance(raw.get('content'), dict) else {}
            block.style = raw.get('style') if isinstance(raw.get('style'), dict) else {}
            block.position = position
            block.is_visible = bool(raw.get('is_visible', True))
            try:
                block.full_clean(exclude=['image_file'])
            except ValidationError as exc:
                transaction.set_rollback(True)
                return JsonResponse({'error': exc.message_dict}, status=400)
            block.save()
            retained.add(block.pk)
        studio_page.blocks.exclude(pk__in=retained).delete()
        studio_page.title = str(payload.get('title', studio_page.title or page.name))[:120]
        studio_page.design = design
        studio_page.status = StudioPage.Status.DRAFT
        studio_page.save(update_fields=['title', 'design', 'status', 'updated_at'])
    return JsonResponse({'ok': True, 'status': studio_page.get_status_display(), 'blocks': [_studio_block_payload(request, block) for block in studio_page.blocks.all()]})


@login_required
@require_POST
def studio_publish(request, page_id):
    page, studio_page = _studio_page_for_user(request, page_id)
    if studio_page is None:
        return JsonResponse({'error': 'Constructor Premium недоступний.'}, status=403)
    studio_page.published_title = studio_page.title
    studio_page.published_design = studio_page.design
    studio_page.published_blocks = _studio_snapshot(request, studio_page)
    studio_page.status = StudioPage.Status.PUBLISHED
    studio_page.published_at = timezone.now()
    studio_page.save(update_fields=['published_title', 'published_design', 'published_blocks', 'status', 'published_at', 'updated_at'])
    page.destination_type = Page.DestinationType.PAGE
    page.save(update_fields=['destination_type', 'updated_at'])
    return JsonResponse({'ok': True, 'status': studio_page.get_status_display()})


@login_required
@require_POST
def studio_upload_image(request, page_id, block_id):
    page, studio_page = _studio_page_for_user(request, page_id)
    if studio_page is None:
        return JsonResponse({'error': 'Constructor Premium недоступний.'}, status=403)
    block = get_object_or_404(StudioBlock, pk=block_id, studio_page=studio_page, block_type=StudioBlock.BlockType.IMAGE)
    upload = request.FILES.get('image')
    if not upload:
        return JsonResponse({'error': 'Оберіть зображення.'}, status=400)
    settings_obj = ConstructorSettings.objects.get(pk=1)
    if upload.size > settings_obj.max_upload_size_mb * 1024 * 1024:
        return JsonResponse({'error': f'Максимальний розмір: {settings_obj.max_upload_size_mb} MB.'}, status=400)
    block.image_file = upload
    try:
        block.full_clean()
    except ValidationError as exc:
        return JsonResponse({'error': exc.message_dict}, status=400)
    block.save(update_fields=['image_file', 'updated_at'])
    return JsonResponse({'ok': True, 'url': block.image_file.url})


@login_required
def studio_preview(request, page_id):
    page, studio_page = _studio_page_for_user(request, page_id)
    if studio_page is None:
        return render(request, 'pages/premium_unavailable.html', {'page': page, 'module_code': 'constructor'}, status=402)
    return render(request, 'pages/studio_public.html', {
        'page': page,
        'studio_title': studio_page.title,
        'studio_design': studio_page.design,
        'studio_blocks': _studio_snapshot(request, studio_page),
        'is_preview': True,
    })


def open_page(request, slug):
    page = get_object_or_404(Page, slug=slug, is_activated=True)
    if not page.is_active:
        raise Http404('Сторінка недоступна.')
    device, browser, operating_system = parse_user_agent(request.META.get('HTTP_USER_AGENT', ''))
    Visit.objects.create(page=page, device_category=device, browser=browser, operating_system=operating_system, referrer=request.META.get('HTTP_REFERER', '')[:500])
    if page.destination_type == Page.DestinationType.BLANK:
        return render(request, 'pages/premium_unavailable.html', {'page': page, 'blank_destination': True}, status=404)
    if page.destination_type == Page.DestinationType.EXTERNAL:
        return HttpResponseRedirect(page.target_url)
    if page.destination_type == Page.DestinationType.PAGE and hasattr(page, 'studio_page'):
        studio_page = page.studio_page
        if studio_page.status == StudioPage.Status.PUBLISHED and studio_page.published_blocks:
            if not has_module_access(page.owner, 'constructor', page.qr_identity):
                if page.fallback_url:
                    return HttpResponseRedirect(page.fallback_url)
                return render(request, 'pages/premium_unavailable.html', {'page': page}, status=402)
            return render(request, 'pages/studio_public.html', {
                'page': page,
                'studio_title': studio_page.published_title or studio_page.title,
                'studio_design': studio_page.published_design,
                'studio_blocks': studio_page.published_blocks,
            })
    if not has_module_access(page.owner, 'constructor', page.qr_identity):
        if page.fallback_url:
            return HttpResponseRedirect(page.fallback_url)
        return render(request, 'pages/premium_unavailable.html', {'page': page}, status=402)
    if page.page_type == Page.PageType.BUSINESS_CARD:
        return render(request, 'pages/public_business_card.html', {'page': page, 'profile': page.business_card})
    if page.page_type == Page.PageType.ANIMAL:
        return render(request, 'pages/public_animal.html', {'page': page, 'profile': page.animal_profile})
    if page.page_type == Page.PageType.PAYMENT:
        return render(request, 'pages/public_payment.html', {'page': page, 'details': page.payment_details})
    raise Http404('Невідомий тип сторінки.')

