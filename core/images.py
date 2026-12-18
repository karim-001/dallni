"""معالجة الصور المرفوعة: تصغير، تحويل لـ WebP، وشيل بيانات EXIF (زي مكان التصوير)."""
import uuid
from io import BytesIO

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1600          # أطول ضلع بعد التصغير
WEBP_QUALITY = 80
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "MPO"}  # MPO = صور بعض الموبايلات


def process_image(uploaded):
    """بيرجع ContentFile بصيغة WebP واسم عشوائي، أو يرفع ValidationError بالعربي."""
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if uploaded.size > max_bytes:
        raise ValidationError(f"الصورة أكبر من {settings.MAX_UPLOAD_MB} ميجا.")
    try:
        uploaded.seek(0)
        image = Image.open(uploaded)
        if image.format not in ALLOWED_FORMATS:
            raise ValidationError("الصورة لازم تكون JPG أو PNG أو WebP.")
        image = ImageOps.exif_transpose(image)  # يعدّل اتجاه صور الموبايل
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        out = BytesIO()
        # الحفظ من غير exif = شيل مكان التصوير ونوع الموبايل
        image.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise ValidationError("الملف ده مش صورة سليمة.")
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.webp")


def delete_file(field_file):
    """يمسح الملف من التخزين لو موجود، من غير ما يوقع لو مش موجود."""
    if field_file and field_file.name:
        try:
            field_file.storage.delete(field_file.name)
        except Exception:  # noqa: BLE001 — مسح ملف قديم مش لازم يوقع الطلب
            pass
