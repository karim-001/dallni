from django import template

from shops.formatting import fmt_count, fmt_datetime, fmt_money, fmt_rating, fmt_time, stars_step

register = template.Library()


@register.filter
def money(value):
    return fmt_money(value)


@register.filter
def clock(value):
    return fmt_time(value)


@register.filter
def ar_datetime(value):
    return fmt_datetime(value)


@register.filter
def count_ar(value, forms):
    """{{ n|count_ar:"محل,محلين,محلات" }}"""
    return fmt_count(value, forms)


@register.filter
def rating(value):
    """{{ shop.rating_avg|rating }} → 4.6"""
    return fmt_rating(value)


@register.filter
def stars(value):
    """{{ shop.rating_avg|stars }} → 45 (نجوم لأقرب نص نجمة)"""
    return stars_step(value)
