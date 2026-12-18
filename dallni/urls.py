from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

admin.site.site_header = "دلّني - الإدارة"
admin.site.site_title = "دلّني"
admin.site.index_title = "إدارة الموقع"

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "favicon.ico",
        RedirectView.as_view(url=settings.STATIC_URL + "img/favicon.svg", permanent=True),
    ),
    path("accounts/", include("accounts.urls")),
    path("manage/", include("panel.urls")),
    path("", include("shops.urls")),
]

# الصور المرفوعة في التطوير (في الإنتاج بتتقدّم من Supabase Storage)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
