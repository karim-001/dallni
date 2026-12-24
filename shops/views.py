from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, prefetch_related_objects
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.ratelimit import too_many

from .formatting import WEEKDAY_NAMES, WEEKDAY_ORDER
from .forms import HoursFormSet, NoticeForm, ProductForm, ProductRatingForm, ReviewForm, ShopForm
from .models import Notice, NoticeImage, OpeningHours, Product, ProductRating, Review, Shop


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
    now = timezone.localtime()

    # الفلترة والترتيب والتقسيم كلهم في قاعدة البيانات، فالصفحة بتجيب 20 محل بس.
    shops = Shop.objects.with_open_now(now)
    if query:
        shops = shops.search(query)
    if category in Shop.Category.values:
        shops = shops.filter(category=category)
    else:
        category = ""
    if open_only:
        shops = shops.filter(is_open_now=True)
    shops = shops.order_by("-is_open_now", "-is_verified", "name")

    page = _page(request, shops)
    page_shops = list(page.object_list)
    # تفاصيل "يقفل/يفتح إمتى" للمحلات اللي ظاهرة بس.
    prefetch_related_objects(page_shops, "hours")
    cards = [{"shop": shop, "state": shop.open_state(now)} for shop in page_shops]

    chips = [{"label": "الكل", "value": "", "url": _url_with(request, category="", page=None), "active": category == ""}]
    for value, label in Shop.Category.choices:
        chips.append(
            {
                "label": label,
                "value": value,
                "url": _url_with(request, category=value, page=None),
                "active": category == value,
            }
        )

    totals = Shop.objects.aggregate(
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
        "open_toggle_url": _url_with(request, open=None if open_only else "1", page=None),
        **totals,
    }
    return render(request, "shops/home.html", context)


REVIEWS_PER_PAGE = 10


def shop_detail(request, pk, review_form=None):
    shop = get_object_or_404(
        Shop.objects.select_related("owner").prefetch_related("hours", "products"), pk=pk
    )
    user = request.user
    is_owner = user.is_authenticated and shop.owner_id == user.pk
    products = list(shop.products.all())

    visible = Review.objects.filter(shop=shop, is_hidden=False)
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
    shop = get_object_or_404(Shop, pk=pk)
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
    product = get_object_or_404(Product.objects.select_related("shop"), pk=pk)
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
        form = ShopForm(request.POST)
        formset = HoursFormSet(request.POST, initial=_hours_initial(Shop()))
        _label_hours(formset)
        if form.is_valid() and formset.is_valid():
            shop = form.save(commit=False)
            shop.owner = request.user
            shop.save()
            _save_hours(shop, formset)
            request.user.make_owner()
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
        form = ShopForm(request.POST, instance=shop)
        formset = HoursFormSet(request.POST, initial=_hours_initial(shop))
        _label_hours(formset)
        if form.is_valid() and formset.is_valid():
            form.save()
            _save_hours(shop, formset)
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


def notices(request):
    form = NoticeForm()
    if request.method == "POST":
        if not request.user.is_authenticated:
            return redirect(f"{reverse('login')}?next={reverse('notices')}")
        form = NoticeForm(request.POST, request.FILES)
        if too_many(f"notice:{request.user.pk}", limit=5, window=24 * 60 * 60):
            messages.error(request, "بعت إعلانات كتير النهاردة. جرّب تاني بكرة.")
            return redirect("notices")
        if form.is_valid():
            notice = form.save(commit=False)
            notice.author = request.user
            notice.is_approved = False
            notice.save()
            for image in form.cleaned_data["images"]:
                NoticeImage.objects.create(notice=notice, image=image)
            messages.success(request, "تم إرسال الإعلان. هينشر بعد مراجعة الإدارة.")
            return redirect("notices")

    approved = _page(
        request,
        Notice.objects.filter(is_approved=True).select_related("author").prefetch_related("images"),
    )
    # إعلاناتي اللي لسه ما اتنشرتش: قيد المراجعة أو اترفضت
    mine = (
        Notice.objects.filter(author=request.user, is_approved=False).prefetch_related("images")
        if request.user.is_authenticated
        else Notice.objects.none()
    )
    context = {"approved": approved, "mine": mine, "form": form}
    return render(request, "shops/notices.html", context)
