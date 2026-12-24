from datetime import datetime, time, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .formatting import fmt_count
from .forms import ProductForm
from .models import Notice, OpeningHours, Product, Shop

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
        response = self.client.get(reverse("notices"))
        self.assertEqual([n.title for n in response.context["mine"]], ["معلق"])

    def test_post_requires_login_and_stays_pending(self):
        response = self.client.post(reverse("notices"), {"title": "t", "body": "b"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Notice.objects.count(), 0)
        self.client.force_login(self.user)
        self.client.post(reverse("notices"), {"title": "t", "body": "b"})
        self.assertFalse(Notice.objects.get().is_approved)

    def test_notice_rate_limit(self):
        self.client.force_login(self.user)
        for i in range(7):
            self.client.post(reverse("notices"), {"title": f"t{i}", "body": "b"})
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
            reverse("notices"),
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
        response = self.client.post(reverse("notices"), {"title": "t", "body": "b", "images": images})
        self.assertEqual(response.status_code, 200)
        self.assertIn("images", response.context["form"].errors)
        self.assertEqual(Notice.objects.count(), 0)

    def test_fake_image_rejected(self):
        fake = SimpleUploadedFile("x.jpg", b"not an image", content_type="image/jpeg")
        response = self.client.post(reverse("notices"), {"title": "t", "body": "b", "images": [fake]})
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
