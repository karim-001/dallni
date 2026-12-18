from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import User, is_valid_egypt_phone, normalize_phone


class SignUpForm(forms.ModelForm):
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
        fields = ["name", "phone"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "اسمك (اختياري)", "autocomplete": "name"}),
            "phone": forms.TextInput(
                attrs={"placeholder": "01xxxxxxxxx", "inputmode": "tel", "autocomplete": "tel"}
            ),
        }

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

    def clean_username(self):
        return normalize_phone(self.cleaned_data.get("username"))
