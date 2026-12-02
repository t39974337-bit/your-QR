import secrets
import string

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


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

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='pages')
    name = models.CharField(max_length=120)
    slug = models.CharField(max_length=12, unique=True, editable=False)
    page_type = models.CharField(max_length=20, choices=PageType.choices)
    purpose = models.CharField(max_length=30, choices=Purpose.choices, default=Purpose.CUSTOM_REDIRECT)
    target_url = models.URLField(max_length=500, blank=True)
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

