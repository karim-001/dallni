from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .formatting import fmt_count
from .forms import ProductForm
from .models import Notice, NoticeComment, NoticeLike, Notification, OpeningHours, Product, Review, Shop

# 2026-12-14 يوم اثنين (weekday = 0)
MONDAY = datetime(2026, 12, 14)


def at(day_offset, hour, minute=0):
    """وقت بتوقيت القاهرة: day_offset أيام بعد الاثنين."""
    naive = MONDAY + timedelta(days=day_offset, hours=hour, minutes=minute)
    return timezone.make_aware(naive)


_phone_counter = iter(range(10_000_000, 99_999_999))


def make_user(phone=None, password="Strong-pass-123"):
    phone = phone or f"010{next(_phone_counter)}"
    return User.objects.create_user(phone=phone, password=password)


def make_shop(hours=None, **fields):
    """hours: {weekday: (open, close)} أو {weekday: None} لليوم المقفول. الافتراضي 9ص-10م كل يوم."""
    defaults = {"name": "محل تجربة", "phone": "01012345678", "address": "شارع التجربة"}
    defaults.update(fields)
    shop = Shop.objects.create(owner=fields.pop("owner", None) or make_user(), **{
        k: v for k, v in defaults.items() if k != "owner"
    })
    if hours is None:
        hours = {day: (time(9), time(22)) for day in range(7)}
    for day, value in hours.items():
        if value is None:
            OpeningHours.objects.create(shop=shop, weekday=day, is_closed=True)
        else:
            OpeningHours.objects.create(shop=shop, weekday=day, open_time=value[0], close_time=value[1])
    return shop


class OpenStateTests(TestCase):
    def test_daytime_shift(self):
        shop = make_shop()
        self.assertTrue(shop.open_state(at(0, 12)).is_open)
        self.assertEqual(shop.open_state(at(0, 12)).closes_at, time(22))
        before = shop.open_state(at(0, 8))
        self.assertFalse(before.is_open)
        self.assertEqual((before.opens_at, before.opens_in_days), (time(9), 0))

    def test_after_closing_opens_tomorrow(self):
        state = make_shop().open_state(at(0, 23))
        self.assertFalse(state.is_open)
        self.assertEqual((state.opens_at, state.opens_in_days), (time(9), 1))
        self.assertIn("بكرة", state.detail)

    def test_overnight_shift(self):
        shop = make_shop({day: (time(18), time(2)) for day in range(7)})
        self.assertTrue(shop.open_state(at(0, 23)).is_open)
        self.assertTrue(shop.open_state(at(1, 1)).is_open)   # بعد نص الليل
        self.assertFalse(shop.open_state(at(1, 3)).is_open)
        self.assertFalse(shop.open_state(at(1, 12)).is_open)

    def test_overnight_from_yesterday_when_today_closed(self):
        hours = {day: (time(18), time(2)) for day in range(7)}
        hours[1] = None  # الثلاثاء مقفول
        shop = make_shop(hours)
        self.assertTrue(shop.open_state(at(1, 1)).is_open)   # وردية الاثنين لسه شغالة
        self.assertFalse(shop.open_state(at(1, 20)).is_open)

    def test_closed_day_points_to_next_weekday(self):
        hours = {day: None for day in range(7)}
        hours[3] = (time(10), time(14))  # الخميس بس
        state = make_shop(hours).open_state(at(0, 12))
        self.assertFalse(state.is_open)
        self.assertEqual((state.opens_in_days, state.opens_weekday), (3, "الخميس"))

    def test_no_hours(self):
        state = make_shop(hours={}).open_state(at(0, 12))
        self.assertFalse(state.has_hours)

    def test_database_filter_matches_open_state(self):
        """is_open_now (من قاعدة البيانات) لازم يطابق open_state() في كل الحالات."""
        make_shop()
        make_shop({day: (time(18), time(2)) for day in range(7)})
        make_shop({0: None, 1: (time(20), time(4)), 2: (time(8), time(8)), 3: None,
                   4: (time(0), time(23, 59)), 5: (time(13), time(1)), 6: None})
        make_shop(hours={})
        now = at(0, 0)
        while now < at(8, 0):
            for shop in Shop.objects.with_open_now(now).prefetch_related("hours"):
                self.assertEqual(shop.is_open_now, shop.open_state(now).is_open, (shop.pk, now))
            now += timedelta(minutes=30)


class SearchTests(TestCase):
    def test_arabic_spelling_variants(self):
        make_shop(name="صيدلية أحمد", address="أمام مستشفى البلد")
        for query in ["صيدليه", "احمد", "مستشفي", "صيدلية أحمد"]:
            self.assertEqual(Shop.objects.search(query).count(), 1, query)
        self.assertEqual(Shop.objects.search("صيدلية محمود").count(), 0)

    def test_products_are_searchable_and_follow_changes(self):
        shop = make_shop(name="سوبر ماركت")
        product = Product.objects.create(shop=shop, name="بنادول", price=Decimal("50"))
        self.assertEqual(Shop.objects.search("بنادول").count(), 1)
        product.delete()
        self.assertEqual(Shop.objects.search("بنادول").count(), 0)


class HomeViewTests(TestCase):
    def test_pagination_and_count(self):
        for i in range(25):
            make_shop(name=f"محل {i:02d}")
        page1 = self.client.get(reverse("home"))
        self.assertEqual(page1.context["result_count"], 25)
        self.assertEqual(len(page1.context["cards"]), 20)
        page2 = self.client.get(reverse("home"), {"page": 2})
        self.assertEqual(len(page2.context["cards"]), 5)

    def test_open_filter_and_category(self):
        make_shop(name="مفتوح", category="cafe", hours={d: (time(0), time(23, 59)) for d in range(7)})
        make_shop(name="مقفول", category="cafe", hours={d: None for d in range(7)})
        make_shop(name="صيدلية", category="pharmacy")
        response = self.client.get(reverse("home"), {"category": "cafe", "open": "1"})
        names = [card["shop"].name for card in response.context["cards"]]
        self.assertEqual(names, ["مفتوح"])

    def test_open_shops_listed_first(self):
        make_shop(name="أ مقفول", hours={d: None for d in range(7)})
        make_shop(name="ي مفتوح", hours={d: (time(0), time(23, 59)) for d in range(7)})
        response = self.client.get(reverse("home"))
        self.assertEqual(response.context["cards"][0]["shop"].name, "ي مفتوح")


class ShopPageTests(TestCase):
    def test_hours_start_with_today(self):
        shop = make_shop()
        response = self.client.get(reverse("shop_detail", args=[shop.pk]))
        weekdays = [weekday for weekday, _, _ in response.context["hours"]]
        self.assertEqual(weekdays[0], timezone.localtime().weekday())
        self.assertEqual(sorted(weekdays), list(range(7)))

    def test_whole_card_and_call_links(self):
        shop = make_shop(name="محل الكارت")
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn(f'class="shop-card__link" href="{reverse("shop_detail", args=[shop.pk])}"', html)
        self.assertIn(f'href="{shop.tel_link}"', html)
        page = self.client.get(reverse("shop_detail", args=[shop.pk])).content.decode()
        self.assertIn('class="action-bar"', page)


class OwnerTests(TestCase):
    def setUp(self):
        self.owner = make_user()
        self.shop = make_shop(owner=self.owner)
        self.client.force_login(self.owner)

    def test_one_shop_per_account(self):
        response = self.client.get(reverse("shop_create"))
        self.assertRedirects(response, reverse("shop_edit"))

    def test_cannot_edit_someone_elses_product(self):
        other = make_shop()
        product = Product.objects.create(shop=other, name="x", price=1)
        response = self.client.get(reverse("product_edit", args=[product.pk]))
        self.assertEqual(response.status_code, 404)

    def test_negative_price_rejected(self):
        form = ProductForm(data={"name": "x", "price": "-5"})
        self.assertFalse(form.is_valid())
        self.assertIn("price", form.errors)


class NoticeTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user()

    def test_pending_hidden_approved_public(self):
        Notice.objects.create(author=self.user, title="معلق", body="x")
        Notice.objects.create(author=self.user, title="منشور", body="x", is_approved=True)
        response = self.client.get(reverse("notices"))
        titles = [n.title for n in response.context["approved"]]
        self.assertEqual(titles, ["منشور"])

    def test_author_sees_own_pending(self):
        Notice.objects.create(author=self.user, title="معلق", body="x")
        self.client.force_login(self.user)
        response = self.client.get(reverse("notice_create"))
        self.assertEqual([n.title for n in response.context["mine"]], ["معلق"])

    def test_post_requires_login_and_stays_pending(self):
        response = self.client.post(reverse("notice_create"), {"title": "t", "body": "b"})
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])
        self.assertEqual(Notice.objects.count(), 0)
        self.client.force_login(self.user)
        self.client.post(reverse("notice_create"), {"title": "t", "body": "b"})
        self.assertFalse(Notice.objects.get().is_approved)

    def test_notice_rate_limit(self):
        self.client.force_login(self.user)
        for i in range(7):
            self.client.post(reverse("notice_create"), {"title": f"t{i}", "body": "b"})
        self.assertEqual(Notice.objects.count(), 5)


class CountTests(TestCase):
    def test_egyptian_counting(self):
        forms = "نتيجة,نتيجتين,نتايج"
        self.assertEqual(fmt_count(1, forms), "نتيجة واحدة")
        self.assertEqual(fmt_count(2, forms), "نتيجتين")
        self.assertEqual(fmt_count(10, forms), "10 نتايج")
        self.assertEqual(fmt_count(11, forms), "11 نتيجة")
        self.assertEqual(fmt_count(0, forms), "0 نتيجة")
        self.assertEqual(fmt_count(1, "محل,محلين,محلات"), "محل واحد")


# ---- الصور ----
import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image

from .models import NoticeImage

_MEDIA = tempfile.mkdtemp(prefix="dallni-media-")


def make_image(name="photo.jpg", size=(2400, 1800), fmt="JPEG", gps=False):
    buf = BytesIO()
    image = Image.new("RGB", size, (15, 185, 129))
    kwargs = {}
    if gps:
        exif = Image.Exif()
        exif[0x010F] = "PhoneMaker"          # Make
        exif[0x8825] = {1: "N", 2: (30.0, 1.0, 0.0)}  # GPSInfo
        kwargs["exif"] = exif
    image.save(buf, format=fmt, **kwargs)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


@override_settings(MEDIA_ROOT=_MEDIA)
class ImageTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(_MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        self.user = make_user()
        self.client.force_login(self.user)

    def test_notice_with_images_is_resized_webp_without_exif(self):
        response = self.client.post(
            reverse("notice_create"),
            {"title": "عربية للبيع", "body": "تفاصيل", "images": [make_image(gps=True), make_image("b.png", fmt="PNG")]},
        )
        self.assertEqual(response.status_code, 302)
        notice = Notice.objects.get()
        self.assertEqual(notice.images.count(), 2)
        stored = notice.images.first().image
        self.assertTrue(stored.name.endswith(".webp"))
        with Image.open(stored.path) as img:
            self.assertEqual(img.format, "WEBP")
            self.assertLessEqual(max(img.size), 1600)
            self.assertFalse(img.getexif())

    def test_too_many_notice_images_rejected(self):
        images = [make_image(f"{i}.jpg", size=(50, 50)) for i in range(4)]
        response = self.client.post(reverse("notice_create"), {"title": "t", "body": "b", "images": images})
        self.assertEqual(response.status_code, 200)
        self.assertIn("images", response.context["form"].errors)
        self.assertEqual(Notice.objects.count(), 0)

    def test_fake_image_rejected(self):
        fake = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
        response = self.client.post(reverse("notice_create"), {"title": "t", "body": "b", "images": [fake]})
        self.assertIn("images", response.context["form"].errors)

    def test_product_image_upload_replace_and_delete(self):
        shop = make_shop(owner=self.user)
        self.client.post(reverse("product_create"), {"name": "عيش", "price": "5", "note": "", "image": make_image()})
        product = Product.objects.get(shop=shop)
        first = product.image.path
        self.assertTrue(first.endswith(".webp"))
        self.client.post(
            reverse("product_edit", args=[product.pk]),
            {"name": "عيش", "price": "5", "note": "", "image": make_image("new.jpg", size=(300, 300))},
        )
        product.refresh_from_db()
        self.assertNotEqual(product.image.path, first)
        import os
        self.assertFalse(os.path.exists(first))  # القديمة اتمسحت
        second = product.image.path
        self.client.post(reverse("product_delete", args=[product.pk]))
        self.assertFalse(os.path.exists(second))

    def test_notice_images_shown_on_public_page(self):
        notice = Notice.objects.create(author=self.user, title="t", body="b", is_approved=True)
        NoticeImage.objects.create(notice=notice, image=SimpleUploadedFile("a.webp", b"x"))
        html = self.client.get(reverse("notices")).content.decode()
        self.assertIn('class="gallery gallery--1"', html)

    def test_product_remove_image(self):
        import os
        shop = make_shop(owner=self.user)
        self.client.post(reverse("product_create"), {"name": "عيش", "price": "5", "note": "", "image": make_image()})
        product = Product.objects.get(shop=shop)
        path = product.image.path
        self.client.post(
            reverse("product_edit", args=[product.pk]),
            {"name": "عيش", "price": "5", "note": "", "remove_image": "on"},
        )
        product.refresh_from_db()
        self.assertFalse(product.image)
        self.assertFalse(os.path.exists(path))


# ---- التقييمات ----
from .models import ProductRating, Review
from .formatting import fmt_rating, stars_step


class ReviewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = make_user()
        self.shop = make_shop(owner=self.owner)
        self.customer = User.objects.create_user(phone="01033333333", password="x", name="سارة")
        self.url = reverse("review_submit", args=[self.shop.pk])

    def test_customer_reviews_and_average_updates(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.url, {"rating": "4", "comment": "خدمة كويسة"})
        self.assertEqual(response.status_code, 302)
        other = make_user()
        self.client.force_login(other)
        self.client.post(self.url, {"rating": "5", "comment": ""})
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rating_count, 2)
        self.assertEqual(float(self.shop.rating_avg), 4.5)

    def test_second_review_edits_the_first(self):
        self.client.force_login(self.customer)
        self.client.post(self.url, {"rating": "2", "comment": "أول مرة"})
        self.client.post(self.url, {"rating": "5", "comment": "اتحسنوا"})
        review = Review.objects.get()
        self.assertEqual((review.rating, review.comment), (5, "اتحسنوا"))
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rating_count, 1)

    def test_rating_must_be_1_to_5(self):
        self.client.force_login(self.customer)
        response = self.client.post(self.url, {"rating": "9", "comment": "x"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("rating", response.context["review_form"].errors)
        self.assertFalse(Review.objects.exists())

    def test_owner_cannot_review_own_shop(self):
        self.client.force_login(self.owner)
        self.client.post(self.url, {"rating": "5", "comment": "أحسن محل"})
        self.assertFalse(Review.objects.exists())

    def test_anonymous_redirected_to_login(self):
        response = self.client.post(self.url, {"rating": "5"})
        self.assertIn(reverse("login"), response["Location"])
        self.assertFalse(Review.objects.exists())

    def test_hidden_review_not_shown_or_counted(self):
        Review.objects.create(shop=self.shop, author=self.customer, rating=1, comment="شتيمة")
        review = Review.objects.get()
        review.is_hidden = True
        review.save()
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rating_count, 0)
        html = self.client.get(reverse("shop_detail", args=[self.shop.pk])).content.decode()
        self.assertNotIn("شتيمة", html)

    def test_delete_own_review(self):
        Review.objects.create(shop=self.shop, author=self.customer, rating=3)
        self.client.force_login(self.customer)
        self.client.post(reverse("review_delete", args=[self.shop.pk]))
        self.assertFalse(Review.objects.exists())
        self.shop.refresh_from_db()
        self.assertEqual(self.shop.rating_count, 0)

    def test_reviewer_phone_never_public(self):
        anonymous = User.objects.create_user(phone="01044444444", password="x")
        Review.objects.create(shop=self.shop, author=anonymous, rating=4, comment="كويس")
        html = self.client.get(reverse("shop_detail", args=[self.shop.pk])).content.decode()
        self.assertIn("مستخدم دلّني", html)
        self.assertNotIn("01044444444", html)

    def test_product_rating(self):
        product = Product.objects.create(shop=self.shop, name="عيش", price=5)
        self.client.force_login(self.customer)
        url = reverse("product_rate", args=[product.pk])
        self.client.post(url, {"rating": "3"})
        self.client.post(url, {"rating": "5"})  # تعديل مش تقييم جديد
        product.refresh_from_db()
        self.assertEqual((product.rating_count, float(product.rating_avg)), (1, 5.0))
        self.client.force_login(self.owner)
        self.client.post(url, {"rating": "1"})
        self.assertEqual(ProductRating.objects.count(), 1)

    def test_rating_does_not_touch_updated_at(self):
        before = Shop.objects.get(pk=self.shop.pk).updated_at
        Review.objects.create(shop=self.shop, author=self.customer, rating=5)
        self.assertEqual(Shop.objects.get(pk=self.shop.pk).updated_at, before)

    def test_page_renders_summary_and_cards_show_rating(self):
        Review.objects.create(shop=self.shop, author=self.customer, rating=4, comment="حلو")
        html = self.client.get(reverse("shop_detail", args=[self.shop.pk])).content.decode()
        self.assertIn('id="reviews"', html)
        self.assertIn('data-v="40"', html)
        home = self.client.get(reverse("home")).content.decode()
        self.assertIn("card-rating", home)

    def test_rating_format(self):
        self.assertEqual(fmt_rating(Decimal("4.60")), "4.6")
        self.assertEqual(fmt_rating(Decimal("5.00")), "5")
        self.assertEqual(stars_step(Decimal("4.3")), 45)
        self.assertEqual(stars_step(Decimal("4.2")), 40)
        self.assertEqual(stars_step(0), 0)


@override_settings(MEDIA_ROOT=_MEDIA)
class CraftsmanTests(TestCase):
    """الصنايعي: الاسم، الصورة، التليفون، الحرفة. من غير منتجات ولا مواعيد."""

    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def _post(self, **extra):
        data = {
            "category": "craftsman", "trade": "plumber", "name": "سعيد فتحي",
            "phone": "01211223344", "whatsapp": "", "address": "", "description": "",
            # الفورمسيت بيتبعت فاضي/غلط، ومفروض يتجاهل للصنايعي
            "form-TOTAL_FORMS": "7", "form-INITIAL_FORMS": "0",
        }
        for i, day in enumerate([5, 6, 0, 1, 2, 3, 4]):
            data[f"form-{i}-weekday"] = str(day)
        data.update(extra)
        return self.client.post(reverse("shop_create"), data)

    def test_craftsman_signup_without_hours_or_address(self):
        response = self._post(photo=make_image())
        self.assertRedirects(response, reverse("my_shop"))
        shop = Shop.objects.get(owner=self.user)
        self.assertEqual(shop.trade, "plumber")
        self.assertEqual(shop.kind_label, "سبّاك")
        self.assertFalse(shop.hours.exists())
        self.assertTrue(shop.photo.name.endswith(".webp"))
        self.assertIn("سباك", shop.search_text)

    def test_trade_required_for_craftsman(self):
        response = self._post(trade="")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Shop.objects.filter(owner=self.user).exists())

    def test_shop_still_needs_address(self):
        response = self._post(category="pharmacy", trade="plumber")
        self.assertEqual(response.status_code, 200)
        self.assertIn("address", response.context["form"].errors)

    def test_no_products_for_craftsman(self):
        self._post()
        response = self.client.get(reverse("product_create"))
        self.assertRedirects(response, reverse("my_shop"))

    def test_public_page_and_trade_filter(self):
        self._post()
        shop = Shop.objects.get(owner=self.user)
        make_shop(name="كهربائي تاني", category="craftsman", trade="electrician", hours={})
        page = self.client.get(reverse("shop_detail", args=[shop.pk]))
        self.assertNotContains(page, "المنتجات والأسعار")
        self.assertNotContains(page, "مواعيد العمل")
        self.assertContains(page, "سبّاك")
        listing = self.client.get(reverse("home"), {"category": "craftsman", "trade": "plumber"})
        self.assertContains(listing, "سعيد فتحي")
        self.assertNotContains(listing, "كهربائي تاني")
        self.assertNotContains(listing, "chip--open")


class ProductOfferTests(TestCase):
    """العرض: سعر بعد الخصم أقل من الأصلي، والنسبة بتتحسب لوحدها."""

    def test_discount_math(self):
        product = Product(name="زيت", price=Decimal("78"), sale_price=Decimal("68"))
        self.assertTrue(product.on_sale)
        self.assertEqual(product.discount_percent, 13)
        self.assertEqual(product.saving, Decimal("10"))
        self.assertEqual(product.current_price, Decimal("68"))
        self.assertFalse(Product(name="x", price=Decimal("10")).on_sale)

    def test_sale_must_be_lower_than_price(self):
        form = ProductForm(data={"name": "x", "price": "50", "sale_price": "50"})
        self.assertFalse(form.is_valid())
        self.assertIn("sale_price", form.errors)
        self.assertTrue(ProductForm(data={"name": "x", "price": "50", "sale_price": "40"}).is_valid())

    def test_offer_shows_on_shop_page_first(self):
        shop = make_shop()
        Product.objects.create(shop=shop, name="أ منتج عادي", price=20)
        Product.objects.create(shop=shop, name="ي منتج عليه عرض", price=100, sale_price=75)
        page = self.client.get(reverse("shop_detail", args=[shop.pk]))
        html = page.content.decode()
        self.assertIn('خصم <bdi dir="ltr">25%</bdi>', html)
        self.assertIn("وفّر 25 ج.م", html)
        self.assertLess(html.index("ي منتج عليه عرض"), html.index("أ منتج عادي"))



class NoticeSocialTests(TestCase):
    """الإعلانات كبوستات: إعجاب واحد لكل حساب، والتعليقات للمسجلين بس."""

    def setUp(self):
        cache.clear()
        self.author = make_user()
        self.other = User.objects.create_user(phone="01299998888", password="x-Pass-1234", name="منى")
        self.notice = Notice.objects.create(
            author=self.author, title="درس عربي", body="تفاصيل", is_approved=True, approved_at=timezone.now()
        )

    def like(self):
        return self.client.post(reverse("notice_like", args=[self.notice.pk]))

    def test_feed_is_view_only_with_add_link(self):
        html = self.client.get(reverse("notices")).content.decode()
        self.assertNotIn("<textarea", html)
        self.assertIn(reverse("notice_create"), html)
        self.assertIn("درس عربي", html)

    def test_add_page_requires_login(self):
        response = self.client.get(reverse("notice_create"))
        self.assertIn(reverse("login"), response["Location"])

    def test_like_toggles_and_counts_once(self):
        self.assertIn(reverse("login"), self.like()["Location"])
        self.client.force_login(self.other)
        self.like()
        self.like()
        self.like()
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.like_count, 1)
        html = self.client.get(reverse("notices")).content.decode()
        self.assertIn('aria-pressed="true"', html)

    def test_cannot_like_pending_notice(self):
        pending = Notice.objects.create(author=self.author, title="x", body="y")
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse("notice_like", args=[pending.pk])).status_code, 404)

    def test_comment_only_for_signed_in(self):
        url = reverse("notice_comment", args=[self.notice.pk])
        self.assertIn(reverse("login"), self.client.post(url, {"body": "تمام"})["Location"])
        self.assertEqual(self.notice.comments.count(), 0)
        self.client.force_login(self.other)
        self.client.post(url, {"body": "   "})
        self.assertEqual(self.notice.comments.count(), 0)
        self.client.post(url, {"body": "أنا مهتمة"})
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.comment_count, 1)
        detail = self.client.get(reverse("notice_detail", args=[self.notice.pk])).content.decode()
        self.assertIn("أنا مهتمة", detail)
        self.assertNotIn("01299998888", detail)  # رقم التليفون ما يظهرش

    def test_logged_out_sees_comments_but_no_form(self):
        self.notice.comments.create(author=self.other, body="سؤال")
        html = self.client.get(reverse("notice_detail", args=[self.notice.pk])).content.decode()
        self.assertIn("سؤال", html)
        self.assertNotIn('class="comment-form"', html)
        self.assertIn("التعليقات للحسابات المسجلة بس", html)

    def test_delete_own_comment_only(self):
        comment = self.notice.comments.create(author=self.other, body="سؤال")
        self.client.force_login(self.author)
        self.client.post(reverse("notice_comment_delete", args=[comment.pk]))
        self.assertTrue(NoticeComment.objects.filter(pk=comment.pk).exists())
        self.client.force_login(self.other)
        self.client.post(reverse("notice_comment_delete", args=[comment.pk]))
        self.assertFalse(NoticeComment.objects.filter(pk=comment.pk).exists())
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.comment_count, 0)

    def test_admin_hides_comment(self):
        comment = self.notice.comments.create(author=self.other, body="كلام وحش")
        staff = User.objects.create_user(phone="01277776666", password="x-Pass-1234", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(reverse("panel:comments")).status_code, 200)
        self.client.post(reverse("panel:comment_hide", args=[comment.pk]), {"hide": "1"})
        self.notice.refresh_from_db()
        self.assertEqual(self.notice.comment_count, 0)
        html = self.client.get(reverse("notice_detail", args=[self.notice.pk])).content.decode()
        self.assertNotIn("كلام وحش", html)

    def test_detail_404_for_pending(self):
        pending = Notice.objects.create(author=self.author, title="x", body="y")
        self.assertEqual(self.client.get(reverse("notice_detail", args=[pending.pk])).status_code, 404)


class NotificationTests(TestCase):
    """الإشعارات: صاحب الإعلان بيعرف مين اتفاعل، وصاحب التعليق بيعرف مين رد."""

    def setUp(self):
        cache.clear()
        self.author = make_user()
        self.fan = User.objects.create_user(phone="01299998888", password="x-Pass-1234", name="منى")
        self.third = User.objects.create_user(phone="01266665555", password="x-Pass-1234", name="علي")
        self.notice = Notice.objects.create(
            author=self.author, title="درس عربي", body="x", is_approved=True, approved_at=timezone.now()
        )

    def comment(self, user, body, parent=None):
        self.client.force_login(user)
        data = {"body": body}
        if parent:
            data["parent"] = parent.pk
        self.client.post(reverse("notice_comment", args=[self.notice.pk]), data)
        return NoticeComment.objects.latest("pk")

    def inbox(self, user):
        return list(Notification.objects.filter(recipient=user).values_list("kind", flat=True))

    def test_like_notifies_author_and_unlike_removes_it(self):
        self.client.force_login(self.fan)
        url = reverse("notice_like", args=[self.notice.pk])
        self.client.post(url)
        self.assertEqual(self.inbox(self.author), ["like"])
        self.client.post(url)
        self.assertEqual(self.inbox(self.author), [])

    def test_own_actions_do_not_notify(self):
        self.client.force_login(self.author)
        self.client.post(reverse("notice_like", args=[self.notice.pk]))
        self.comment(self.author, "تعليقي")
        self.assertEqual(self.inbox(self.author), [])

    def test_comment_and_reply_thread(self):
        top = self.comment(self.fan, "لأي سن؟")
        self.assertEqual(self.inbox(self.author), ["comment"])
        reply = self.comment(self.author, "من 10 سنين", parent=top)
        self.assertEqual(reply.parent, top)
        self.assertEqual(self.inbox(self.fan), ["reply"])
        # رد على رد بيتحط تحت التعليق الأساسي، واللي في الخيط كلهم يعرفوا
        nested = self.comment(self.third, "وأنا كمان مهتم", parent=reply)
        self.assertEqual(nested.parent, top)
        self.assertEqual(sorted(self.inbox(self.fan)), ["reply", "reply"])
        self.assertEqual(self.inbox(self.author)[0], "reply")

    def test_reply_shows_under_comment(self):
        top = self.comment(self.fan, "سؤال")
        self.comment(self.author, "إجابة", parent=top)
        html = self.client.get(reverse("notice_detail", args=[self.notice.pk])).content.decode()
        self.assertIn("comment--reply", html)
        self.assertIn("صاحب الإعلان", html)
        feed = self.client.get(reverse("notices")).content.decode()
        self.assertNotIn("إجابة", feed)  # الردود في صفحة الإعلان بس

    def test_reply_to_other_notice_comment_rejected(self):
        other = Notice.objects.create(author=self.author, title="y", body="y", is_approved=True)
        foreign = other.comments.create(author=self.fan, body="x")
        self.client.force_login(self.third)
        self.client.post(reverse("notice_comment", args=[self.notice.pk]), {"body": "رد", "parent": foreign.pk})
        self.assertEqual(self.notice.comments.count(), 0)

    def test_page_marks_read_and_bell_count(self):
        self.comment(self.fan, "سؤال")
        self.client.force_login(self.author)
        home = self.client.get(reverse("home"))
        self.assertEqual(home.context["unread_notifications"], 1)
        self.assertIn('class="bell-count"', home.content.decode())
        page = self.client.get(reverse("notifications")).content.decode()
        self.assertIn("علّق على إعلانك", page)
        self.assertIn("inbox__item--new", page)
        self.assertFalse(Notification.objects.filter(recipient=self.author, is_read=False).exists())
        self.assertNotIn('class="bell-count"', self.client.get(reverse("home")).content.decode())

    def test_notifications_require_login(self):
        self.assertIn(reverse("login"), self.client.get(reverse("notifications"))["Location"])

    def test_admin_decision_notifies_author(self):
        pending = Notice.objects.create(author=self.author, title="جديد", body="x")
        staff = User.objects.create_user(phone="01277776666", password="x-Pass-1234", is_staff=True)
        self.client.force_login(staff)
        self.client.post(reverse("panel:notice_approve", args=[pending.pk]))
        self.client.post(reverse("panel:notice_approve", args=[pending.pk]))  # مرتين: إشعار واحد
        self.assertEqual(self.inbox(self.author), ["approved"])


@override_settings(MEDIA_ROOT=_MEDIA)
class AccountAdminTests(TestCase):
    """البروفايل، وتعطيل/تفعيل/حذف الحسابات من لوحة الإدارة."""

    def setUp(self):
        cache.clear()
        self.staff = User.objects.create_user(phone="01277776666", password="x-Pass-1234", is_staff=True)
        self.owner = User.objects.create_user(phone="01255554444", password="Strong-pass-123", name="حسن")
        self.owner.make_owner()
        self.shop = make_shop(owner=self.owner, name="محل حسن")
        self.fan = User.objects.create_user(phone="01244443333", password="Strong-pass-123", name="منى")
        self.other_shop = make_shop(name="محل تاني")
        Review.objects.create(shop=self.other_shop, author=self.fan, rating=1, comment="وحش")
        self.notice = Notice.objects.create(author=self.fan, title="إعلان منى", body="x", is_approved=True)
        self.post = Notice.objects.create(author=self.owner, title="إعلان حسن", body="x", is_approved=True)
        NoticeLike.objects.create(notice=self.post, user=self.fan)
        self.post.comments.create(author=self.fan, body="تعليق منى")

    def toggle(self, user, active):
        self.client.force_login(self.staff)
        return self.client.post(reverse("panel:user_toggle", args=[user.pk]), {"active": "1" if active else "0"})

    def test_profile_name_avatar_and_password(self):
        self.client.force_login(self.fan)
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)
        self.client.post(reverse("profile"), {"action": "profile", "name": "منى علي", "avatar": make_image()})
        self.fan.refresh_from_db()
        self.assertEqual(self.fan.name, "منى علي")
        self.assertTrue(self.fan.avatar.name.endswith(".webp"))
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn(self.fan.avatar.url, html)  # في قايمة الحساب
        response = self.client.post(reverse("profile"), {
            "action": "password", "old_password": "Strong-pass-123",
            "new_password1": "Another-pass-456", "new_password2": "Another-pass-456",
        })
        self.assertEqual(response.status_code, 302)
        self.fan.refresh_from_db()
        self.assertTrue(self.fan.check_password("Another-pass-456"))
        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)  # لسه داخل

    def test_wrong_old_password_rejected(self):
        self.client.force_login(self.fan)
        response = self.client.post(reverse("profile"), {
            "action": "password", "old_password": "nope",
            "new_password1": "Another-pass-456", "new_password2": "Another-pass-456",
        })
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["password_form"].errors)

    def test_disable_owner_hides_shop_and_notices(self):
        self.toggle(self.owner, False)
        self.client.logout()
        home = self.client.get(reverse("home")).content.decode()
        self.assertNotIn("محل حسن", home)
        self.assertEqual(self.client.get(reverse("shop_detail", args=[self.shop.pk])).status_code, 404)
        self.assertNotIn("إعلان حسن", self.client.get(reverse("notices")).content.decode())
        self.assertEqual(self.client.get(reverse("notice_detail", args=[self.post.pk])).status_code, 404)
        # بعد التفعيل كل حاجة ترجع
        self.toggle(self.owner, True)
        self.client.logout()
        self.assertIn("محل حسن", self.client.get(reverse("home")).content.decode())
        self.assertIn("إعلان حسن", self.client.get(reverse("notices")).content.decode())

    def test_disable_customer_hides_reviews_comments_likes(self):
        self.other_shop.refresh_from_db()
        self.assertEqual(self.other_shop.rating_count, 1)
        self.toggle(self.fan, False)
        self.other_shop.refresh_from_db()
        self.post.refresh_from_db()
        self.assertEqual(self.other_shop.rating_count, 0)
        self.assertEqual((self.post.like_count, self.post.comment_count), (0, 0))
        self.client.logout()
        detail = self.client.get(reverse("notice_detail", args=[self.post.pk])).content.decode()
        self.assertNotIn("تعليق منى", detail)
        self.assertNotIn("وحش", self.client.get(reverse("shop_detail", args=[self.other_shop.pk])).content.decode())
        self.toggle(self.fan, True)
        self.other_shop.refresh_from_db()
        self.post.refresh_from_db()
        self.assertEqual(self.other_shop.rating_count, 1)
        self.assertEqual((self.post.like_count, self.post.comment_count), (1, 1))

    def test_disabled_account_cannot_log_in(self):
        self.toggle(self.fan, False)
        self.client.logout()
        response = self.client.post(reverse("login"), {"username": "01244443333", "password": "Strong-pass-123"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("متعطّل", response.content.decode())

    def test_delete_requires_phone_and_removes_everything(self):
        self.client.force_login(self.staff)
        url = reverse("panel:user_delete", args=[self.owner.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {"confirm_phone": "0100"})
        self.assertTrue(User.objects.filter(pk=self.owner.pk).exists())
        self.client.post(url, {"confirm_phone": "01255554444"})
        self.assertFalse(User.objects.filter(pk=self.owner.pk).exists())
        self.assertFalse(Shop.objects.filter(pk=self.shop.pk).exists())
        self.assertFalse(Notice.objects.filter(pk=self.post.pk).exists())

    def test_staff_accounts_protected_and_page_staff_only(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("panel:users")).status_code, 200)
        self.assertEqual(
            self.client.post(reverse("panel:user_toggle", args=[self.staff.pk]), {"active": "0"}).status_code, 404
        )
        self.client.force_login(self.fan)
        self.assertEqual(self.client.get(reverse("panel:users")).status_code, 302)
