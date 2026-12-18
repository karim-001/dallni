"""تنسيق التواريخ والأرقام بالعربي، من غير ما نعتمد على تعريب Django التلقائي."""
from datetime import time
from decimal import Decimal, InvalidOperation

# الأسبوع في مصر يبدأ بالسبت. weekday() في بايثون: الاثنين = 0.
WEEKDAY_ORDER = [5, 6, 0, 1, 2, 3, 4]

WEEKDAY_NAMES = {
    0: "الاثنين",
    1: "الثلاثاء",
    2: "الأربعاء",
    3: "الخميس",
    4: "الجمعة",
    5: "السبت",
    6: "الأحد",
}

AR_MONTHS = [
    "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
    "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
]


def fmt_time(value):
    """9:00 ص / 11:30 م"""
    if not value:
        return ""
    hour = value.hour
    suffix = "ص" if hour < 12 else "م"
    hour12 = hour % 12 or 12
    return f"{hour12}:{value.minute:02d} {suffix}"


def fmt_money(value):
    """25 / 12.50 بأرقام إنجليزي (المعتاد في الأسعار بمصر)."""
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        return value
    text = f"{amount:,.2f}"
    if text.endswith(".00"):
        text = text[:-3]
    return text


def fmt_datetime(value):
    """18 ديسمبر 2026، 8:00 م"""
    if not value:
        return ""
    month = AR_MONTHS[value.month - 1]
    clock = fmt_time(value.time())
    return f"{value.day} {month} {value.year}، {clock}"


def time_from_string(value):
    if isinstance(value, time):
        return value
    return None


def fmt_count(n, forms):
    """عدد بالعامية المصرية. forms = "مفرد,مثنى,جمع" مثلًا "محل,محلين,محلات".

    1 → محل واحد، 2 → محلين، 3–10 → 3 محلات، 0 أو 11+ → 11 محل
    """
    singular, dual, plural = forms.split(",")
    try:
        n = int(n)
    except (TypeError, ValueError):
        return ""
    if n == 1:
        return f"{singular} واحد" if not singular.endswith("ة") else f"{singular} واحدة"
    if n == 2:
        return dual
    if 3 <= n <= 10:
        return f"{n} {plural}"
    return f"{n} {singular}"


def fmt_rating(value):
    """متوسط التقييم برقم عشري واحد: 4.6 (و5 بدل 5.0)."""
    if value is None:
        return ""
    text = f"{float(value):.1f}"
    return text[:-2] if text.endswith(".0") else text


def stars_step(value):
    """المتوسط مقرّب لأقرب نص نجمة، كرقم من 0 لـ 50 (للـ CSS): 4.3 → 45."""
    try:
        return int(round(float(value or 0) * 2)) * 5
    except (TypeError, ValueError):
        return 0
