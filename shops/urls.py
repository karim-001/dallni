from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("notices/", views.notices, name="notices"),
    path("shop/<int:pk>/", views.shop_detail, name="shop_detail"),
    path("shop/<int:pk>/review/", views.review_submit, name="review_submit"),
    path("shop/<int:pk>/review/delete/", views.review_delete, name="review_delete"),
    path("product/<int:pk>/rate/", views.product_rate, name="product_rate"),
    path("my/shop/", views.my_shop, name="my_shop"),
    path("my/shop/create/", views.shop_create, name="shop_create"),
    path("my/shop/edit/", views.shop_edit, name="shop_edit"),
    path("my/shop/products/new/", views.product_create, name="product_create"),
    path("my/shop/products/<int:pk>/edit/", views.product_edit, name="product_edit"),
    path("my/shop/products/<int:pk>/delete/", views.product_delete, name="product_delete"),
]
