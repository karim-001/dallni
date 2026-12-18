from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView

from .forms import PhoneLoginForm, SignUpForm


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("my_shop")

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("my_shop")
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "أهلاً بيك! دلوقتي تقدر تعمل صفحة متجرك.")
        return response


class PhoneLoginView(LoginView):
    form_class = PhoneLoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True


class PhoneLogoutView(LogoutView):
    next_page = reverse_lazy("home")
