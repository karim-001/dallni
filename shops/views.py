from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Exists, F, OuterRef, Prefetch, Q, prefetch_related_objects
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.ratelimit import too_many

from .formatting import WEEKDAY_NAMES, WEEKDAY_ORDER
from .forms import HoursFormSet, NoticeCommentForm, NoticeForm, ProductForm, ProductRatingForm, ReviewForm, ShopForm
from .models import (
    Notice, NoticeComment, NoticeImage, NoticeLike, Notification, OpeningHours, Product, ProductRating, Review, Shop,
)


def _url_with(request, **overrides):
    """يبني رابط مع نفس فلاتر البحث الحالية بعد تغيير مفتاح واحد."""
    params = request.GET.copy()
    for key, value in overrides.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"


def _page(request, queryset, per_page=None, anchor=""):
    """صفحة واحدة من النتايج + روابط الصفحة اللي قبلها واللي بعدها بنفس الفلاتر."""
    page = Paginator(queryset, per_page or settings.PAGE_SIZE).get_page(request.GET.get("page"))
    page.prev_url = _url_with(request, page=page.previous_page_number()) + anchor if page.has_previous() else ""
    page.next_url = _url_with(request, page=page.next_page_number()) + anchor if page.has_next() else ""
    return page


def home(request):
    query = (request.GET.get("q") or "").strip()[:100]
    category = (request.GET.get("category") or "").strip()
    open_only = request.GET.get("open") == "1"
    trade = (request.GET.get("trade") or "").strip()
    now = timezone.localtime()

    # الفلترة والترتيب والتقسيم كلهم في قاعدة البيانات، فالصفحة بتجيب 20 محل بس.
    shops = Shop.objects.public().with_open_now(now)
    if query:
        shops = shops.search(query)
    if category in Shop.Category.values:
        shops = shops.filter(category=category)
    else:
        category = ""
    is_craft = category == Shop.Category.CRAFTSMAN
    # الصنايعية مالهمش مواعيد: فلتر "مفتوح دلوقتي" مش ليهم، وبدله فلتر الحرفة
    if is_craft:
        open_only = False
        if trade in Shop.Trade.values:
            shops = shops.filter(trade=trade)
        else:
            trade = ""
        shops = shops.order_by("-is_verified", "-rating_avg", "name")
    else:
        trade = ""
        if open_only:
            shops = shops.filter(is_open_now=True)
        shops = shops.order_by("-is_open_now", "-is_verified", "name")

    page = _page(request, shops)
    page_shops = list(page.object_list)
    # تفاصيل "يقفل/يفتح إمتى" للمحلات اللي ظاهرة بس.
    prefetch_related_objects(page_shops, "hours")
    cards = [{"shop": shop, "state": shop.open_state(now)} for shop in page_shops]

    chips = [{"label": "الكل", "value": "", "url": _url_with(request, category="", trade=None, page=None), "active": category == ""}]
    for value, label in Shop.Category.choices:
        chips.append(
            {
                "label": label,
                "value": value,
                "url": _url_with(request, category=value, trade=None, open=None if value == Shop.Category.CRAFTSMAN else request.GET.get("open"), page=None),
                "active": category == value,
            }
        )
    trade_chips = []
    if is_craft:
        trade_chips = [{"label": "كل الحرف", "url": _url_with(request, trade=None, page=None), "active": trade == ""}]
        trade_chips += [
            {"label": label, "url": _url_with(request, trade=value, page=None), "active": trade == value}
            for value, label in Shop.Trade.choices
        ]

    totals = Shop.objects.public().aggregate(
        shop_count=Count("pk"), verified_count=Count("pk", filter=Q(is_verified=True))
    )
    context = {
        "cards": cards,
        "page": page,
        "result_count": page.paginator.count,
        "chips": chips,
        "query": query,
        "category": category,
        "open_only": open_only,
        "is_craft": is_craft,
        "trade_chips": trade_chips,
        "open_toggle_url": _url_with(request, open=None if open_only else "1", page=None),
        **totals,
    }
    return render(request, "shops/home.html", context)


REVIEWS_PER_PAGE = 10


def shop_detail(request, pk, review_form=None):
    user = request.user
    # محل صاحبه متعطّل: مخفي عن الناس، والإدارة بس تقدر تشوفه
    shops = Shop.objects if user.is_staff else Shop.objects.public()
    shop = get_object_or_404(shops.select_related("owner").prefetch_related("hours", "products"), pk=pk)
    is_owner = user.is_authenticated and shop.owner_id == user.pk
    products = list(shop.products.all())

    visible = Review.objects.filter(shop=shop).visible()
    # توزيع النجوم (5 → 1) في استعلام واحد
    counts = visible.aggregate(**{f"s{i}": Count("pk", filter=Q(rating=i)) for i in range(1, 6)})
    distribution = [(i, counts[f"s{i}"]) for i in range(5, 0, -1)]

    my_review = None
    my_product_ratings = {}
    if user.is_authenticated and not is_owner:
        my_review = Review.objects.filter(shop=shop, author=user).first()
        my_product_ratings = dict(
            ProductRating.objects.filter(author=user, product__shop=shop).values_list("product_id", "rating")
        )
    for product in products:
        product.my_rating = my_product_ratings.get(product.pk)
    # المنتجات اللي عليها عرض الأول
    products.sort(key=lambda product: not product.on_sale)

    reviews = _page(
        request,
        visible.exclude(comment="").select_related("author").order_by("-updated_at"),
        per_page=REVIEWS_PER_PAGE,
        anchor="#reviews",
    )
    # المواعيد تبدأ بالنهارده، وبعدها باقي الأسبوع بالترتيب
    today = timezone.localtime().weekday()
    hours = shop.ordered_hours()
    start = next((i for i, (weekday, _, _) in enumerate(hours) if weekday == today), 0)
    context = {
        "shop": shop,
        "state": shop.open_state(),
        "hours": hours[start:] + hours[:start],
        "products": products,
        "offers_count": sum(1 for product in products if product.on_sale),
        "today": today,
        "is_owner": is_owner,
        "distribution": distribution,
        "reviews": reviews,
        "my_review": my_review,
        "review_form": review_form or ReviewForm(instance=my_review),
        "login_url": f"{reverse('login')}?next={reverse('shop_detail', args=[shop.pk])}%23reviews",
    }
    return render(request, "shops/shop_detail.html", context)


def _rating_guard(request, shop):
    """يرجع redirect لو المستخدم مينفعش يقيّم (مش داخل، أو صاحب المحل)، وإلا None."""
    back = reverse("shop_detail", args=[shop.pk]) + "#reviews"
    if not request.user.is_authenticated:
        return redirect(f"{reverse('login')}?next={back.replace('#', '%23')}")
    if shop.owner_id == request.user.pk:
        messages.error(request, "مينفعش تقيّم محلك أو منتجاتك.")
        return redirect(back)
    if too_many(f"rate:{request.user.pk}", limit=30, window=24 * 60 * 60):
        messages.error(request, "قيّمت كتير النهاردة. جرّب تاني بكرة.")
        return redirect(back)
    return None


@require_POST
def review_submit(request, pk):
    shop = get_object_or_404(Shop.objects.public(), pk=pk)
    blocked = _rating_guard(request, shop)
    if blocked:
        return blocked
    existing = Review.objects.filter(shop=shop, author=request.user).first()
    form = ReviewForm(request.POST, instance=existing)
    if not form.is_valid():
        return shop_detail(request, pk, review_form=form)
    review = form.save(commit=False)
    review.shop = shop
    review.author = request.user
    review.save()
    messages.success(request, "اتعدّل تقييمك." if existing else "شكرًا! تقييمك اتنشر.")
    return redirect(reverse("shop_detail", args=[shop.pk]) + "#reviews")


@require_POST
@login_required
def review_delete(request, pk):
    deleted, _ = Review.objects.filter(shop_id=pk, author=request.user).delete()
    if deleted:
        messages.success(request, "اتمسح تقييمك.")
    return redirect(reverse("shop_detail", args=[pk]) + "#reviews")


@require_POST
def product_rate(request, pk):
    product = get_object_or_404(Product.objects.select_related("shop"), pk=pk, shop__owner__is_active=True)
    blocked = _rating_guard(request, product.shop)
    if blocked:
        return blocked
    form = ProductRatingForm(request.POST)
    if form.is_valid():
        ProductRating.objects.update_or_create(
            product=product, author=request.user, defaults={"rating": form.cleaned_data["rating"]}
        )
        messages.success(request, f"اتسجّل تقييمك لـ «{product.name}».")
    else:
        messages.error(request, "اختار عدد النجوم الأول.")
    return redirect(reverse("shop_detail", args=[product.shop_id]) + f"#product-{product.pk}")


def _hours_initial(shop):
    existing = {row.weekday: row for row in shop.hours.all()} if shop.pk else {}
    initial = []
    for weekday in WEEKDAY_ORDER:
        row = existing.get(weekday)
        initial.append(
            {
                "weekday": weekday,
                "is_closed": bool(row.is_closed) if row else False,
                "open_time": row.open_time.strftime("%H:%M") if row and row.open_time else "09:00",
                "close_time": row.close_time.strftime("%H:%M") if row and row.close_time else "22:00",
            }
        )
    return initial


def _label_hours(formset):
    for form in formset.forms:
        raw = form["weekday"].value()
        try:
            weekday = int(raw)
        except (TypeError, ValueError):
            weekday = None
        form.weekday_name = WEEKDAY_NAMES.get(weekday, "")


def _save_hours(shop, formset):
    for form in formset:
        if not form.cleaned_data:
            continue
        weekday = form.cleaned_data["weekday"]
        is_closed = form.cleaned_data.get("is_closed", False)
        OpeningHours.objects.update_or_create(
            shop=shop,
            weekday=weekday,
            defaults={
                "is_closed": is_closed,
                "open_time": None if is_closed else form.cleaned_data.get("open_time"),
                "close_time": None if is_closed else form.cleaned_data.get("close_time"),
            },
        )


def _hours_ok(form, formset):
    """الصنايعي مالوش مواعيد، فمش بنراجعها."""
    if form.cleaned_data.get("category") == Shop.Category.CRAFTSMAN:
        return True
    return formset.is_valid()


def _save_or_clear_hours(shop, formset):
    if shop.is_craftsman:
        shop.hours.all().delete()
    else:
        _save_hours(shop, formset)


@login_required
def my_shop(request):
    shop = getattr(request.user, "shop", None)
    if shop is None:
        return redirect("shop_create")
    context = {
        "shop": shop,
        "state": shop.open_state(),
        "products": shop.products.all(),
    }
    return render(request, "shops/my_shop.html", context)


@login_required
def shop_create(request):
    if getattr(request.user, "shop", None):
        return redirect("shop_edit")

    if request.method == "POST":
        form = ShopForm(request.POST, request.FILES)
        formset = HoursFormSet(request.POST, initial=_hours_initial(Shop()))
        _label_hours(formset)
        if form.is_valid() and _hours_ok(form, formset):
            shop = form.save(commit=False)
            shop.owner = request.user
            shop.save()
            _save_or_clear_hours(shop, formset)
            request.user.make_owner()
            if shop.is_craftsman:
                messages.success(request, "تم إنشاء صفحتك. الناس هتقدر تلاقيك بحرفتك وتتصل بيك.")
            else:
                messages.success(request, "تم إنشاء صفحة المحل. تقدر تضيف منتجاتك دلوقتي.")
            return redirect("my_shop")
    else:
        form = ShopForm()
        formset = HoursFormSet(initial=_hours_initial(Shop()))
        _label_hours(formset)

    return render(
        request,
        "shops/shop_form.html",
        {"form": form, "formset": formset, "is_new": True, "shop": None},
    )


@login_required
def shop_edit(request):
    shop = getattr(request.user, "shop", None)
    if shop is None:
        return redirect("shop_create")

    if request.method == "POST":
        form = ShopForm(request.POST, request.FILES, instance=shop)
        formset = HoursFormSet(request.POST, initial=_hours_initial(shop))
        _label_hours(formset)
        if form.is_valid() and _hours_ok(form, formset):
            shop = form.save()
            _save_or_clear_hours(shop, formset)
            messages.success(request, "تم تحديث بيانات المحل.")
            return redirect("my_shop")
    else:
        form = ShopForm(instance=shop)
        formset = HoursFormSet(initial=_hours_initial(shop))
        _label_hours(formset)

    return render(
        request,
        "shops/shop_form.html",
        {"form": form, "formset": formset, "is_new": False, "shop": shop},
    )


@login_required
def product_create(request):
    shop = getattr(request.user, "shop", None)
    if shop is None:
        return redirect("shop_create")
    if shop.is_craftsman:
        messages.info(request, "صفحة الصنايعي من غير منتجات: الناس بتتصل بيك وتتفق على السعر.")
        return redirect("my_shop")

    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            product = form.save(commit=False)
            product.shop = shop
            product.save()
            messages.success(request, "تم إضافة المنتج.")
            return redirect("my_shop")
    else:
        form = ProductForm()

    return render(request, "shops/product_form.html", {"form": form, "shop": shop, "is_new": True})


@login_required
def product_edit(request, pk):
    shop = getattr(request.user, "shop", None)
    if shop is None:
        return redirect("shop_create")
    product = get_object_or_404(Product, pk=pk, shop=shop)

    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, "تم تعديل المنتج.")
            return redirect("my_shop")
    else:
        form = ProductForm(instance=product)

    return render(
        request,
        "shops/product_form.html",
        {"form": form, "shop": shop, "product": product, "is_new": False},
    )


@login_required
def product_delete(request, pk):
    shop = getattr(request.user, "shop", None)
    if shop is None:
        return redirect("shop_create")
    product = get_object_or_404(Product, pk=pk, shop=shop)

    if request.method == "POST":
        product.delete()
        messages.success(request, "تم حذف المنتج.")
        return redirect("my_shop")

    return render(request, "shops/product_confirm_delete.html", {"product": product, "shop": shop})


NOTICE_COMMENTS_PER_PAGE = 20
NOTICE_PREVIEW_COMMENTS = 2


def _public_notices(request):
    """الإعلانات المنشورة، الأحدث نشرًا الأول، ومعاها "أنا عامل إعجاب؟" للحساب الحالي."""
    qs = (
        Notice.objects.filter(is_approved=True, author__is_active=True)
        .select_related("author")
        .prefetch_related("images")
        .order_by(F("approved_at").desc(nulls_last=True), "-created_at")
    )
    if request.user.is_authenticated:
        qs = qs.annotate(
            liked=Exists(NoticeLike.objects.filter(notice=OuterRef("pk"), user=request.user))
        )
    return qs


def _safe_next(request, fallback):
    target = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback


def notices(request):
    """صفحة مشاهدة بس: الإعلانات كبوستات (صاحبها، تاريخ النشر، إعجابات، آخر تعليقين)."""
    latest = (
        NoticeComment.objects.filter(is_hidden=False, author__is_active=True, parent__isnull=True)
        .select_related("author")
        .order_by("-created_at")
    )
    page = _page(
        request,
        _public_notices(request).prefetch_related(
            Prefetch("comments", queryset=latest[:NOTICE_PREVIEW_COMMENTS], to_attr="latest_comments")
        ),
    )
    return render(request, "shops/notices.html", {"approved": page})


def notice_detail(request, pk):
    notice = get_object_or_404(_public_notices(request), pk=pk)
    visible_replies = NoticeComment.objects.filter(is_hidden=False, author__is_active=True).select_related("author")
    comments = _page(
        request,
        notice.comments.filter(is_hidden=False, author__is_active=True, parent__isnull=True)
        .select_related("author")
        .prefetch_related(Prefetch("replies", queryset=visible_replies, to_attr="visible_replies")),
        per_page=NOTICE_COMMENTS_PER_PAGE,
        anchor="#comments",
    )
    context = {
        "notice": notice,
        "comments": comments,
        "comment_form": NoticeCommentForm(),
        "login_url": f"{reverse('login')}?next={reverse('notice_detail', args=[notice.pk])}%23comments",
    }
    return render(request, "shops/notice_detail.html", context)


@login_required
def notice_create(request):
    """صفحة "أضف إعلان": الإعلان بيروح للمراجعة، وتحت الفورم إعلاناتي اللي لسه ما اتنشرتش."""
    form = NoticeForm()
    if request.method == "POST":
        form = NoticeForm(request.POST, request.FILES)
        if too_many(f"notice:{request.user.pk}", limit=5, window=24 * 60 * 60):
            messages.error(request, "بعت إعلانات كتير النهاردة. جرّب تاني بكرة.")
            return redirect("notice_create")
        if form.is_valid():
            notice = form.save(commit=False)
            notice.author = request.user
            notice.is_approved = False
            notice.save()
            for image in form.cleaned_data["images"]:
                NoticeImage.objects.create(notice=notice, image=image)
            messages.success(request, "تم إرسال الإعلان. هينشر بعد مراجعة الإدارة.")
            return redirect("notice_create")

    mine = Notice.objects.filter(author=request.user, is_approved=False).prefetch_related("images")
    return render(request, "shops/notice_form.html", {"form": form, "mine": mine})


def _login_for(request, notice, anchor=""):
    return redirect(f"{reverse('login')}?next={reverse('notice_detail', args=[notice.pk])}{anchor}")


@require_POST
def notice_like(request, pk):
    notice = get_object_or_404(Notice, pk=pk, is_approved=True, author__is_active=True)
    if not request.user.is_authenticated:
        return _login_for(request, notice)
    if too_many(f"like:{request.user.pk}", limit=300, window=24 * 60 * 60):
        messages.error(request, "إعجابات كتير النهاردة. جرّب تاني بكرة.")
    else:
        like = NoticeLike.objects.filter(notice=notice, user=request.user).first()
        if like:
            like.delete()
            # شال الإعجاب: الإشعار اللي لسه ما اتقراش يتشال كمان
            Notification.objects.filter(
                kind=Notification.Kind.LIKE, notice=notice, actor=request.user, is_read=False
            ).delete()
        else:
            NoticeLike.objects.create(notice=notice, user=request.user)
            Notification.send(notice.author, Notification.Kind.LIKE, notice, actor=request.user)
    return redirect(_safe_next(request, reverse("notice_detail", args=[notice.pk])))


@require_POST
def notice_comment(request, pk):
    notice = get_object_or_404(Notice, pk=pk, is_approved=True, author__is_active=True)
    if not request.user.is_authenticated:
        return _login_for(request, notice, "%23comments")
    detail = reverse("notice_detail", args=[notice.pk])
    if too_many(f"comment:{request.user.pk}", limit=30, window=24 * 60 * 60):
        messages.error(request, "علّقت كتير النهاردة. جرّب تاني بكرة.")
        return redirect(detail + "#comments")
    form = NoticeCommentForm(request.POST)
    if not form.is_valid():
        messages.error(request, form.errors["body"][0])
        return redirect(detail + "#comments")
    parent = None
    parent_id = request.POST.get("parent")
    if parent_id:
        parent = NoticeComment.objects.filter(
            pk=parent_id, notice=notice, is_hidden=False, author__is_active=True
        ).first()
        if parent is None:
            messages.error(request, "التعليق اللي بترد عليه مبقاش موجود.")
            return redirect(detail + "#comments")
        parent = parent.parent or parent  # الرد على رد بيتحط تحت نفس التعليق الأساسي
    comment = form.save(commit=False)
    comment.notice = notice
    comment.author = request.user
    comment.parent = parent
    comment.save()
    _notify_comment(comment)
    return redirect(f"{detail}#comment-{comment.pk}")


def _notify_comment(comment):
    """تعليق جديد: صاحب الإعلان يعرف، ولو رد: صاحب التعليق الأساسي واللي في الخيط يعرفوا."""
    notice, actor = comment.notice, comment.author
    told = {actor.pk}
    if comment.parent_id:
        thread = [comment.parent.author] + [
            reply.author
            for reply in comment.parent.replies.filter(is_hidden=False, author__is_active=True).select_related("author")
        ]
        for person in thread:
            if person.pk not in told:
                Notification.send(person, Notification.Kind.REPLY, notice, actor=actor, comment=comment)
                told.add(person.pk)
    if notice.author_id not in told:
        Notification.send(notice.author, Notification.Kind.COMMENT, notice, actor=actor, comment=comment)


@login_required
def notifications(request):
    """إشعاراتي: الجديد بيبان مميّز، وبعد ما الصفحة تتفتح كله بيتعلّم إنه اتقرا."""
    page = _page(
        request,
        Notification.objects.filter(recipient=request.user)
        .exclude(actor__is_active=False)
        .select_related("actor", "notice", "comment"),
    )
    unread_ids = [item.pk for item in page.object_list if not item.is_read]
    response = render(request, "shops/notifications.html", {"page": page, "unread_ids": unread_ids})
    if unread_ids:
        Notification.objects.filter(pk__in=unread_ids).update(is_read=True)
    return response


@login_required
@require_POST
def notifications_read_all(request):
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
    messages.success(request, "كل الإشعارات اتعلّمت إنها اتقرت.")
    return redirect("notifications")


@login_required
@require_POST
def notice_comment_delete(request, pk):
    comment = get_object_or_404(NoticeComment, pk=pk)
    if comment.author_id != request.user.pk and not request.user.is_staff:
        messages.error(request, "تقدر تمسح تعليقاتك انت بس.")
    else:
        comment.delete()
        messages.success(request, "اتمسح التعليق.")
    return redirect(reverse("notice_detail", args=[comment.notice_id]) + "#comments")
