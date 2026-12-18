from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, prefetch_related_objects
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from core.ratelimit import too_many

from .formatting import WEEKDAY_NAMES, WEEKDAY_ORDER
from .forms import HoursFormSet, NoticeForm, ProductForm, ShopForm
from .models import Notice, OpeningHours, Product, Shop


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


def _page(request, queryset):
    """صفحة واحدة من النتايج + روابط الصفحة اللي قبلها واللي بعدها بنفس الفلاتر."""
    page = Paginator(queryset, settings.PAGE_SIZE).get_page(request.GET.get("page"))
    page.prev_url = _url_with(request, page=page.previous_page_number()) if page.has_previous() else ""
    page.next_url = _url_with(request, page=page.next_page_number()) if page.has_next() else ""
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


def shop_detail(request, pk):
    shop = get_object_or_404(
        Shop.objects.select_related("owner").prefetch_related("hours", "products"), pk=pk
    )
    state = shop.open_state()
    context = {
        "shop": shop,
        "state": state,
        "hours": shop.ordered_hours(),
        "products": shop.products.all(),
        "today": timezone.localtime().weekday(),
    }
    return render(request, "shops/shop_detail.html", context)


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
        form = ProductForm(request.POST)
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
        form = ProductForm(request.POST, instance=product)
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
        form = NoticeForm(request.POST)
        if too_many(f"notice:{request.user.pk}", limit=5, window=24 * 60 * 60):
            messages.error(request, "بعت إعلانات كتير النهاردة. جرّب تاني بكرة.")
            return redirect("notices")
        if form.is_valid():
            notice = form.save(commit=False)
            notice.author = request.user
            notice.is_approved = False
            notice.save()
            messages.success(request, "تم إرسال الإعلان. هينشر بعد مراجعة الإدارة.")
            return redirect("notices")

    approved = _page(request, Notice.objects.filter(is_approved=True).select_related("author"))
    mine = (
        Notice.objects.filter(author=request.user, is_approved=False)
        if request.user.is_authenticated
        else Notice.objects.none()
    )
    context = {"approved": approved, "mine": mine, "form": form}
    return render(request, "shops/notices.html", context)
