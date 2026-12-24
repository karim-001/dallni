from django.contrib import messages
from django.contrib.auth import login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView

from core.ratelimit import client_ip, reset, too_many

from .forms import ArabicPasswordChangeForm, PhoneLoginForm, ProfileForm, SignUpForm
from .models import User, home_url_for


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "accounts/signup.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect(home_url_for(request.user))
        return super().dispatch(request, *args, **kwargs)

    def get_initial(self):
        # ?type=owner من زراير "سجّل متجرك"
        if self.request.GET.get("type") == User.AccountType.OWNER:
            return {"account_type": User.AccountType.OWNER}
        return {"account_type": User.AccountType.CUSTOMER}

    def get_success_url(self):
        # صاحب المحل يكمّل على طول لصفحة إنشاء المحل
        if self.object.is_owner:
            return reverse("shop_create")
        return reverse("home")

    def form_valid(self, form):
        # 5 حسابات جديدة بالكتير من نفس الجهاز في الساعة
        if too_many(f"signup:{client_ip(self.request)}", limit=5, window=60 * 60):
            form.add_error(None, "اتعمل حسابات كتير من الجهاز ده. جرّب بعد ساعة.")
            return self.form_invalid(form)
        response = super().form_valid(form)
        login(self.request, self.object)
        if self.object.is_owner:
            messages.success(self.request, "اتعمل حسابك. املا بيانات محلك عشان الناس تلاقيه.")
        else:
            messages.success(self.request, "اتعمل حسابك. تقدر تدوّر على المحلات وتنشر إعلانات.")
        return response


class PhoneLoginView(LoginView):
    form_class = PhoneLoginForm
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def form_valid(self, form):
        reset(f"login:phone:{form.cleaned_data['username']}")
        return super().form_valid(form)

    def get_default_redirect_url(self):
        # من غير ?next: الإدارة → لوحة الإدارة، صاحب المحل → متجري، المستخدم → الرئيسية
        return home_url_for(self.request.user)


class PhoneLogoutView(LogoutView):
    next_page = reverse_lazy("home")


@login_required
def profile(request):
    """البروفايل: الاسم والصورة الشخصية، وتغيير كلمة السر. فورمتين في صفحة واحدة."""
    user = request.user
    profile_form = ProfileForm(instance=user)
    password_form = ArabicPasswordChangeForm(user)
    if request.method == "POST":
        if request.POST.get("action") == "password":
            password_form = ArabicPasswordChangeForm(user, request.POST)
            if too_many(f"password-change:{user.pk}", limit=10, window=15 * 60):
                messages.error(request, "محاولات كتير. استنى ربع ساعة وجرّب تاني.")
                return redirect("profile")
            if password_form.is_valid():
                password_form.save()
                update_session_auth_hash(request, password_form.user)  # يفضل داخل بعد التغيير
                messages.success(request, "اتغيرت كلمة السر.")
                return redirect("profile")
        else:
            profile_form = ProfileForm(request.POST, request.FILES, instance=user)
            if profile_form.is_valid():
                profile_form.save()
                messages.success(request, "اتحفظت بياناتك.")
                return redirect("profile")
    context = {"profile_form": profile_form, "password_form": password_form}
    return render(request, "accounts/profile.html", context)
