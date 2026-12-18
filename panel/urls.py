from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.index, name="index"),
    path("shops/", views.shops, name="shops"),
    path("shops/<int:pk>/verify/", views.shop_verify, name="shop_verify"),
    path("notices/", views.notices, name="notices"),
    path("notices/<int:pk>/approve/", views.notice_approve, name="notice_approve"),
    path("notices/<int:pk>/reject/", views.notice_reject, name="notice_reject"),
    path("reviews/", views.reviews, name="reviews"),
    path("reviews/<int:pk>/hide/", views.review_hide, name="review_hide"),
]
