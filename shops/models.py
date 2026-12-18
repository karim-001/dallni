"""موديلات دلّني: المحل، مواعيد العمل، المنتجات، ولوحة الإعلانات."""
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Count, Exists, F, OuterRef, Q
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from accounts.models import normalize_phone
from core.images import delete_file
from core.text import normalize_arabic

from .formatting import WEEKDAY_NAMES, WEEKDAY_ORDER, fmt_time


@dataclass
class OpenState:
    is_open: bool
    closes_at: object = None      # datetime.time
    opens_at: object = None       # datetime.time
    opens_in_days: int = 0        # 0 = النهاردة، 1 = بكرة، 2+ = بعد كام يوم
    opens_weekday: str = ""       # اسم اليوم اللي المحل هيفتح فيه
    has_hours: bool = True

    @property
    def label(self):
        return "مفتوح دلوقتي" if self.is_open else "مقفول دلوقتي"

    @property
    def detail(self):
        if not self.has_hours:
            return "المواعيد مش متسجلة"
        if self.is_open and self.closes_at:
            return f"يقفل {fmt_time(self.closes_at)}"
        if not self.is_open and self.opens_at:
            if self.opens_in_days == 0:
                return f"يفتح {fmt_time(self.opens_at)}"
            if self.opens_in_days == 1:
                return f"يفتح بكرة {fmt_time(self.opens_at)}"
            if self.opens_weekday:
                return f"يفتح {self.opens_weekday} {fmt_time(self.opens_at)}"
        return "مقفول"


class ShopQuerySet(models.QuerySet):
    def with_open_now(self, now=None):
        """يضيف is_open_now من قاعدة البيانات، عشان الفلترة والترتيب والتقسيم لصفحات.

        لازم يفضل مطابق لـ Shop.open_state() (فيه اختبار بيتأكد من ده).
        """
        now = timezone.localtime(now) if now else timezone.localtime()
        today = now.weekday()
        yesterday = (today - 1) % 7
        current = now.time().replace(microsecond=0)
        has_times = Q(is_closed=False, open_time__isnull=False, close_time__isnull=False)
        daytime = Q(open_time__lt=F("close_time"), open_time__lte=current, close_time__gt=current)
        overnight_started_today = Q(close_time__lte=F("open_time"), open_time__lte=current)
        overnight_from_yesterday = Q(
            weekday=yesterday, close_time__lte=F("open_time"), close_time__gt=current
        )
        open_rows = OpeningHours.objects.filter(shop=OuterRef("pk")).filter(has_times).filter(
            (Q(weekday=today) & (daytime | overnight_started_today)) | overnight_from_yesterday
        )
        return self.annotate(is_open_now=Exists(open_rows))

    def search(self, query):
        """كل كلمة في البحث لازم تكون موجودة (بعد توحيد الحروف العربي)."""
        for word in normalize_arabic(query).split():
            self = self.filter(search_text__contains=word)
        return self


class Shop(models.Model):
    class Category(models.TextChoices):
        PHARMACY = "pharmacy", "صيدلية"
        RESTAURANT = "restaurant", "مطعم"
        SUPERMARKET = "supermarket", "سوبر ماركت"
        BAKERY = "bakery", "مخبز"
        CAFE = "cafe", "كافيه"
        CRAFTSMAN = "craftsman", "صنايعي"
        OTHER = "other", "أخرى"

    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="shop",
        verbose_name="صاحب المحل",
    )
    name = models.CharField("اسم المحل", max_length=120)
    category = models.CharField(
        "النوع", max_length=20, choices=Category.choices, default=Category.OTHER
    )
    phone = models.CharField("رقم التليفون", max_length=20)
    whatsapp = models.CharField("رقم الواتساب", max_length=20, blank=True)
    address = models.CharField("العنوان", max_length=200)
    description = models.TextField("نبذة قصيرة", blank=True, max_length=600)
    is_verified = models.BooleanField("موثّق", default=False)
    created_at = models.DateTimeField("تاريخ الإنشاء", auto_now_add=True)
    updated_at = models.DateTimeField("آخر تحديث", auto_now=True)
    # نص البحث المتوحّد (الاسم + النبذة + العنوان + أسماء المنتجات). بيتحدث لوحده.
    search_text = models.TextField("نص البحث", blank=True, default="", editable=False)
    # متوسط التقييم وعدده: محفوظين هنا عشان الكروت متحسبهمش كل مرة (بيتحدّثوا من الإشارات تحت)
    rating_avg = models.DecimalField("متوسط التقييم", max_digits=3, decimal_places=2, default=0, editable=False)
    rating_count = models.PositiveIntegerField("عدد التقييمات", default=0, editable=False)

    objects = ShopQuerySet.as_manager()

    class Meta:
        verbose_name = "محل"
        verbose_name_plural = "المحلات"
        ordering = ["name"]
        indexes = [
            models.Index(fields=["category"], name="shop_category_idx"),
            models.Index(fields=["is_verified"], name="shop_verified_idx"),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        self.whatsapp = normalize_phone(self.whatsapp)
        self.search_text = self.build_search_text()
        update_fields = kwargs.get("update_fields")
        if update_fields is not None:
            kwargs["update_fields"] = {*update_fields, "search_text"}
        super().save(*args, **kwargs)

    def build_search_text(self):
        parts = [self.name, self.description, self.address, self.get_category_display()]
        if self.pk:
            parts += list(self.products.values_list("name", flat=True))
        return normalize_arabic(" ".join(p for p in parts if p))

    def refresh_search_text(self):
        """بعد تغيير المنتجات. مبيغيرش updated_at."""
        Shop.objects.filter(pk=self.pk).update(search_text=self.build_search_text())

    @property
    def whatsapp_number(self):
        """رقم واتساب بصيغة دولية لرابط wa.me."""
        number = self.whatsapp or self.phone
        digits = "".join(ch for ch in number if ch.isdigit())
        if digits.startswith("00"):
            digits = digits[2:]
        elif digits.startswith("0"):
            digits = "20" + digits[1:]
        return digits

    @property
    def tel_link(self):
        return f"tel:{self.phone}"

    @property
    def whatsapp_link(self):
        return f"https://wa.me/{self.whatsapp_number}"

    def hours_map(self):
        return {row.weekday: row for row in self.hours.all()}

    def ordered_hours(self):
        rows = self.hours_map()
        return [(weekday, WEEKDAY_NAMES[weekday], rows.get(weekday)) for weekday in WEEKDAY_ORDER]

    def open_state(self, now=None):
        """يحسب إذا كان المحل فاتح دلوقتي، مع ميعاد القفل أو الفتح الجاي."""
        now = timezone.localtime(now) if now else timezone.localtime()
        rows = self.hours_map()
        if not rows:
            return OpenState(is_open=False, has_hours=False)

        today = now.weekday()
        current = now.time()
        today_row = rows.get(today)
        yesterday_row = rows.get((today - 1) % 7)

        # وردية بدأت إمبارح وخلصت النهاردة (مثلًا 6 م - 2 ص)
        if self._is_overnight(yesterday_row) and current < yesterday_row.close_time:
            return OpenState(is_open=True, closes_at=yesterday_row.close_time)

        if today_row and not today_row.is_closed and today_row.open_time and today_row.close_time:
            open_time = today_row.open_time
            close_time = today_row.close_time
            if open_time < close_time:
                if open_time <= current < close_time:
                    return OpenState(is_open=True, closes_at=close_time)
                if current < open_time:
                    return OpenState(is_open=False, opens_at=open_time, opens_in_days=0)
            else:
                # وردية بتعدي نص الليل
                if current >= open_time:
                    return OpenState(is_open=True, closes_at=close_time)
                if current >= close_time:
                    return OpenState(is_open=False, opens_at=open_time, opens_in_days=0)

        for days_ahead in range(1, 8):
            weekday = (today + days_ahead) % 7
            row = rows.get(weekday)
            if row and not row.is_closed and row.open_time:
                return OpenState(
                    is_open=False,
                    opens_at=row.open_time,
                    opens_in_days=days_ahead,
                    opens_weekday=WEEKDAY_NAMES[weekday],
                )
        return OpenState(is_open=False)

    @staticmethod
    def _is_overnight(row):
        return bool(
            row
            and not row.is_closed
            and row.open_time
            and row.close_time
            and row.close_time <= row.open_time
        )


class OpeningHours(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="hours")
    weekday = models.PositiveSmallIntegerField(
        "اليوم", choices=[(day, WEEKDAY_NAMES[day]) for day in range(7)]
    )
    is_closed = models.BooleanField("مقفول", default=False)
    open_time = models.TimeField("من", null=True, blank=True)
    close_time = models.TimeField("إلى", null=True, blank=True)

    class Meta:
        verbose_name = "مواعيد يوم"
        verbose_name_plural = "مواعيد العمل"
        ordering = ["weekday"]
        constraints = [
            models.UniqueConstraint(fields=["shop", "weekday"], name="unique_shop_weekday")
        ]

    def __str__(self):
        if self.is_closed or not self.open_time or not self.close_time:
            return f"{WEEKDAY_NAMES[self.weekday]}: مقفول"
        return (
            f"{WEEKDAY_NAMES[self.weekday]}: "
            f"{fmt_time(self.open_time)} - {fmt_time(self.close_time)}"
        )


class Product(models.Model):
    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="products")
    name = models.CharField("اسم المنتج", max_length=120)
    price = models.DecimalField(
        "السعر بالجنيه",
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0, "السعر مينفعش يكون بالسالب.")],
    )
    note = models.CharField("ملاحظة (اختياري)", max_length=120, blank=True)
    image = models.ImageField("صورة المنتج (اختياري)", upload_to="products/", blank=True)
    created_at = models.DateTimeField("تاريخ الإضافة", auto_now_add=True)
    rating_avg = models.DecimalField("متوسط التقييم", max_digits=3, decimal_places=2, default=0, editable=False)
    rating_count = models.PositiveIntegerField("عدد التقييمات", default=0, editable=False)

    class Meta:
        verbose_name = "منتج"
        verbose_name_plural = "المنتجات"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Notice(models.Model):
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notices",
        verbose_name="صاحب الإعلان",
    )
    title = models.CharField("العنوان", max_length=120)
    body = models.TextField("نص الإعلان", max_length=600)
    is_approved = models.BooleanField("معتمد", default=False)
    created_at = models.DateTimeField("تاريخ الإرسال", auto_now_add=True)
    approved_at = models.DateTimeField("تاريخ الاعتماد", null=True, blank=True)
    # الإعلان المرفوض بيفضل ظاهر لصاحبه بس، بعلامة "اترفض"
    rejected_at = models.DateTimeField("تاريخ الرفض", null=True, blank=True)

    class Meta:
        verbose_name = "إعلان"
        verbose_name_plural = "لوحة الإعلانات"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["is_approved", "-created_at"], name="notice_public_idx"),
        ]

    def __str__(self):
        return self.title

    @property
    def is_pending(self):
        return not self.is_approved and self.rejected_at is None


class NoticeImage(models.Model):
    notice = models.ForeignKey(Notice, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField("الصورة", upload_to="notices/")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "صورة إعلان"
        verbose_name_plural = "صور الإعلان"
        ordering = ["id"]

    def __str__(self):
        return self.image.name


@receiver([post_save, post_delete], sender=Product)
def _product_changed(sender, instance, **kwargs):
    """أي تغيير في المنتجات بيحدّث نص البحث بتاع المحل."""
    shop = Shop.objects.filter(pk=instance.shop_id).first()
    if shop:
        shop.refresh_search_text()


# ---- مسح ملفات الصور القديمة من التخزين ----
@receiver(post_delete, sender=Product)
@receiver(post_delete, sender=NoticeImage)
def _delete_image_file(sender, instance, **kwargs):
    delete_file(instance.image)


@receiver(pre_save, sender=Product)
def _delete_replaced_product_image(sender, instance, **kwargs):
    """لو صورة المنتج اتغيرت أو اتشالت، نمسح القديمة."""
    if not instance.pk:
        return
    old = Product.objects.filter(pk=instance.pk).values_list("image", flat=True).first()
    if old and old != instance.image.name:
        delete_file(Product(image=old).image)


# ---------------------------------------------------------------------------
# التقييمات
# ---------------------------------------------------------------------------
RATING_VALIDATORS = [
    MinValueValidator(1, "التقييم من 1 لـ 5."),
    MaxValueValidator(5, "التقييم من 1 لـ 5."),
]
RATING_CHOICES = [(i, str(i)) for i in range(5, 0, -1)]


class Review(models.Model):
    """تقييم المحل + تعليق. تقييم واحد لكل حساب على كل محل (لو قيّم تاني بيتعدّل)."""

    shop = models.ForeignKey(Shop, on_delete=models.CASCADE, related_name="reviews", verbose_name="المحل")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews", verbose_name="صاحب التقييم"
    )
    rating = models.PositiveSmallIntegerField("التقييم", choices=RATING_CHOICES, validators=RATING_VALIDATORS)
    comment = models.TextField("التعليق", max_length=500, blank=True)
    # بينشر على طول، والإدارة تقدر تخفيه لو مسيء
    is_hidden = models.BooleanField("مخفي", default=False)
    created_at = models.DateTimeField("التاريخ", auto_now_add=True)
    updated_at = models.DateTimeField("آخر تعديل", auto_now=True)

    class Meta:
        verbose_name = "تقييم محل"
        verbose_name_plural = "تقييمات المحلات"
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=["shop", "author"], name="one_review_per_user")]
        indexes = [models.Index(fields=["shop", "is_hidden", "-updated_at"], name="review_shop_idx")]

    def __str__(self):
        return f"{self.shop} — {self.rating}"


class ProductRating(models.Model):
    """تقييم منتج بالنجوم بس. واحد لكل حساب على كل منتج."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="ratings", verbose_name="المنتج")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="product_ratings", verbose_name="صاحب التقييم"
    )
    rating = models.PositiveSmallIntegerField("التقييم", choices=RATING_CHOICES, validators=RATING_VALIDATORS)
    created_at = models.DateTimeField("التاريخ", auto_now_add=True)
    updated_at = models.DateTimeField("آخر تعديل", auto_now=True)

    class Meta:
        verbose_name = "تقييم منتج"
        verbose_name_plural = "تقييمات المنتجات"
        constraints = [models.UniqueConstraint(fields=["product", "author"], name="one_product_rating_per_user")]

    def __str__(self):
        return f"{self.product} — {self.rating}"


def refresh_rating(model, pk, ratings):
    """يحسب المتوسط والعدد من جديد ويحفظهم من غير ما يلمس updated_at."""
    agg = ratings.aggregate(avg=Avg("rating"), count=Count("pk"))
    model.objects.filter(pk=pk).update(rating_avg=round(agg["avg"] or 0, 2), rating_count=agg["count"])


@receiver([post_save, post_delete], sender=Review)
def _review_changed(sender, instance, **kwargs):
    refresh_rating(Shop, instance.shop_id, Review.objects.filter(shop_id=instance.shop_id, is_hidden=False))


@receiver([post_save, post_delete], sender=ProductRating)
def _product_rating_changed(sender, instance, **kwargs):
    refresh_rating(Product, instance.product_id, ProductRating.objects.filter(product_id=instance.product_id))
