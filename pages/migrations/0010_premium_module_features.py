from django.db import migrations


def populate_module_features(apps, schema_editor):
    PremiumModule = apps.get_model('pages', 'PremiumModule')
    features = {
        'analytics': [
            'Загальна кількість сканувань',
            'Статистика за періодами',
            'Графіки активності',
            'Порівняння QR-кодів',
            'Детальна аналітика кожного QR-коду',
        ],
        'constructor': [
            'Створення власних цифрових сторінок',
            'Текстові блоки',
            'Завантаження зображень',
            'Кнопки та посилання',
            'Налаштування кольорів і дизайну',
            'Редагування опублікованих сторінок',
        ],
    }
    for code, values in features.items():
        PremiumModule.objects.filter(code=code).update(features=values)


class Migration(migrations.Migration):
    dependencies = [
        ('pages', '0009_premiummodule_features_usersubscription_auto_renew'),
    ]

    operations = [
        migrations.RunPython(populate_module_features, migrations.RunPython.noop),
    ]
