"""حساب المستخدم: بيتسجل برقم الموبايل والباسورد."""
import re

from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone

ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

EGYPT_PHONE_RE = re.compile(r"^(?:01\d{9}|0[2-9]\d{7,8})$")


def normalize_phone(raw):
    """يوحّد شكل الرقم: أرقام إنجليزي، من غير مسافات أو شرطات أو كود الدولة."""
    if not raw:
        return ""
    value = str(raw).translate(ARABIC_DIGITS)
    value = re.sub(r"[\s\-().]", "", value)
    if value.startswith("+20"):
        value = "0" + value[3:]
    elif value.startswith("0020"):
        value = "0" + value[4:]
    elif value.startswith("20") and len(value) == 12:
        value = "0" + value[2:]
    return value


def is_valid_egypt_phone(value):
    return bool(EGYPT_PHONE_RE.match(value or ""))


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, phone, password, **extra_fields):
        if not phone:
            raise ValueError("رقم الموبايل مطلوب")
        user = self.model(phone=normalize_phone(phone), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(self, phone, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(phone, password, **extra_fields)

    def create_superuser(self, phone, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("السوبر يوزر لازم يكون is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("السوبر يوزر لازم يكون is_superuser=True")
        return self._create_user(phone, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    phone = models.CharField("رقم الموبايل", max_length=20, unique=True)
    name = models.CharField("الاسم", max_length=80, blank=True)
    is_active = models.BooleanField("مفعّل", default=True)
    is_staff = models.BooleanField("دخول لوحة الإدارة", default=False)
    date_joined = models.DateTimeField("تاريخ التسجيل", default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = "مستخدم"
        verbose_name_plural = "المستخدمين"

    def __str__(self):
        return self.name or self.phone

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.name or self.phone

    def get_full_name(self):
        return self.name or self.phone

    def get_short_name(self):
        return self.name or self.phone
