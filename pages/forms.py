from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
import re

from .models import Page


class QRActivationForm(forms.Form):
    qr_url = forms.CharField(
        label='Посилання з QR-коду',
        widget=forms.URLInput(attrs={'placeholder': 'https://ihavea.page/p/A7xK29/'}),
        help_text='Відскануйте код камерою або вставте посилання вручну.',
    )


class RegistrationForm(UserCreationForm):
    username = forms.CharField(label="Ім'я користувача", max_length=150)

    class Meta:
        model = User
        fields = ('username', 'password1', 'password2')


class PhoneRequestForm(forms.Form):
    phone = forms.CharField(
        label='Номер телефону',
        max_length=32,
        widget=forms.TextInput(attrs={
            'placeholder': '+380 67 123 45 67',
            'autocomplete': 'tel',
            'inputmode': 'tel',
        }),
    )

    def clean_phone(self):
        value = self.cleaned_data['phone'].strip()
        digits = re.sub(r'\D', '', value)
        if len(digits) < 8 or len(digits) > 15:
            raise forms.ValidationError('Введіть коректний номер телефону.')
        return f'+{digits}'


class PhoneCodeForm(forms.Form):
    code = forms.CharField(
        label='Код підтвердження',
        min_length=4,
        max_length=4,
        widget=forms.TextInput(attrs={
            'placeholder': '0000',
            'autocomplete': 'one-time-code',
            'inputmode': 'numeric',
        }),
    )


class RedirectPageForm(forms.ModelForm):
    class Meta:
        model = Page
        fields = ('name', 'target_url')
        labels = {
            'name': 'Назва сторінки',
            'target_url': 'Посилання для перенаправлення',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Наприклад, Відгуки Google'}),
            'target_url': forms.URLInput(attrs={'placeholder': 'https://example.com'}),
        }


class BusinessCardForm(forms.Form):
    name = forms.CharField(label='Назва / ім’я', max_length=120)
    profile_image = forms.ImageField(label='Фото профілю', required=False)
    description = forms.CharField(label='Опис', required=False, widget=forms.Textarea(attrs={'rows': 3}))
    instagram = forms.URLField(label='Instagram', required=False)
    telegram = forms.URLField(label='Telegram', required=False)
    facebook = forms.URLField(label='Facebook', required=False)
    tiktok = forms.URLField(label='TikTok', required=False)
    youtube = forms.URLField(label='YouTube', required=False)
    github = forms.URLField(label='GitHub', required=False)
    website = forms.URLField(label='Вебсайт', required=False)
    contact_phone = forms.CharField(label='Контактний телефон', max_length=40, required=False)
    contact_email = forms.EmailField(label='Контактний email', required=False)
    address = forms.CharField(label='Адреса', max_length=250, required=False)


class AnimalProfileForm(forms.Form):
    pet_name = forms.CharField(label='Ім’я тварини', max_length=120)
    photo = forms.ImageField(label='Фото', required=False)
    species = forms.CharField(label='Вид тварини', max_length=80, help_text='Наприклад, кіт або собака.')
    description = forms.CharField(label='Короткий опис', required=False, widget=forms.Textarea(attrs={'rows': 3}))
    owner_name = forms.CharField(label='Ім’я власника', max_length=120)
    contact_phone = forms.CharField(label='Контактний телефон', max_length=40)
    contact_info = forms.CharField(label='Додатковий контакт', max_length=250, required=False)
    additional_notes = forms.CharField(label='Додаткові нотатки', required=False, widget=forms.Textarea(attrs={'rows': 3}))
    show_owner_name = forms.BooleanField(label='Показувати ім’я власника публічно', required=False, initial=True)
    show_contact_phone = forms.BooleanField(label='Показувати телефон публічно', required=False, initial=True)
    show_contact_info = forms.BooleanField(label='Показувати додатковий контакт публічно', required=False)


class PaymentPageForm(forms.Form):
    payment_title = forms.CharField(label='Назва сторінки', max_length=120)
    recipient_name = forms.CharField(label='Отримувач', max_length=120)
    iban = forms.CharField(label='IBAN', max_length=64)
    payment_link = forms.URLField(label='Посилання на оплату', required=False)
    additional_info = forms.CharField(label='Додаткова інформація', required=False, widget=forms.Textarea(attrs={'rows': 3}))


class QRCodeOptionsForm(forms.Form):
    SIZE_CHOICES = ((512, '512 × 512 px'), (1024, '1024 × 1024 px'), (2048, '2048 × 2048 px'))
    ERROR_CORRECTION_CHOICES = (
        ('L', 'L — низький (7%)'),
        ('M', 'M — середній (15%)'),
        ('Q', 'Q — високий (25%)'),
        ('H', 'H — максимальний (30%)'),
    )
    size = forms.TypedChoiceField(label='Розмір PNG', choices=SIZE_CHOICES, coerce=int, initial=512)
    error_correction = forms.ChoiceField(label='Корекція помилок', choices=ERROR_CORRECTION_CHOICES, initial='M')


class QRCodeManagementForm(forms.ModelForm):
    class Meta:
        model = Page
        fields = ('name', 'destination_type', 'target_url', 'fallback_url')
        labels = {
            'name': 'Назва QR-коду',
            'destination_type': 'Призначення QR-коду',
            'target_url': 'Зовнішнє посилання',
            'fallback_url': 'Резервне посилання',
        }
        widgets = {
            'name': forms.TextInput(attrs={'placeholder': 'Наприклад, Відгуки Google'}),
            'target_url': forms.URLInput(attrs={'placeholder': 'https://example.com'}),
            'fallback_url': forms.URLInput(attrs={'placeholder': 'https://example.com/fallback'}),
        }

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('destination_type') == Page.DestinationType.EXTERNAL and not cleaned.get('target_url'):
            self.add_error('target_url', 'Для зовнішнього посилання вкажіть URL.')
        if cleaned.get('destination_type') == Page.DestinationType.BLANK:
            cleaned['target_url'] = ''
        return cleaned

