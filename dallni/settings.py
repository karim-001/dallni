"""إعدادات مشروع دلّني.

كل حاجة بتتغير بين التطوير والإنتاج بتيجي من متغيرات البيئة أو من ملف .env
(بيتقري تلقائيًا لو موجود). شوف .env.example.
"""
import os
import sys
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# ملف .env اختياري؛ متغيرات البيئة الحقيقية ليها الأولوية عليه.
load_dotenv(BASE_DIR / ".env", override=False)

TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"


def env_bool(name, default):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", True)

# مفتاح التطوير الافتراضي بيشتغل محليًا بس. في الإنتاج لازم تحدد DJANGO_SECRET_KEY.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("DJANGO_SECRET_KEY لازم يتحدد لما DJANGO_DEBUG=0")
    SECRET_KEY = "dev-only-insecure-key-change-me-7f3b1c9a4e2d8b6f0a5c3e7d1b9f4a2c"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost")
# مثال: https://dallni.com,https://www.dallni.com
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")
# بدل صفحة Django الإنجليزي: يرجّع المستخدم لنفس الفورم بتوكن جديد
CSRF_FAILURE_VIEW = "core.views.csrf_failure"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "accounts",
    "shops",
    "panel",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "dallni.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.notifications",
            ],
        },
    },
]

WSGI_APPLICATION = "dallni.wsgi.application"

# ---------------------------------------------------------------------------
# قاعدة البيانات
# DATABASE_URL موجود  → PostgreSQL (Supabase). استخدم رابط "Session pooler"
#                        من Supabase (port 5432) لأنه بيشتغل على IPv4.
# DATABASE_URL مش موجود → SQLite محلي (للتجربة السريعة والاختبارات).
# ---------------------------------------------------------------------------
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL and not TESTING:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=int(os.environ.get("DB_CONN_MAX_AGE", "60")),
            conn_health_checks=True,
            ssl_require=env_bool("DB_SSL_REQUIRE", True),
        )
    }
    # Supabase "Transaction pooler" (port 6543) مبيدعمش server-side cursors.
    if DATABASES["default"].get("PORT") in (6543, "6543"):
        DATABASES["default"]["DISABLE_SERVER_SIDE_CURSORS"] = True
        DATABASES["default"]["CONN_MAX_AGE"] = 0
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# الاختبارات بتشتغل على SQLite دايمًا عشان تبقى سريعة ومتلمسش Supabase.
# لو عايز تختبر على Postgres: TEST_DATABASE_URL=postgres://... python manage.py test
if TESTING and os.environ.get("TEST_DATABASE_URL"):
    DATABASES = {"default": dj_database_url.parse(os.environ["TEST_DATABASE_URL"])}

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"  # التوجيه الفعلي حسب نوع الحساب في PhoneLoginView
LOGOUT_REDIRECT_URL = "home"

LANGUAGE_CODE = "ar"
TIME_ZONE = "Africa/Cairo"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# الملفات الثابتة (WhiteNoise بيقدّمها في الإنتاج من غير nginx)
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# في الإنتاج: ملفات مضغوطة بأسماء فيها hash (كاش طويل). محتاجة collectstatic قبل التشغيل.
# ---------------------------------------------------------------------------
# الصور اللي الناس بترفعها (media)
# SUPABASE_STORAGE_BUCKET متحدد → Supabase Storage (S3). الـ bucket لازم يبقى Public.
# مش متحدد → فولدر media/ على الجهاز (للتطوير).
# ---------------------------------------------------------------------------
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
SUPABASE_STORAGE_BUCKET = os.environ.get("SUPABASE_STORAGE_BUCKET", "").strip()
if SUPABASE_STORAGE_BUCKET and not TESTING:
    # مثال: https://abcd.supabase.co  (من Project Settings → API)
    _supabase_url = os.environ["SUPABASE_URL"].rstrip("/")
    DEFAULT_FILE_STORAGE_BACKEND = {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": SUPABASE_STORAGE_BUCKET,
            "endpoint_url": f"{_supabase_url}/storage/v1/s3",
            "region_name": os.environ.get("SUPABASE_S3_REGION", "eu-central-1"),
            "access_key": os.environ["SUPABASE_S3_ACCESS_KEY_ID"],
            "secret_key": os.environ["SUPABASE_S3_SECRET_ACCESS_KEY"],
            # روابط عامة ثابتة من غير توقيع (الـ bucket عام)
            "custom_domain": f"{_supabase_url.split('://', 1)[1]}/storage/v1/object/public/{SUPABASE_STORAGE_BUCKET}",
            "querystring_auth": False,
            "file_overwrite": False,
            "default_acl": None,
            "addressing_style": "path",
            "signature_version": "s3v4",
            "object_parameters": {"CacheControl": "public, max-age=31536000, immutable"},
        },
    }
else:
    DEFAULT_FILE_STORAGE_BACKEND = {"BACKEND": "django.core.files.storage.FileSystemStorage"}

# أقصى حجم لصورة واحدة قبل التصغير، وأقصى عدد صور للإعلان
MAX_UPLOAD_MB = 8
MAX_NOTICE_IMAGES = 3

STORAGES = {
    "default": DEFAULT_FILE_STORAGE_BACKEND,
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG or TESTING
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

# في التطوير WhiteNoise بيقرا من static/ مباشرة من غير collectstatic
WHITENOISE_USE_FINDERS = DEBUG or TESTING
WHITENOISE_AUTOREFRESH = DEBUG or TESTING

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------------------------------------------------------------------------
# الكاش: بيستخدمه الـ rate limiting وكاش الصفحة الرئيسية.
# DJANGO_CACHE=db → كاش في قاعدة البيانات، مشترك بين كل عمليات gunicorn
#                   (محتاج مرة واحدة: python manage.py createcachetable)
# غير كده       → كاش في الذاكرة (كفاية للتطوير)
# ---------------------------------------------------------------------------
if os.environ.get("DJANGO_CACHE") == "db" and not TESTING:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "dallni_cache",
        }
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# عدد عناصر الصفحة الواحدة في القوايم العامة
PAGE_SIZE = 20

# ---------------------------------------------------------------------------
# الأمان في الإنتاج (بيتفعل لوحده لما DEBUG=0)
# ---------------------------------------------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "2592000"))  # 30 يوم
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # أصحاب المحلات يفضلوا مسجلين شهر

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO" if not DEBUG else "WARNING"},
    "loggers": {
        "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
    },
}
