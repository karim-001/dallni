"""لوحة الإدارة: مراجعة المحلات والإعلانات بسرعة من الموبايل.

لوحة Django (/admin/) لسه موجودة للبيانات الكاملة.
"""
from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import User
from shops.models import Notice, NoticeComment, Notification, Review, Shop, refresh_activity_counts
from shops.views import _page

staff_required = staff_member_required(login_url="login")


def _back(request, fallback):
    """يرجع لنفس الصفحة اللي الزرار اتضغط منها."""
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(fallback)


def _counts():
    shops = Shop.objects.aggregate(
        total=Count("pk"), pending=Count("pk", filter=Q(is_verified=False))
    )
    notices_pending = Notice.objects.filter(is_approved=False, rejected_at__isnull=True).count()
    return {"shops_pending": shops["pending"], "shops_total": shops["total"], "notices_pending": notices_pending}


def _tabs(request, active):
    counts = _counts()
    return {
        "active_tab": active,
        "tab_counts": counts,
    }


@staff_required
def index(request):
    week_ago = timezone.now() - timedelta(days=7)
    users = User.objects.aggregate(
        owners=Count("pk", filter=Q(account_type=User.AccountType.OWNER)),
        customers=Count("pk", filter=Q(account_type=User.AccountType.CUSTOMER, is_staff=False)),
        new_week=Count("pk", filter=Q(date_joined__gte=week_ago)),
    )
    shops = Shop.objects.aggregate(
        total=Count("pk"),
        verified=Count("pk", filter=Q(is_verified=True)),
        new_week=Count("pk", filter=Q(created_at__gte=week_ago)),
    )
    context = {
        **_tabs(request, "index"),
        "users": users,
        "shops": shops,
        "notices_live": Notice.objects.filter(is_approved=True).count(),
        "pending_shops": Shop.objects.filter(is_verified=False)
        .select_related("owner")
        .order_by("created_at")[:5],
        "pending_notices": Notice.objects.filter(is_approved=False, rejected_at__isnull=True)
        .select_related("author")
        .prefetch_related("images")
        .order_by("created_at")[:5],
    }
    return render(request, "panel/index.html", context)


SHOP_FILTERS = {
    "pending": ("مستني التوثيق", Q(is_verified=False)),
    "verified": ("موثّق", Q(is_verified=True)),
    "all": ("الكل", Q()),
}


@staff_required
def shops(request):
    status = request.GET.get("status", "pending")
    if status not in SHOP_FILTERS:
        status = "pending"
    query = (request.GET.get("q") or "").strip()[:100]
    qs = Shop.objects.filter(SHOP_FILTERS[status][1]).select_related("owner")
    if query:
        qs = qs.search(query) | Shop.objects.filter(SHOP_FILTERS[status][1], owner__phone__contains=query)
    qs = qs.distinct().order_by("is_verified", "-created_at")
    page = _page(request, qs)
    context = {
        **_tabs(request, "shops"),
        "page": page,
        "status": status,
        "query": query,
        "filters": [(key, label) for key, (label, _) in SHOP_FILTERS.items()],
    }
    return render(request, "panel/shops.html", context)


@staff_required
@require_POST
def shop_verify(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    verify = request.POST.get("verify") == "1"
    Shop.objects.filter(pk=shop.pk).update(is_verified=verify)
    if verify:
        messages.success(request, f"اتوثّق «{shop.name}».")
    else:
        messages.success(request, f"اتشال التوثيق من «{shop.name}».")
    return _back(request, "panel:shops")


NOTICE_FILTERS = {
    "pending": ("مستني المراجعة", Q(is_approved=False, rejected_at__isnull=True)),
    "approved": ("منشور", Q(is_approved=True)),
    "rejected": ("مرفوض", Q(rejected_at__isnull=False)),
}


@staff_required
def notices(request):
    status = request.GET.get("status", "pending")
    if status not in NOTICE_FILTERS:
        status = "pending"
    qs = (
        Notice.objects.filter(NOTICE_FILTERS[status][1])
        .select_related("author")
        .prefetch_related("images")
        .order_by("created_at" if status == "pending" else "-created_at")
    )
    page = _page(request, qs)
    context = {
        **_tabs(request, "notices"),
        "page": page,
        "status": status,
        "filters": [(key, label) for key, (label, _) in NOTICE_FILTERS.items()],
    }
    return render(request, "panel/notices.html", context)


@staff_required
@require_POST
def notice_approve(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    Notice.objects.filter(pk=pk).update(is_approved=True, approved_at=timezone.now(), rejected_at=None)
    if not notice.is_approved:
        Notification.send(notice.author, Notification.Kind.APPROVED, notice)
    messages.success(request, f"اتنشر إعلان «{notice.title}».")
    return _back(request, "panel:notices")


@staff_required
@require_POST
def notice_reject(request, pk):
    notice = get_object_or_404(Notice, pk=pk)
    Notice.objects.filter(pk=pk).update(is_approved=False, approved_at=None, rejected_at=timezone.now())
    if notice.rejected_at is None:
        Notification.send(notice.author, Notification.Kind.REJECTED, notice)
    messages.success(request, f"اترفض إعلان «{notice.title}». صاحبه هيشوفه مرفوض.")
    return _back(request, "panel:notices")


REVIEW_FILTERS = {
    "recent": ("الأحدث", Q(is_hidden=False)),
    "low": ("نجمة أو نجمتين", Q(is_hidden=False, rating__lte=2)),
    "hidden": ("مخفي", Q(is_hidden=True)),
}


@staff_required
def reviews(request):
    """التقييمات بتنشر على طول؛ هنا الإدارة تخفي المسيء منها."""
    status = request.GET.get("status", "recent")
    if status not in REVIEW_FILTERS:
        status = "recent"
    qs = (
        Review.objects.filter(REVIEW_FILTERS[status][1])
        .select_related("author", "shop")
        .order_by("-updated_at")
    )
    context = {
        **_tabs(request, "reviews"),
        "page": _page(request, qs),
        "status": status,
        "filters": [(key, label) for key, (label, _) in REVIEW_FILTERS.items()],
    }
    return render(request, "panel/reviews.html", context)


@staff_required
@require_POST
def review_hide(request, pk):
    review = get_object_or_404(Review, pk=pk)
    review.is_hidden = request.POST.get("hide") == "1"
    review.save(update_fields=["is_hidden", "updated_at"])  # الإشارة بتعيد حساب متوسط المحل
    if review.is_hidden:
        messages.success(request, "اتخفى التقييم ومبقاش بيتحسب في متوسط المحل.")
    else:
        messages.success(request, "التقييم رجع ظاهر.")
    return _back(request, "panel:reviews")


COMMENT_FILTERS = {
    "recent": ("الأحدث", Q(is_hidden=False)),
    "hidden": ("مخفي", Q(is_hidden=True)),
}


@staff_required
def comments(request):
    """تعليقات الإعلانات بتنشر على طول؛ هنا الإدارة تخفي المسيء منها."""
    status = request.GET.get("status", "recent")
    if status not in COMMENT_FILTERS:
        status = "recent"
    qs = (
        NoticeComment.objects.filter(COMMENT_FILTERS[status][1])
        .select_related("author", "notice")
        .order_by("-created_at")
    )
    context = {
        **_tabs(request, "comments"),
        "page": _page(request, qs),
        "status": status,
        "filters": [(key, label) for key, (label, _) in COMMENT_FILTERS.items()],
    }
    return render(request, "panel/comments.html", context)


@staff_required
@require_POST
def comment_hide(request, pk):
    comment = get_object_or_404(NoticeComment, pk=pk)
    comment.is_hidden = request.POST.get("hide") == "1"
    comment.save(update_fields=["is_hidden"])  # الإشارة بتعيد حساب عدد تعليقات الإعلان
    messages.success(request, "اتخفى التعليق." if comment.is_hidden else "التعليق رجع ظاهر.")
    return _back(request, "panel:comments")


USER_FILTERS = {
    "all": ("الكل", Q(is_staff=False)),
    "owners": ("أصحاب المحلات", Q(is_staff=False, account_type=User.AccountType.OWNER)),
    "customers": ("مستخدمين", Q(is_staff=False, account_type=User.AccountType.CUSTOMER)),
    "disabled": ("متعطّلة", Q(is_staff=False, is_active=False)),
}


@staff_required
def users(request):
    """الحسابات: تعطيل وتفعيل وحذف. حسابات الإدارة مش بتظهر هنا (بتتدار من /admin/)."""
    status = request.GET.get("status", "all")
    if status not in USER_FILTERS:
        status = "all"
    query = (request.GET.get("q") or "").strip()[:100]
    qs = User.objects.filter(USER_FILTERS[status][1]).select_related("shop")
    if query:
        qs = qs.filter(Q(phone__contains=query) | Q(name__icontains=query) | Q(shop__name__icontains=query))
    qs = qs.annotate(
        notice_total=Count("notices", distinct=True),
        comment_total=Count("notice_comments", distinct=True),
        review_total=Count("reviews", distinct=True),
    ).order_by("is_active", "-date_joined")
    context = {
        **_tabs(request, "users"),
        "page": _page(request, qs),
        "status": status,
        "query": query,
        "filters": [(key, label) for key, (label, _) in USER_FILTERS.items()],
    }
    return render(request, "panel/users.html", context)


def _managed_user(request, pk):
    """الحساب اللي الإدارة تقدر تتحكم فيه: مش حساب إدارة، ومش حسابك انت."""
    return get_object_or_404(User, pk=pk, is_staff=False, is_superuser=False)


@staff_required
@require_POST
def user_toggle(request, pk):
    user = _managed_user(request, pk)
    user.is_active = request.POST.get("active") == "1"
    user.save(update_fields=["is_active"])
    refresh_activity_counts(user)  # المتوسطات وعدد الإعجابات والتعليقات من غيره (أو معاه تاني)
    if user.is_active:
        messages.success(request, f"اتفعّل حساب {user.display_name}، ونشاطه رجع ظاهر.")
    else:
        messages.success(request, f"اتعطّل حساب {user.display_name}. مش هيقدر يدخل، ونشاطه اختفى من الموقع.")
    return _back(request, "panel:users")


@staff_required
def user_delete(request, pk):
    """حذف نهائي: صفحة تأكيد الأول، وبعدها كل حاجة تخص الحساب بتتمسح."""
    user = _managed_user(request, pk)
    if request.method == "POST":
        if request.POST.get("confirm_phone", "").strip() != user.phone:
            messages.error(request, "اكتب رقم الموبايل صح عشان تأكّد الحذف.")
            return redirect("panel:user_delete", pk=user.pk)
        name = user.display_name
        user.delete()  # بيمسح محله ومنتجاته وإعلاناته وتعليقاته وتقييماته وصوره
        messages.success(request, f"اتمسح حساب {name} نهائيًا بكل نشاطه.")
        return redirect("panel:users")
    shop = getattr(user, "shop", None)
    context = {
        **_tabs(request, "users"),
        "target": user,
        "shop": shop,
        "counts": {
            "notices": user.notices.count(),
            "comments": user.notice_comments.count(),
            "reviews": user.reviews.count(),
            "products": shop.products.count() if shop else 0,
        },
    }
    return render(request, "panel/user_delete.html", context)
