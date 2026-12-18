from django.contrib import admin
from django.utils import timezone

from .models import Notice, OpeningHours, Product, Shop


class OpeningHoursInline(admin.TabularInline):
    model = OpeningHours
    extra = 0


class ProductInline(admin.TabularInline):
    model = Product
    extra = 0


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
    list_display = ("title", "author", "is_approved")
    date_hierarchy = "created_at"
    list_filter = ("is_approved",)
    list_editable = ("is_approved",)
    search_fields = ("title", "body", "author__phone", "author__name")
    readonly_fields = ("created_at", "approved_at")
    actions = ["approve_notices", "unapprove_notices"]

    @admin.action(description="اعتماد الإعلانات المختارة ونشرها")
    def approve_notices(self, request, queryset):
        updated = queryset.update(is_approved=True, approved_at=timezone.now())
        self.message_user(request, f"تم اعتماد {updated} إعلان.")

    @admin.action(description="إلغاء اعتماد الإعلانات المختارة")
    def unapprove_notices(self, request, queryset):
        updated = queryset.update(is_approved=False, approved_at=None)
        self.message_user(request, f"تم إلغاء اعتماد {updated} إعلان.")

    def save_model(self, request, obj, form, change):
        if obj.is_approved and obj.approved_at is None:
            obj.approved_at = timezone.now()
        if not obj.is_approved:
            obj.approved_at = None
        super().save_model(request, obj, form, change)
