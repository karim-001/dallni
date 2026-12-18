from django import forms
from django.forms import formset_factory

from accounts.models import is_valid_egypt_phone, normalize_phone

from .models import Notice, Product, Shop


class ShopForm(forms.ModelForm):
    class Meta:
        model = Shop
        fields = ["name", "category", "phone", "whatsapp", "address", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "مثال: صيدلية النور"}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "01012345678"}),
            "whatsapp": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "لو زي التليفون سيبها فاضية"}),
            "address": forms.TextInput(attrs={"placeholder": "مثال: شارع الجمهورية، أمام مسجد النور"}),
            "description": forms.Textarea(
                attrs={"rows": 3, "placeholder": "اكتب سطرين عن المحل: بتقدم إيه ومميز في إيه."}
            ),
        }

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data.get("phone"))
        if not is_valid_egypt_phone(phone):
            raise forms.ValidationError("اكتب رقم صحيح، مثال: 01012345678")
        return phone

    def clean_whatsapp(self):
        whatsapp = normalize_phone(self.cleaned_data.get("whatsapp"))
        if whatsapp and not is_valid_egypt_phone(whatsapp):
            raise forms.ValidationError("رقم الواتساب مش صحيح، سِيبه فاضي لو مش موجود.")
        return whatsapp


class HoursRowForm(forms.Form):
    weekday = forms.IntegerField(widget=forms.HiddenInput)
    is_closed = forms.BooleanField(required=False, label="مقفول")
    open_time = forms.TimeField(
        required=False,
        label="من",
        input_formats=["%H:%M", "%H:%M:%S"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    close_time = forms.TimeField(
        required=False,
        label="إلى",
        input_formats=["%H:%M", "%H:%M:%S"],
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )

    def clean_weekday(self):
        weekday = self.cleaned_data.get("weekday")
        if weekday is None or weekday not in range(7):
            raise forms.ValidationError("يوم غير معروف")
        return weekday

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("is_closed"):
            return cleaned
        if not cleaned.get("open_time") or not cleaned.get("close_time"):
            raise forms.ValidationError("حدد ميعاد الفتح والقفل، أو علّم إن المحل مقفول اليوم ده.")
        return cleaned


HoursFormSet = formset_factory(HoursRowForm, extra=0)


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "price", "note"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "مثال: بنادول 500 مجم"}),
            "price": forms.NumberInput(attrs={"step": "0.25", "min": "0", "inputmode": "decimal"}),
            "note": forms.TextInput(attrs={"placeholder": "مثال: العلبة 20 قرص"}),
        }


class NoticeForm(forms.ModelForm):
    class Meta:
        model = Notice
        fields = ["title", "body"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "مثال: فرصة عمل في كافيه"}),
            "body": forms.Textarea(
                attrs={"rows": 4, "placeholder": "اكتب تفاصيل الإعلان: إيه المطلوب والتواصل إزاي."}
            ),
        }
