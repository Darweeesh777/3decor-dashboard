"""Formatting for Arabic RTL pages: Western digits isolated in <bdi dir=ltr>, Egyptian month names."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from django import template
from django.utils import timezone
from django.utils.html import format_html

register = template.Library()

MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
STATUS_CLASS = {"new": "s-new", "in_progress": "s-prog", "on_hold": "s-hold", "completed": "s-done"}


def _num(v):
    try:
        return Decimal(v or 0)
    except (InvalidOperation, TypeError, ValueError):
        return Decimal(0)


def _fmt(v):
    v = _num(v)
    return f"{abs(v):,.0f}" if v == v.to_integral_value() or abs(v) >= 1000 else f"{abs(v):,.2f}"


@register.filter
def num(v):
    """1202500 → 1,202,500 (plain text, for inputs and attributes)."""
    return f"{_num(v):,.0f}"


@register.filter
def money(v):
    return format_html('<bdi dir="ltr">{}</bdi>', ("−" if _num(v) < 0 else "") + _fmt(v))


@register.filter
def signed(v):
    v = _num(v)
    return format_html('<bdi dir="ltr">{}{}</bdi>', "−" if v < 0 else "+", _fmt(v))


@register.filter
def egp(v):
    return format_html('<bdi dir="ltr">{}</bdi> <span class="cur">ج.م</span>', ("−" if _num(v) < 0 else "") + _fmt(v))


@register.filter
def pct(v):
    try:
        return format_html('<bdi dir="ltr">{}%</bdi>', round(float(v or 0)))
    except (TypeError, ValueError):
        return ""


@register.filter
def bdi(v):
    return format_html('<bdi dir="ltr">{}</bdi>', v)


@register.filter
def area(v):
    v = _num(v)
    s = f"{v:,.0f}" if v == v.to_integral_value() else f"{v:,.1f}"
    return format_html('<bdi dir="ltr">{}</bdi> م²', s)


def _as_date(d):
    if isinstance(d, datetime):
        return timezone.localtime(d).date() if timezone.is_aware(d) else d.date()
    return d


@register.filter
def ardate(d, fmt="full"):
    """full: 24 ديسمبر 2026 · short: 24 ديسمبر · long: الخميس، 24 ديسمبر 2026"""
    d = _as_date(d)
    if not isinstance(d, date):
        return "—"
    base = f"{d.day} {MONTHS_AR[d.month - 1]}"
    if fmt == "short":
        return base
    if fmt == "long":
        return f"{DAYS_AR[d.weekday()]}، {base} {d.year}"
    return f"{base} {d.year}"


@register.filter
def status_badge(project):
    return format_html('<span class="badge {}">{}</span>', STATUS_CLASS.get(project.status, ""), project.get_status_display())


@register.filter
def logvalue(text, field):
    """A value from the activity history: amounts and dates are stored as text and formatted here."""
    if not text:
        return "—"
    if field == "amount":
        v = _num(text)
        return format_html('<bdi dir="ltr">{}</bdi>', f"{v:,.0f}" if v == v.to_integral_value() else f"{v:,.2f}")
    if field == "date":
        return ardate(date.fromisoformat(text))
    return format_html("<bdi>{}</bdi>", text)


@register.filter
def minus(a, b):
    return _num(a) - _num(b)


@register.filter
def get_item(d, key):
    return d.get(key) if hasattr(d, "get") else None


@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """Current query string with some keys replaced: {% qs page=2 %}."""
    q = context["request"].GET.copy()
    for k, v in kwargs.items():
        if v in (None, ""):
            q.pop(k, None)
        else:
            q[k] = v
    return "?" + q.urlencode() if q else "?"


@register.filter
def outflow(v):
    """An expense shown as a negative amount: −32,000."""
    return signed(-_num(v))
