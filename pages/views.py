from io import BytesIO
from urllib.parse import urlencode

import qrcode
from PIL import Image
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from django.db import transaction
from urllib.parse import urlparse

from .analytics import analytics_summary, parse_user_agent
from .forms import AnimalProfileForm, BusinessCardForm, PaymentPageForm, PhoneCodeForm, PhoneRequestForm, QRActivationForm, QRCodeOptionsForm, RedirectPageForm
from .models import AnimalProfile, BusinessCardProfile, Page, PaymentPage, QRCodeIdentity, Visit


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
    return render(request, 'pages/premium.html')


@login_required
def qr_library(request):
    qr_codes = QRCodeIdentity.objects.filter(owner=request.user).select_related('page')
    return render(request, 'pages/qr_library.html', {'qr_codes': qr_codes})


@login_required
def dashboard(request):
    pages = request.user.pages.filter(is_activated=True).prefetch_related('visits')
    visits = Visit.objects.filter(page__owner=request.user)
    return render(request, 'pages/dashboard.html', {'pages': pages, 'analytics': analytics_summary(visits)})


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
            form.add_error('qr_url', 'Відскануйте QR-код HyenaQR з адресою /p/<slug>/.')
        else:
            identity = QRCodeIdentity.objects.filter(slug=path_parts[1]).first()
            if identity is None:
                form.add_error('qr_url', 'Цей QR-код не належить HyenaQR.')
            elif not identity.is_available:
                form.add_error('qr_url', 'Цей QR-код уже активовано та його не можна прив’язати повторно.')
            else:
                request.session['pending_qr_identity_id'] = identity.id
                request.session['activation_mode'] = 'scanned'
                request.session.pop('confirmed_page_type', None)
                return redirect('select_page_type')
    return render(request, 'pages/activate_qr.html', {'form': form, 'types': TYPE_CONFIG})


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
                    if identity:
                        page.slug = identity.slug
                    page.is_activated = True
                    page.save()
                else:
                    page_kwargs = {'owner': request.user, 'page_type': page_type, 'purpose': config['purpose'], 'name': 'Нова сторінка', 'is_activated': True}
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
        response['Content-Disposition'] = f'attachment; filename="hyenaqr-{page.slug}.png"'
    return response


@login_required
def qr_code(request, page_id):
    return qr_response(request, get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True))


@login_required
def manage_qr_code(request, page_id):
    page = get_object_or_404(Page, pk=page_id, owner=request.user, is_activated=True)
    form, options = qr_options_from_request(request)
    query = urlencode(options)
    return render(request, 'pages/qr_manage.html', {'page': page, 'form': form, 'permanent_url': permanent_url(request, page), 'preview_url': f"{reverse('qr_code', args=[page.id])}?{query}", 'download_url': f"{reverse('download_qr_code', args=[page.id])}?{query}", 'print_url': f"{reverse('print_qr_code', args=[page.id])}?{query}"})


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
    visits = page.visits.all()
    return render(request, 'pages/page_analytics.html', {'page': page, 'analytics': analytics_summary(visits), 'recent_visits': visits[:20]})


def open_page(request, slug):
    page = get_object_or_404(Page, slug=slug, is_activated=True)
    if not page.is_active:
        raise Http404('Сторінка недоступна.')
    device, browser, operating_system = parse_user_agent(request.META.get('HTTP_USER_AGENT', ''))
    Visit.objects.create(page=page, device_category=device, browser=browser, operating_system=operating_system, referrer=request.META.get('HTTP_REFERER', '')[:500])
    if page.page_type == Page.PageType.REDIRECT:
        return HttpResponseRedirect(page.target_url)
    if page.page_type == Page.PageType.BUSINESS_CARD:
        return render(request, 'pages/public_business_card.html', {'page': page, 'profile': page.business_card})
    if page.page_type == Page.PageType.ANIMAL:
        return render(request, 'pages/public_animal.html', {'page': page, 'profile': page.animal_profile})
    if page.page_type == Page.PageType.PAYMENT:
        return render(request, 'pages/public_payment.html', {'page': page, 'details': page.payment_details})
    raise Http404('Невідомий тип сторінки.')

