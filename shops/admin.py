from django.contrib import admin
from django.utils import timezone
from django.utils.html import format_html

from .models import Notice, NoticeComment, NoticeImage, OpeningHours, Product, ProductRating, Review, Shop


def _preview(image):
    if not image:
        return "—"
    return format_html(
        '<a href="{0}" target="_blank"><img src="{0}" style="height:64px;border-radius:8px"></a>',
        image.url,
    )


class OpeningHoursInline(admin.TabularInline):
    model = OpeningHours
    extra = 0


class ProductInline(admin.TabularInline):
    model = Product
    extra = 0
    fields = ("name", "price", "note", "image", "preview")
    readonly_fields = ("preview",)

    @admin.display(description="معاينة")
    def preview(self, obj):
        return _preview(obj.image)


class NoticeImageInline(admin.TabularInline):
    model = NoticeImage
    extra = 0
    fields = ("image", "preview")
    readonly_fields = ("preview",)

    @admin.display(description="معاينة")
    def preview(self, obj):
        return _preview(obj.image)


@admin.register(Shop)
class ShopAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "owner", "phone", "is_verified", "updated_at")
    list_filter = ("category", "is_verified")
    list_editable = ("is_verified",)
    search_fields = ("name", "phone", "address", "owner__phone", "owner__name")
    readonly_fields = ("created_at", "updated_at")
    inlines = [OpeningHoursInline, ProductInline]
    actions = ["mark_verified", "mark_unverified"]

    @admin.action(description="تعليم المحلات المختارة كموثّقة")
    def mark_verified(self, request, queryset):
        updated = queryset.update(is_verified=True)
        self.message_user(request, f"تم توثيق {updated} محل.")

    @admin.action(description="إلغاء توثيق المحلات المختارة")
    def mark_unverified(self, request, queryset):
        updated = queryset.update(is_verified=False)
        self.message_user(request, f"تم إلغاء توثيق {updated} محل.")


@admin.register(Notice)
class NoticeAdmin(admin.ModelAdmin):
    list_display = ("title", "author", "is_approved", "rejected_at")
    date_hierarchy = "created_at"
    list_filter = ("is_approved",)
    list_editable = ("is_approved",)
    search_fields = ("title", "body", "author__phone", "author__name")
    readonly_fields = ("created_at", "approved_at", "rejected_at")
    inlines = [NoticeImageInline]
    actions = ["approve_notices", "unapprove_notices"]

    @admin.action(description="اعتماد الإعلانات المختارة ونشرها")
    def approve_notices(self, request, queryset):
        updated = queryset.update(is_approved=True, approved_at=timezone.now(), rejected_at=None)
        self.message_user(request, f"تم اعتماد {updated} إعلان.")

    @admin.action(description="إلغاء اعتماد الإعلانات المختارة")
    def unapprove_notices(self, request, queryset):
        updated = queryset.update(is_approved=False, approved_at=None)
        self.message_user(request, f"تم إلغاء اعتماد {updated} إعلان.")

    def save_model(self, request, obj, form, change):
        if obj.is_approved and obj.approved_at is None:
            obj.approved_at = timezone.now()
            obj.rejected_at = None
        if not obj.is_approved:
            obj.approved_at = None
        super().save_model(request, obj, form, change)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("shop", "author", "rating", "is_hidden", "updated_at")
    list_filter = ("is_hidden", "rating")
    list_editable = ("is_hidden",)
    search_fields = ("shop__name", "author__phone", "author__name", "comment")
    raw_id_fields = ("shop", "author")


@admin.register(ProductRating)
class ProductRatingAdmin(admin.ModelAdmin):
    list_display = ("product", "author", "rating", "updated_at")
    list_filter = ("rating",)
    raw_id_fields = ("product", "author")


@admin.register(NoticeComment)
class NoticeCommentAdmin(admin.ModelAdmin):
    list_display = ("notice", "author", "is_hidden", "created_at")
    list_filter = ("is_hidden",)
    list_editable = ("is_hidden",)
    search_fields = ("body", "author__phone", "author__name", "notice__title")
    raw_id_fields = ("notice", "author")
