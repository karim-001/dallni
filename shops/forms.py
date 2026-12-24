from django import forms
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import UploadedFile
from django.forms import formset_factory

from core.images import process_image

from accounts.models import is_valid_egypt_phone, normalize_phone

from .models import RATING_CHOICES, ProductRating, Review, Notice, NoticeComment, Product, Shop


class ShopForm(forms.ModelForm):
    """بيانات المحل أو الصنايعي. الصنايعي: حرفة بدل المنتجات، والعنوان اختياري."""

    remove_photo = forms.BooleanField(label="شيل الصورة الحالية", required=False)

    class Meta:
        model = Shop
        fields = ["category", "trade", "name", "photo", "phone", "whatsapp", "address", "description"]
        labels = {"name": "الاسم", "category": "النوع"}
        help_texts = {
            "photo": "لوجو المحل، أو صورتك لو صنايعي. بنصغّرها تلقائيًا.",
            "trade": "اختار حرفتك بالظبط، عشان الناس تلاقيك لما تدوّر عليها.",
        }
        widgets = {
            "photo": forms.FileInput(attrs={"accept": "image/*"}),
            "name": forms.TextInput(attrs={"placeholder": "مثال: صيدلية النور، أو اسمك لو صنايعي"}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "01012345678"}),
            "whatsapp": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "لو زي التليفون سيبها فاضية"}),
            "address": forms.TextInput(attrs={"placeholder": "مثال: شارع الجمهورية، أمام مسجد النور"}),
            "description": forms.Textarea(
                attrs={"rows": 3, "placeholder": "اكتب سطرين عن المحل: بتقدم إيه ومميز في إيه."}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["trade"].choices = [("", "اختار الحرفة")] + list(Shop.Trade.choices)
        if not self.instance.photo:
            del self.fields["remove_photo"]

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if isinstance(photo, UploadedFile):
            return process_image(photo)
        return photo

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("category") == Shop.Category.CRAFTSMAN:
            if not cleaned.get("trade"):
                self.add_error("trade", "اختار حرفتك.")
        else:
            cleaned["trade"] = ""
            if not (cleaned.get("address") or "").strip():
                self.add_error("address", "اكتب عنوان المحل.")
        if cleaned.get("remove_photo") and not isinstance(cleaned.get("photo"), ContentFile):
            cleaned["photo"] = False
        return cleaned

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
    remove_image = forms.BooleanField(label="شيل الصورة الحالية", required=False)

    class Meta:
        model = Product
        fields = ["name", "price", "sale_price", "note", "image"]
        help_texts = {
            "image": "صورة واضحة للمنتج. بنصغّرها تلقائيًا.",
            "sale_price": "عامل عرض؟ اكتب السعر بعد الخصم، والموقع هيحسب النسبة ويكتبها على المنتج. سيبه فاضي لو مفيش عرض.",
        }
        widgets = {
            "image": forms.FileInput(attrs={"accept": "image/*"}),
            "name": forms.TextInput(attrs={"placeholder": "مثال: بنادول 500 مجم"}),
            "price": forms.NumberInput(attrs={"step": "0.25", "min": "0", "inputmode": "decimal"}),
            "sale_price": forms.NumberInput(attrs={"step": "0.25", "min": "0", "inputmode": "decimal", "placeholder": "مثال: 30"}),
            "note": forms.TextInput(attrs={"placeholder": "مثال: العلبة 20 قرص"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.instance.image:
            del self.fields["remove_image"]

    def clean_image(self):
        image = self.cleaned_data.get("image")
        # صورة جديدة اترفعت دلوقتي → نصغّرها ونحوّلها WebP
        if isinstance(image, UploadedFile):
            return process_image(image)
        return image

    def clean(self):
        cleaned = super().clean()
        price, sale = cleaned.get("price"), cleaned.get("sale_price")
        if price is not None and sale is not None and sale >= price:
            self.add_error("sale_price", "سعر العرض لازم يكون أقل من السعر الأصلي.")
        # "شيل الصورة" من غير ما يرفع صورة جديدة
        if cleaned.get("remove_image") and not isinstance(cleaned.get("image"), ContentFile):
            cleaned["image"] = False
        return cleaned


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.ImageField):
    """أكتر من صورة في حقل واحد (الطريقة اللي في توثيق Django)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault(
            "widget", MultipleFileInput(attrs={"accept": "image/*", "data-max": settings.MAX_NOTICE_IMAGES})
        )
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        single = super().clean
        if isinstance(data, (list, tuple)):
            return [single(item, initial) for item in data if item]
        return [single(data, initial)] if data else []


class NoticeForm(forms.ModelForm):
    images = MultipleImageField(
        label="صور (اختياري)",
        required=False,
        help_text=f"لحد {settings.MAX_NOTICE_IMAGES} صور. بنصغّرها تلقائيًا ونشيل منها مكان التصوير.",
    )

    class Meta:
        model = Notice
        fields = ["title", "body"]
        widgets = {
            "title": forms.TextInput(attrs={"placeholder": "مثال: فرصة عمل في كافيه"}),
            "body": forms.Textarea(
                attrs={"rows": 4, "placeholder": "اكتب تفاصيل الإعلان: إيه المطلوب والتواصل إزاي."}
            ),
        }

    def clean_images(self):
        files = self.cleaned_data.get("images") or []
        if len(files) > settings.MAX_NOTICE_IMAGES:
            raise forms.ValidationError(f"أقصى عدد {settings.MAX_NOTICE_IMAGES} صور للإعلان.")
        return [process_image(f) for f in files]


class NoticeCommentForm(forms.ModelForm):
    class Meta:
        model = NoticeComment
        fields = ["body"]
        labels = {"body": "تعليقك"}
        widgets = {
            "body": forms.Textarea(attrs={"rows": 2, "maxlength": 500, "placeholder": "اكتب تعليقك…"}),
        }

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").strip()
        if not body:
            raise forms.ValidationError("اكتب التعليق الأول.")
        return body


class ReviewForm(forms.ModelForm):
    rating = forms.TypedChoiceField(
        label="تقييمك",
        choices=RATING_CHOICES,
        coerce=int,
        widget=forms.RadioSelect,
        error_messages={"required": "اختار عدد النجوم.", "invalid_choice": "اختار من 1 لـ 5 نجوم."},
    )

    class Meta:
        model = Review
        fields = ["rating", "comment"]
        labels = {"comment": "تعليقك (اختياري)"}
        widgets = {
            "comment": forms.Textarea(
                attrs={"rows": 3, "maxlength": 500, "placeholder": "اكتب تجربتك: الخدمة، الأسعار، المواعيد…"}
            ),
        }


class ProductRatingForm(forms.ModelForm):
    rating = forms.TypedChoiceField(choices=RATING_CHOICES, coerce=int, widget=forms.RadioSelect)

    class Meta:
        model = ProductRating
        fields = ["rating"]
