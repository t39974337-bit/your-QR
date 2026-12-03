from collections import Counter
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone


def parse_user_agent(user_agent):
    """Classify common browser headers without persistent identifiers."""
    agent = (user_agent or '').lower()

    if 'ipad' in agent or 'tablet' in agent:
        device = 'Tablet'
    elif any(value in agent for value in ('mobi', 'iphone', 'android')):
        device = 'Mobile'
    else:
        device = 'Desktop'

    if 'edg/' in agent or 'edge/' in agent:
        browser = 'Edge'
    elif 'opr/' in agent or 'opera' in agent:
        browser = 'Opera'
    elif 'firefox/' in agent:
        browser = 'Firefox'
    elif 'chrome/' in agent or 'crios/' in agent:
        browser = 'Chrome'
    elif 'safari/' in agent:
        browser = 'Safari'
    else:
        browser = 'Other'

    if 'windows' in agent:
        operating_system = 'Windows'
    elif 'iphone' in agent or 'ipad' in agent:
        operating_system = 'iOS'
    elif 'android' in agent:
        operating_system = 'Android'
    elif 'mac os' in agent or 'macintosh' in agent:
        operating_system = 'macOS'
    elif 'linux' in agent:
        operating_system = 'Linux'
    else:
        operating_system = 'Other'

    return device, browser, operating_system


def daily_chart_data(visits, days=30, end_date=None):
    end_date = end_date or timezone.localdate()
    start = end_date - timedelta(days=days - 1)
    grouped = {
        item['day']: item['count']
        for item in visits.filter(visited_at__date__gte=start)
        .annotate(day=TruncDate('visited_at'))
        .values('day')
        .annotate(count=Count('id'))
    }
    labels = []
    values = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        labels.append(day.strftime('%d.%m'))
        values.append(grouped.get(day, 0))
    return {'labels': labels, 'values': values}


def daily_rows(visits):
    return list(
        visits.annotate(day=TruncDate('visited_at'))
        .values('day')
        .annotate(count=Count('id'))
        .order_by('-day')
    )


def distribution_data(visits, field):
    values = Counter(visits.values_list(field, flat=True))
    return {'labels': list(values.keys()), 'values': list(values.values())}


def analytics_summary(visits, chart_start=None, chart_end=None):
    today = timezone.localdate()
    if chart_start and chart_end and chart_end >= chart_start:
        chart_days = min(366, (chart_end - chart_start).days + 1)
        chart_end_value = chart_end
    else:
        chart_days = 30
        chart_end_value = today
    return {
        'total': visits.count(),
        'today': visits.filter(visited_at__date=today).count(),
        'this_month': visits.filter(visited_at__year=today.year, visited_at__month=today.month).count(),
        'last_7_days': visits.filter(visited_at__date__gte=today - timedelta(days=6)).count(),
        'last_30_days': visits.filter(visited_at__date__gte=today - timedelta(days=29)).count(),
        'last_90_days': visits.filter(visited_at__date__gte=today - timedelta(days=89)).count(),
        'daily_chart': daily_chart_data(visits, days=chart_days, end_date=chart_end_value),
        'daily_rows': daily_rows(visits),
        'device_chart': distribution_data(visits, 'device_category'),
        'browser_chart': distribution_data(visits, 'browser'),
    }
