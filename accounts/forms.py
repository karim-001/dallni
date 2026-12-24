from django import forms
from django.contrib.auth.forms import PasswordChangeForm
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.contrib.auth.forms import AuthenticationForm

from core.images import process_image
from core.ratelimit import client_ip, too_many

from .models import User, is_valid_egypt_phone, normalize_phone


class SignUpForm(forms.ModelForm):
    account_type = forms.ChoiceField(
        label="الحساب ده عشان",
        choices=[
            (User.AccountType.CUSTOMER, "أدوّر على محلات وخدمات"),
            (User.AccountType.OWNER, "عندي محل أو ورشة وعايز أسجّلها"),
        ],
        initial=User.AccountType.CUSTOMER,
        required=False,
        widget=forms.RadioSelect,
    )
    password1 = forms.CharField(
        label="كلمة السر",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        help_text="8 حروف أو أرقام على الأقل.",
    )
    password2 = forms.CharField(
        label="تأكيد كلمة السر",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
    )

    class Meta:
        model = User
        fields = ["account_type", "name", "phone"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "اسمك (اختياري)", "autocomplete": "name"}),
            "phone": forms.TextInput(
                attrs={"placeholder": "01xxxxxxxxx", "inputmode": "tel", "autocomplete": "tel"}
            ),
        }

    def clean_account_type(self):
        # لو مش متحدد: مستخدم عادي
        return self.cleaned_data.get("account_type") or User.AccountType.CUSTOMER

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not is_valid_egypt_phone(phone):
            raise forms.ValidationError("اكتب رقم موبايل مصري صح، مثال: 01012345678")
        if User.objects.filter(phone=phone).exists():
            raise forms.ValidationError("الرقم ده متسجل قبل كده. جرّب تسجل دخول.")
        return phone

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 and password2 and password1 != password2:
            self.add_error("password2", "كلمتين السر مش زي بعض.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.phone = self.cleaned_data["phone"]
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class PhoneLoginForm(AuthenticationForm):
    username = forms.CharField(
        label="رقم الموبايل",
        widget=forms.TextInput(
            attrs={"placeholder": "01xxxxxxxxx", "inputmode": "tel", "autocomplete": "tel"}
        ),
    )
    password = forms.CharField(
        label="كلمة السر",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )

    # محاولات الدخول الغلط: 10 لكل رقم و30 لكل جهاز كل ربع ساعة
    PHONE_LIMIT, IP_LIMIT, WINDOW = 10, 30, 15 * 60

    def clean_username(self):
        return normalize_phone(self.cleaned_data.get("username"))

    def clean(self):
        phone = self.cleaned_data.get("username") or ""
        ip = client_ip(self.request) if self.request else ""
        blocked_phone = phone and too_many(f"login:phone:{phone}", self.PHONE_LIMIT, self.WINDOW)
        blocked_ip = ip and too_many(f"login:ip:{ip}", self.IP_LIMIT, self.WINDOW)
        if blocked_phone or blocked_ip:
            raise forms.ValidationError(
                "محاولات دخول كتير. استنى ربع ساعة وجرّب تاني.", code="rate_limited"
            )
        # الحساب المتعطّل: نقول السبب بس لو كلمة السر صح (عشان محدش يعرف مين متعطّل)
        user = User.objects.filter(phone=phone).first()
        if user and not user.is_active and user.check_password(self.cleaned_data.get("password") or ""):
            raise forms.ValidationError("الحساب ده متعطّل من الإدارة. لو شايف إن ده غلط كلّمنا.", code="inactive")
        return super().clean()


class ProfileForm(forms.ModelForm):
    remove_avatar = forms.BooleanField(label="شيل الصورة", required=False)

    class Meta:
        model = User
        fields = ["name", "avatar"]
        labels = {"name": "الاسم اللي بيظهر للناس"}
        help_texts = {"avatar": "صورة واضحة لوشّك. بنصغّرها تلقائيًا."}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "مثال: أحمد محمود", "autocomplete": "name"}),
            "avatar": forms.ClearableFileInput(attrs={"accept": "image/*"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["avatar"].widget = forms.FileInput(attrs={"accept": "image/*"})
        if not self.instance.avatar:
            del self.fields["remove_avatar"]

    def clean_name(self):
        return (self.cleaned_data.get("name") or "").strip()

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if isinstance(avatar, UploadedFile):
            return process_image(avatar)
        return avatar

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("remove_avatar") and not isinstance(cleaned.get("avatar"), ContentFile):
            cleaned["avatar"] = False
        return cleaned


class ArabicPasswordChangeForm(PasswordChangeForm):
    """تغيير كلمة السر بنفس قواعد التسجيل."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "كلمة السر الحالية"
        self.fields["new_password1"].label = "كلمة السر الجديدة"
        self.fields["new_password2"].label = "اكتب كلمة السر الجديدة تاني"
        self.fields["new_password1"].help_text = "8 حروف أو أرقام على الأقل، ومتكونش سهلة."
        for name in ("old_password", "new_password1", "new_password2"):
            self.fields[name].widget.attrs.pop("autofocus", None)
