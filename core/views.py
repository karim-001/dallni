from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import render
from django.utils.http import url_has_allowed_host_and_scheme
from django.middleware.csrf import REASON_NO_CSRF_COOKIE


def csrf_failure(request, reason=""):
    """
    فشل التحقق من CSRF (غالبًا الصفحة اتفتحت قبل دخول في تاب تاني، أو رجوع بالـ back).
    بدل صفحة الخطأ: نرجّعه لنفس الصفحة اللي فيها الفورم بتوكن جديد ورسالة قصيرة.
    لو الكوكيز مقفولة أو مفيش صفحة نرجعلها: صفحة خطأ بشكل دلّني.
    """
    if reason != REASON_NO_CSRF_COOKIE:
        back = request.META.get("HTTP_REFERER", "")
        if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()):
            back = ""
        if back:
            messages.warning(request, "الصفحة كانت قديمة شوية، فحدّثناها. جرّب تاني.")
            return HttpResponseRedirect(back)
    return render(
        request,
        "errors/csrf.html",
        {"no_cookie": reason == REASON_NO_CSRF_COOKIE},
        status=403,
    )
