import calendar
from datetime import timedelta

from django.conf import settings
from django.db.models import Q
from django.db import transaction
from django.utils import timezone

from .models import PremiumModule, PremiumOffer, PremiumPlan, QRCodeIdentity, QRCodeModulePurchase, UserSubscription


def active_subscription(user):
    if not getattr(user, 'is_authenticated', False):
        return None
    now = timezone.now()
    return (
        UserSubscription.objects
        .select_related('plan')
        .prefetch_related('plan__modules')
        .filter(user=user, status=UserSubscription.Status.ACTIVE)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        .order_by('-started_at')
        .first()
    )


def current_plan(user):
    subscription = active_subscription(user)
    if subscription:
        return subscription.plan
    return PremiumPlan.objects.filter(code=PremiumPlan.Code.FREE, is_active=True).first()


def resolve_qr_identity(qr_code):
    if isinstance(qr_code, QRCodeIdentity):
        return qr_code
    if hasattr(qr_code, 'qr_identity'):
        return qr_code.qr_identity
    return None


def active_qr_purchase(user, module, qr_code):
    identity = resolve_qr_identity(qr_code)
    if not identity or identity.owner_id != user.id:
        return None
    now = timezone.now()
    return (
        QRCodeModulePurchase.objects
        .select_related('module')
        .filter(owner=user, qr_code=identity, module=module, status=QRCodeModulePurchase.Status.ACTIVE)
        .filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
        .order_by('-started_at')
        .first()
    )


def module_access(user, module_code, qr_code=None):
    """Return access metadata. All premium authorization must go through this function."""
    if not getattr(user, 'is_authenticated', False):
        return {'allowed': False, 'source': None, 'expires_at': None}

    module = PremiumModule.objects.filter(code=module_code, is_active=True).first()
    if not module:
        return {'allowed': False, 'source': None, 'expires_at': None}

    # Constructor is a free product feature. Keep this centralized so every
    # editor/publication endpoint receives the same ownership/auth behavior.
    if module_code == PremiumModule.Code.CONSTRUCTOR:
        return {'allowed': True, 'source': 'free', 'expires_at': None, 'module': module}

    subscription = active_subscription(user)
    if subscription and subscription.plan.modules.filter(pk=module.pk).exists():
        return {'allowed': True, 'source': 'subscription', 'expires_at': subscription.ends_at, 'module': module, 'subscription': subscription}

    purchase = active_qr_purchase(user, module, qr_code) if qr_code else None
    if purchase:
        return {'allowed': True, 'source': 'qr_purchase', 'expires_at': purchase.ends_at, 'module': module, 'purchase': purchase}

    return {'allowed': False, 'source': None, 'expires_at': None, 'module': module}


def has_module_access(user, module_code, qr_code=None):
    return module_access(user, module_code, qr_code)['allowed']


def demo_payment_allowed(user):
    """Demo activation is available only when explicitly enabled and allowlisted."""
    if not getattr(settings, 'PREMIUM_DEMO_MODE', False):
        return False
    allowed_usernames = set(getattr(settings, 'PREMIUM_DEMO_ALLOWED_USERNAMES', ()))
    return bool(getattr(user, 'is_staff', False) or user.username in allowed_usernames)


def activate_demo_subscription(user, plan):
    offer = plan.offers.filter(scope=PremiumOffer.Scope.ACCOUNT, is_active=True).first()
    return activate_demo_offer(user, offer) if offer else None


def add_calendar_months(value, months):
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def offer_module_end(offer, module_code, started_at):
    terms = (offer.module_terms or {}).get(module_code, {})
    if terms.get('permanent'):
        return None
    if terms.get('months'):
        return add_calendar_months(started_at, int(terms['months']))
    if terms.get('days'):
        return started_at + timedelta(days=int(terms['days']))
    if offer.duration_months:
        return add_calendar_months(started_at, offer.duration_months)
    if offer.duration_days:
        return started_at + timedelta(days=offer.duration_days)
    return None


def activate_demo_offer(user, offer, qr_code=None):
    if not demo_payment_allowed(user) or not offer or not offer.is_active:
        return None
    now = timezone.now()
    with transaction.atomic():
        if offer.scope == PremiumOffer.Scope.ACCOUNT:
            UserSubscription.objects.filter(user=user, status=UserSubscription.Status.ACTIVE).update(
                status=UserSubscription.Status.CANCELLED,
                ends_at=now,
                auto_renew=False,
            )
            return UserSubscription.objects.create(
                user=user,
                plan=offer.plan,
                offer=offer,
                status=UserSubscription.Status.ACTIVE,
                acquisition_type=UserSubscription.AcquisitionType.TEST,
                started_at=now,
                ends_at=offer_module_end(offer, '', now),
                auto_renew=False,
                notes='Активовано через дозволений demo payment режим.',
            )

        identity = resolve_qr_identity(qr_code)
        if not identity or identity.owner_id != user.id:
            return None
        purchases = []
        for module in offer.plan.modules.filter(is_active=True):
            QRCodeModulePurchase.objects.filter(
                owner=user,
                qr_code=identity,
                module=module,
                status=QRCodeModulePurchase.Status.ACTIVE,
            ).update(status=QRCodeModulePurchase.Status.CANCELLED, ends_at=now)
            purchases.append(QRCodeModulePurchase.objects.create(
                owner=user,
                qr_code=identity,
                module=module,
                offer=offer,
                status=QRCodeModulePurchase.Status.ACTIVE,
                acquisition_type=QRCodeModulePurchase.AcquisitionType.TEST,
                started_at=now,
                ends_at=offer_module_end(offer, module.code, now),
                notes='Активовано через дозволений demo payment режим.',
            ))
        return purchases


def qr_module_statuses(user, qr_code):
    statuses = []
    for module in PremiumModule.objects.filter(is_active=True):
        access = module_access(user, module.code, qr_code)
        if access['allowed']:
            label = 'Безкоштовно' if module.code == PremiumModule.Code.CONSTRUCTOR else 'Активний'
            css_class = 'active'
        else:
            label = 'Доступний за підпискою або окремо'
            css_class = 'available'
        statuses.append({
            'module': module,
            'label': label,
            'css_class': css_class,
            'expires_at': access.get('expires_at'),
            'source': access.get('source'),
        })
    return statuses
