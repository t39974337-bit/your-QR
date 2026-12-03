from django.db import migrations


def seed_premium_catalog(apps, schema_editor):
    PremiumModule = apps.get_model('pages', 'PremiumModule')
    PremiumPlan = apps.get_model('pages', 'PremiumPlan')
    PremiumPlanModule = apps.get_model('pages', 'PremiumPlanModule')

    analytics, _ = PremiumModule.objects.get_or_create(
        code='analytics',
        defaults={
            'name': 'Analytics',
            'description': 'Детальна статистика сканувань, графіки та порівняння QR-кодів.',
            'sort_order': 10,
        },
    )
    constructor, _ = PremiumModule.objects.get_or_create(
        code='constructor',
        defaults={
            'name': 'Constructor',
            'description': 'Створення власних цифрових сторінок і налаштування їхнього дизайну.',
            'sort_order': 20,
        },
    )

    plans = {
        'free': {
            'name': 'Free',
            'description': 'Базове керування QR-кодами та зовнішніми посиланнями.',
            'duration_days': None,
            'sort_order': 0,
        },
        'analytics': {
            'name': 'Analytics Premium',
            'description': 'Розширена аналітика QR-кодів акаунта.',
            'duration_days': 30,
            'sort_order': 10,
        },
        'constructor': {
            'name': 'Constructor Premium',
            'description': 'Власні цифрові сторінки, блоки та налаштування дизайну.',
            'duration_days': 30,
            'sort_order': 20,
        },
        'business': {
            'name': 'Business Premium',
            'description': 'Повний доступ до Analytics і Constructor.',
            'duration_days': 30,
            'sort_order': 30,
        },
    }
    plan_objects = {}
    for code, defaults in plans.items():
        plan_objects[code], _ = PremiumPlan.objects.get_or_create(code=code, defaults=defaults)

    PremiumPlanModule.objects.get_or_create(plan=plan_objects['analytics'], module=analytics)
    PremiumPlanModule.objects.get_or_create(plan=plan_objects['constructor'], module=constructor)
    PremiumPlanModule.objects.get_or_create(plan=plan_objects['business'], module=analytics)
    PremiumPlanModule.objects.get_or_create(plan=plan_objects['business'], module=constructor)


def unseed_premium_catalog(apps, schema_editor):
    PremiumPlanModule = apps.get_model('pages', 'PremiumPlanModule')
    PremiumPlan = apps.get_model('pages', 'PremiumPlan')
    PremiumModule = apps.get_model('pages', 'PremiumModule')
    PremiumPlanModule.objects.all().delete()
    PremiumPlan.objects.filter(code__in=['free', 'analytics', 'constructor', 'business']).delete()
    PremiumModule.objects.filter(code__in=['analytics', 'constructor']).delete()


class Migration(migrations.Migration):
    dependencies = [
        ('pages', '0007_premiummodule_premiumplan_page_fallback_url_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_premium_catalog, unseed_premium_catalog),
    ]
