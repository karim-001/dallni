from django.urls import path

from . import views

urlpatterns = [
    path("signup/", views.SignUpView.as_view(), name="signup"),
    path("login/", views.PhoneLoginView.as_view(), name="login"),
    path("logout/", views.PhoneLogoutView.as_view(), name="logout"),
    path("profile/", views.profile, name="profile"),
]
