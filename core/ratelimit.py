"""حد بسيط لعدد المحاولات، معتمد على كاش Django."""
from django.core.cache import cache


def client_ip(request):
    # ورا reverse proxy (nginx / منصة الاستضافة) أول IP في X-Forwarded-For هو العميل.
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")


def too_many(key, limit, window):
    """بيسجل محاولة، ويرجع True لو المحاولات عدّت limit خلال window ثانية."""
    cache_key = f"rl:{key}"
    if cache.add(cache_key, 1, timeout=window):
        return False
    try:
        count = cache.incr(cache_key)
    except ValueError:  # المفتاح انتهى بين add و incr
        cache.set(cache_key, 1, timeout=window)
        return False
    return count > limit


def reset(key):
    cache.delete(f"rl:{key}")
