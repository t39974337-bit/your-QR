import re
import secrets
import string

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import models
from django.utils import timezone


class PageQuerySet(models.QuerySet):
    """Prevent server-side bulk updates from bypassing immutable Page fields."""

    IMMUTABLE_FIELDS = {'owner', 'owner_id', 'page_type', 'slug'}

    def update(self, **kwargs):
        changed = self.IMMUTABLE_FIELDS.intersection(kwargs)
        if changed:
            raise ValidationError('Незмінні поля QR-коду не можна оновлювати масово.')
        return super().update(**kwargs)


class Page(models.Model):
    """An immutable QR/NFC identity with content selected at activation."""

    class PageType(models.TextChoices):
        REDIRECT = 'redirect', 'Redirect'
        BUSINESS_CARD = 'business_card', 'Digital Business Card'
        ANIMAL = 'animal', 'Animal ID'
        PAYMENT = 'payment', 'Payment Details'

    class Purpose(models.TextChoices):
        CUSTOM_REDIRECT = 'custom_redirect', 'Custom Redirect'
        GOOGLE_REVIEWS = 'google_reviews', 'Google Reviews'
        RESTAURANT_MENU = 'restaurant_menu', 'Restaurant / Menu'
        BUSINESS_CARD = 'business_card', 'Digital Business Card'
        ANIMAL_ID = 'animal_id', 'Animal ID'
        PAYMENT_DETAILS = 'payment_details', 'Payment Details'

    class DestinationType(models.TextChoices):
        EXTERNAL = 'external', 'Зовнішнє посилання'
        PAGE = 'page', 'Сторінка конструктора'
        BLANK = 'blank', 'Порожній QR-код'

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='pages')
    name = models.CharField(max_length=120)
    slug = models.CharField(max_length=12, unique=True, editable=False)
    page_type = models.CharField(max_length=20, choices=PageType.choices)
    purpose = models.CharField(max_length=30, choices=Purpose.choices, default=Purpose.CUSTOM_REDIRECT)
    destination_type = models.CharField(max_length=16, choices=DestinationType.choices, default=DestinationType.EXTERNAL)
    target_url = models.URLField(max_length=500, blank=True)
    fallback_url = models.URLField(max_length=500, blank=True, help_text='Резервне посилання, якщо преміум-сторінка стане недоступною.')
    is_activated = models.BooleanField(default=False, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)

    objects = PageQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    @classmethod
    def generate_slug(cls):
        alphabet = string.ascii_letters + string.digits
        while True:
            slug = ''.join(secrets.choice(alphabet) for _ in range(8))
            if not QRCodeIdentity.objects.filter(slug=slug).exists() and not cls.objects.filter(slug=slug).exists():
                return slug

    def clean(self):
        identity = QRCodeIdentity.objects.filter(slug=self.slug).first()
        if identity and identity.owner_id is not None and (self.pk is None or identity.page_id != self.pk):
            raise ValidationError({'slug': 'Цей QR-код уже назавжди закріплений за іншою сторінкою.'})
        if not self.pk:
            return
        original = type(self).objects.filter(pk=self.pk).values('owner_id', 'page_type', 'slug').first()
        if not original:
            return
        if self.owner_id != original['owner_id']:
            raise ValidationError({'owner': 'Власника активованого QR-коду змінювати не можна.'})
        if self.page_type != original['page_type']:
            raise ValidationError({'page_type': 'Тип активованої сторінки змінювати не можна.'})
        if self.slug != original['slug']:
            raise ValidationError({'slug': 'Постійне посилання змінювати не можна.'})

    def save(self, *args, **kwargs):
        if not self.pk and self.page_type != self.PageType.REDIRECT and self.destination_type == self.DestinationType.EXTERNAL:
            self.destination_type = self.DestinationType.PAGE
        if not self.slug:
            self.slug = self.generate_slug()
        self.full_clean()
        super().save(*args, **kwargs)
        identity, created = QRCodeIdentity.objects.get_or_create(
            slug=self.slug,
            defaults={'owner': self.owner, 'page': self},
        )
        if not created and identity.is_available:
            identity.owner = self.owner
            identity.page = self
            identity.save(update_fields=['owner', 'page'])


class QRCodeIdentity(models.Model):
    """Permanent QR identity retained even after its page is removed."""

    slug = models.CharField(max_length=12, unique=True, editable=False, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='qr_code_identities')
    page = models.OneToOneField(Page, null=True, blank=True, on_delete=models.SET_NULL, related_name='qr_identity')
    activated_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.slug

    @property
    def is_available(self):
        return self.owner_id is None and self.page_id is None

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = Page.generate_slug()
        super().save(*args, **kwargs)


class Visit(models.Model):
    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name='visits')
    visited_at = models.DateTimeField(auto_now_add=True)
    device_category = models.CharField(max_length=20, default='Desktop')
    browser = models.CharField(max_length=40, default='Other')
    operating_system = models.CharField(max_length=40, default='Other')
    referrer = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ['-visited_at']


class BusinessCardProfile(models.Model):
    page = models.OneToOneField(Page, on_delete=models.CASCADE, related_name='business_card')
    profile_image = models.ImageField(upload_to='business_cards/', blank=True)
    description = models.TextField(blank=True)
    instagram = models.URLField(blank=True)
    telegram = models.URLField(blank=True)
    facebook = models.URLField(blank=True)
    tiktok = models.URLField(blank=True)
    youtube = models.URLField(blank=True)
    github = models.URLField(blank=True)
    website = models.URLField(blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)
    contact_email = models.EmailField(blank=True)
    address = models.CharField(max_length=250, blank=True)


class AnimalProfile(models.Model):
    page = models.OneToOneField(Page, on_delete=models.CASCADE, related_name='animal_profile')
    pet_name = models.CharField(max_length=120)
    photo = models.ImageField(upload_to='animal_profiles/', blank=True)
    species = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    owner_name = models.CharField(max_length=120)
    contact_phone = models.CharField(max_length=40)
    contact_info = models.CharField(max_length=250, blank=True)
    additional_notes = models.TextField(blank=True)
    show_owner_name = models.BooleanField(default=True)
    show_contact_phone = models.BooleanField(default=True)
    show_contact_info = models.BooleanField(default=False)


class PaymentPage(models.Model):
    page = models.OneToOneField(Page, on_delete=models.CASCADE, related_name='payment_details')
    payment_title = models.CharField(max_length=120)
    recipient_name = models.CharField(max_length=120)
    iban = models.CharField(max_length=64)
    payment_link = models.URLField(blank=True)
    additional_info = models.TextField(blank=True)


class PremiumModule(models.Model):
    class Code(models.TextChoices):
        ANALYTICS = 'analytics', 'Analytics'
        CONSTRUCTOR = 'constructor', 'Constructor'

    code = models.CharField(max_length=32, choices=Code.choices, unique=True)
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    features = models.JSONField(default=list, blank=True, help_text='Список можливостей модуля для відображення на Premium-сторінці.')
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class PremiumPlan(models.Model):
    class Code(models.TextChoices):
        FREE = 'free', 'Free'
        ANALYTICS = 'analytics', 'Analytics Premium'
        CONSTRUCTOR = 'constructor', 'Constructor Premium'
        BUSINESS = 'business', 'Business Premium'

    code = models.CharField(max_length=32, choices=Code.choices, unique=True)
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text='Залиште порожнім, якщо ціну ще не погоджено.')
    currency = models.CharField(max_length=3, default='UAH')
    duration_days = models.PositiveIntegerField(null=True, blank=True, help_text='Період дії. Порожньо для безстрокового Free.')
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    modules = models.ManyToManyField(PremiumModule, through='PremiumPlanModule', related_name='plans')

    class Meta:
        ordering = ['sort_order', 'id']

    def __str__(self):
        return self.name


class PremiumPlanModule(models.Model):
    plan = models.ForeignKey(PremiumPlan, on_delete=models.CASCADE, related_name='plan_modules')
    module = models.ForeignKey(PremiumModule, on_delete=models.PROTECT, related_name='plan_modules')
    limits = models.JSONField(default=dict, blank=True, help_text='Майбутні обмеження тарифу у форматі JSON.')

    class Meta:
        constraints = [models.UniqueConstraint(fields=['plan', 'module'], name='unique_premium_plan_module')]

    def __str__(self):
        return f'{self.plan} / {self.module}'


class PremiumOffer(models.Model):
    class Scope(models.TextChoices):
        ACCOUNT = 'account', 'Усі QR-коди акаунта'
        QR = 'qr', 'Один QR-код'

    plan = models.ForeignKey(PremiumPlan, on_delete=models.PROTECT, related_name='offers')
    code = models.CharField(max_length=64, unique=True)
    scope = models.CharField(max_length=16, choices=Scope.choices)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text='Залиште порожнім до погодження ціни.')
    currency = models.CharField(max_length=3, default='UAH')
    duration_days = models.PositiveIntegerField(null=True, blank=True)
    duration_months = models.PositiveIntegerField(null=True, blank=True)
    module_terms = models.JSONField(default=dict, blank=True, help_text='Перевизначення термінів модулів для QR-варіанта.')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['plan_id', 'scope', 'id']
        constraints = [
            models.UniqueConstraint(fields=['plan', 'scope'], name='unique_premium_offer_scope'),
        ]

    def __str__(self):
        return f'{self.plan} — {self.get_scope_display()}'


class UserSubscription(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Очікує активації'
        ACTIVE = 'active', 'Активна'
        EXPIRED = 'expired', 'Завершена'
        CANCELLED = 'cancelled', 'Скасована'

    class AcquisitionType(models.TextChoices):
        ADMIN = 'admin', 'Адміністратор'
        TEST = 'test', 'Тестова'
        PAYMENT = 'payment', 'Платіжна система'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='premium_subscriptions')
    plan = models.ForeignKey(PremiumPlan, on_delete=models.PROTECT, related_name='subscriptions')
    offer = models.ForeignKey(PremiumOffer, null=True, blank=True, on_delete=models.PROTECT, related_name='subscriptions')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    acquisition_type = models.CharField(max_length=16, choices=AcquisitionType.choices, default=AcquisitionType.ADMIN)
    started_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True)
    auto_renew = models.BooleanField(default=False, help_text='Поки платіжна інтеграція не підключена, залишайте вимкненим.')
    activated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='activated_subscriptions')
    external_reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-started_at']

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE and (self.ends_at is None or self.ends_at > timezone.now())

    def clean(self):
        if self.ends_at and self.started_at and self.ends_at <= self.started_at:
            raise ValidationError({'ends_at': 'Дата завершення має бути пізнішою за дату активації.'})

    def __str__(self):
        return f'{self.user} — {self.plan}'


class QRCodeModulePurchase(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Очікує активації'
        ACTIVE = 'active', 'Активна'
        EXPIRED = 'expired', 'Завершена'
        CANCELLED = 'cancelled', 'Скасована'

    class AcquisitionType(models.TextChoices):
        ADMIN = 'admin', 'Адміністратор'
        TEST = 'test', 'Тестова'
        PAYMENT = 'payment', 'Платіжна система'

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='qr_module_purchases')
    qr_code = models.ForeignKey(QRCodeIdentity, on_delete=models.CASCADE, related_name='module_purchases')
    module = models.ForeignKey(PremiumModule, on_delete=models.PROTECT, related_name='qr_purchases')
    offer = models.ForeignKey(PremiumOffer, null=True, blank=True, on_delete=models.PROTECT, related_name='qr_purchases')
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    acquisition_type = models.CharField(max_length=16, choices=AcquisitionType.choices, default=AcquisitionType.ADMIN)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text='Фактично сплачена сума, якщо відома.')
    started_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField(null=True, blank=True, help_text='Порожньо для одноразового/безстрокового доступу.')
    activated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name='activated_qr_module_purchases')
    external_reference = models.CharField(max_length=120, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-started_at']
        indexes = [
            models.Index(fields=['owner', 'qr_code', 'module', 'status']),
        ]

    @property
    def is_active(self):
        return self.status == self.Status.ACTIVE and (self.ends_at is None or self.ends_at > timezone.now())

    def clean(self):
        if self.qr_code_id and self.owner_id and self.qr_code.owner_id != self.owner_id:
            raise ValidationError({'owner': 'Власник покупки має збігатися з власником QR-коду.'})
        if self.ends_at and self.started_at and self.ends_at <= self.started_at:
            raise ValidationError({'ends_at': 'Дата завершення має бути пізнішою за дату активації.'})

    def __str__(self):
        return f'{self.qr_code} — {self.module}'


class ConstructorSettings(models.Model):
    max_blocks = models.PositiveIntegerField(default=50)
    max_upload_size_mb = models.PositiveIntegerField(default=5)
    is_enabled = models.BooleanField(default=True)

    class Meta:
        verbose_name = 'Налаштування конструктора'
        verbose_name_plural = 'Налаштування конструктора'

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    def __str__(self):
        return 'HYENA Studio'


class StudioPage(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Чернетка'
        PUBLISHED = 'published', 'Опублікована'
        BLOCKED = 'blocked', 'Заблокована адміністратором'

    page = models.OneToOneField(Page, on_delete=models.CASCADE, related_name='studio_page')
    title = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)
    design = models.JSONField(default=dict, blank=True)
    published_title = models.CharField(max_length=120, blank=True)
    published_design = models.JSONField(default=dict, blank=True)
    published_blocks = models.JSONField(default=list, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def clean(self):
        for key in ('background', 'text', 'accent'):
            value = (self.design or {}).get(key)
            if value and (not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', value)):
                raise ValidationError({'design': f'Колір {key} має бути у форматі HEX.'})

    def __str__(self):
        return self.title or self.page.name


class StudioBlock(models.Model):
    class BlockType(models.TextChoices):
        HEADING = 'heading', 'Заголовок'
        TEXT = 'text', 'Текст'
        IMAGE = 'image', 'Зображення'
        BUTTON = 'button', 'Кнопка'
        GALLERY = 'gallery', 'Галерея'
        SOCIAL = 'social', 'Соціальні мережі'
        CONTACT = 'contact', 'Контактна інформація'
        ADDRESS = 'address', 'Адреса та карта'
        PRICE = 'price', 'Прайс-лист'
        HOURS = 'hours', 'Графік роботи'
        DIVIDER = 'divider', 'Розділювач'
        VIDEO = 'video', 'Відео'

    studio_page = models.ForeignKey(StudioPage, on_delete=models.CASCADE, related_name='blocks')
    block_type = models.CharField(max_length=16, choices=BlockType.choices)
    content = models.JSONField(default=dict, blank=True)
    style = models.JSONField(default=dict, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_visible = models.BooleanField(default=True)
    image_file = models.ImageField(upload_to='studio/', blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['position', 'id']

    def clean(self):
        content = self.content or {}
        if self.block_type in {self.BlockType.HEADING, self.BlockType.TEXT}:
            text = content.get('text', '')
            if not isinstance(text, str) or len(text) > 5000:
                raise ValidationError({'content': 'Текст блоку має бути рядком до 5000 символів.'})
        elif self.block_type == self.BlockType.BUTTON:
            label = content.get('label', '')
            url = content.get('url', '')
            if not isinstance(label, str) or not label.strip() or len(label) > 120:
                raise ValidationError({'content': 'Кнопка повинна мати назву до 120 символів.'})
            URLValidator(schemes=['http', 'https'])(url)
        elif self.block_type == self.BlockType.IMAGE:
            alt = content.get('alt', '')
            if not isinstance(alt, str) or len(alt) > 180:
                raise ValidationError({'content': 'Опис зображення має бути до 180 символів.'})
            image_url = content.get('image_url', '')
            if image_url:
                URLValidator(schemes=['http', 'https'])(image_url)
        if self.image_file and self.image_file.size > 5 * 1024 * 1024:
            raise ValidationError({'image_file': 'Зображення не може бути більшим за 5 MB.'})

    def __str__(self):
        return f'{self.studio_page} / {self.get_block_type_display()}'

