# Generated manually for permanent QR activation architecture.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def preserve_existing_pages(apps, schema_editor):
    Page = apps.get_model('pages', 'Page')
    QRCodeIdentity = apps.get_model('pages', 'QRCodeIdentity')
    for page in Page.objects.all():
        if page.page_type == 'social':
            page.page_type = 'business_card'
            if page.purpose in ('social_links', 'contact', 'business_info'):
                page.purpose = 'business_card'
        page.is_activated = True
        page.save(update_fields=['page_type', 'purpose', 'is_activated'])
        QRCodeIdentity.objects.get_or_create(slug=page.slug, defaults={'owner_id': page.owner_id, 'page_id': page.id})


class Migration(migrations.Migration):

    dependencies = [
        ('pages', '0004_page_purpose_socialmediapage_address_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='page',
            name='is_activated',
            field=models.BooleanField(default=True, editable=False),
        ),
        migrations.RenameModel('SocialMediaPage', 'BusinessCardProfile'),
        migrations.AlterField(
            model_name='businesscardprofile',
            name='page',
            field=models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='business_card', to='pages.page'),
        ),
        migrations.AlterField(
            model_name='businesscardprofile',
            name='profile_image',
            field=models.ImageField(blank=True, upload_to='business_cards/'),
        ),
        migrations.CreateModel(
            name='QRCodeIdentity',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('slug', models.CharField(editable=False, max_length=12, unique=True)),
                ('activated_at', models.DateTimeField(auto_now_add=True)),
                ('owner', models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name='qr_code_identities', to=settings.AUTH_USER_MODEL)),
                ('page', models.OneToOneField(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='qr_identity', to='pages.page')),
            ],
        ),
        migrations.RunPython(preserve_existing_pages, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='page',
            name='is_activated',
            field=models.BooleanField(default=False, editable=False),
        ),
        migrations.AlterField(
            model_name='page',
            name='page_type',
            field=models.CharField(choices=[('redirect', 'Redirect'), ('business_card', 'Digital Business Card'), ('animal', 'Animal ID'), ('payment', 'Payment Details')], max_length=20),
        ),
        migrations.AlterField(
            model_name='page',
            name='purpose',
            field=models.CharField(choices=[('custom_redirect', 'Custom Redirect'), ('google_reviews', 'Google Reviews'), ('restaurant_menu', 'Restaurant / Menu'), ('business_card', 'Digital Business Card'), ('animal_id', 'Animal ID'), ('payment_details', 'Payment Details')], default='custom_redirect', max_length=30),
        ),
    ]
