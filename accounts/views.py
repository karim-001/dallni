from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView

from core.ratelimit import client_ip, reset, too_many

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
        # 5 حسابات جديدة بالكتير من نفس الجهاز في الساعة
        if too_many(f"signup:{client_ip(self.request)}", limit=5, window=60 * 60):
            form.add_error(None, "اتعمل حسابات كتير من الجهاز ده. جرّب بعد ساعة.")
            return self.form_invalid(form)
        response = super().form_valid(form)
        login(self.request, self.object)
        messages.success(self.request, "أهلاً بيك! دلوقتي تقدر تعمل صفحة متجرك.")
        return response


class PhoneLoginView(LoginView):
    form_class = PhoneLoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        reset(f"login:phone:{form.cleaned_data['username']}")
        return super().form_valid(form)


class PhoneLogoutView(LogoutView):
    next_page = reverse_lazy("home")
