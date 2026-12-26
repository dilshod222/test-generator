"""
Django settings for config project.
"""

import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# =========================
# SECURITY
# =========================

SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "django-insecure-local-development-key-change-this-in-production"
)

DEBUG = os.getenv("DEBUG", "True") == "True"

# Telefon bir xil Wi-Fi tarmog'ida kompyuterga ulanishi uchun (192.168.x.x)
# lokal rejimda barcha hostlarga ruxsat beriladi. Serverda ALLOWED_HOSTS
# muhit o'zgaruvchisi bilan aniq domen ko'rsatiladi: "mysite.uz,www.mysite.uz".
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("ALLOWED_HOSTS", "*" if DEBUG else "127.0.0.1,localhost").split(",")
    if host.strip()
]

CORS_ALLOWED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",

    "http://127.0.0.1:18753",
    "http://127.0.0.1:18754",
    "http://127.0.0.1:18755",
    "http://127.0.0.1:18756",
    "http://127.0.0.1:19000",

    "http://localhost:18753",
    "http://localhost:18754",
    "http://localhost:18755",
    "http://localhost:18756",
    "http://localhost:19000",
]

CSRF_TRUSTED_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",

    "http://127.0.0.1:18753",
    "http://127.0.0.1:18754",
    "http://127.0.0.1:18755",
    "http://127.0.0.1:18756",
    "http://127.0.0.1:19000",

    "http://localhost:18753",
    "http://localhost:18754",
    "http://localhost:18755",
    "http://localhost:18756",
    "http://localhost:19000",
]

CORS_ALLOW_ALL_ORIGINS = DEBUG
# =========================
# APPLICATIONS
# =========================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "rest_framework",
    "corsheaders",

    "exams",
    "api",
    "telegram_app",
    "accounts",
]

# =========================
# MIDDLEWARE
# =========================

MIDDLEWARE = [

    # Serverda butun sayt parol bilan yopiladi (SITE_USERNAME / SITE_PASSWORD).
    "config.basic_auth.SiteBasicAuthMiddleware",

    "corsheaders.middleware.CorsMiddleware",

    "django.middleware.security.SecurityMiddleware",

    # WhiteNoise must be directly after SecurityMiddleware
    "whitenoise.middleware.WhiteNoiseMiddleware",

    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "accounts.middleware.AccountMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# =========================
# TEMPLATES
# =========================

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",

        "DIRS": [
            BASE_DIR / "exams" / "templates",
        ],

        "APP_DIRS": True,

        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# =========================
# DATABASE
# =========================

DATABASE_URL = os.getenv("DATABASE_URL")

if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=600,
            ssl_require=not DEBUG,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# =========================
# PASSWORD VALIDATION
# =========================

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

# =========================
# INTERNATIONALIZATION
# =========================

LANGUAGE_CODE = "uz"

TIME_ZONE = "Asia/Tashkent"

USE_I18N = True

USE_TZ = True

# =========================
# STATIC FILES
# =========================

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STATICFILES_DIRS = []

# Serverda React (Vite) build shu papkadan beriladi: frontend/dist.
# Bo'sh bo'lsa — frontend alohida (npm run dev) ishlaydi, eski holat.
FRONTEND_DIST_DIR = os.getenv("FRONTEND_DIST_DIR", "")
if FRONTEND_DIST_DIR and Path(FRONTEND_DIST_DIR).is_dir():
    FRONTEND_DIST_DIR = Path(FRONTEND_DIST_DIR)
    WHITENOISE_ROOT = FRONTEND_DIST_DIR  # /assets/..., /favicon.svg ...
else:
    FRONTEND_DIST_DIR = None

# Telefon rasmlari katta bo'ladi (bir nechta 4-8 MB rasm birdaniga).
DATA_UPLOAD_MAX_MEMORY_SIZE = 200 * 1024 * 1024
# Yuklangan fayllar tekshiruv davomida operativ xotirada qoladi.
FILE_UPLOAD_MAX_MEMORY_SIZE = 200 * 1024 * 1024
FILE_UPLOAD_HANDLERS = ["django.core.files.uploadhandler.MemoryFileUploadHandler"]
DATA_UPLOAD_MAX_NUMBER_FILES = 500

STORAGES = {
    "default": {
        "BACKEND": ("exams.services.database_storage.DatabaseFileStorage"
                    if os.getenv("DATABASE_FILE_STORAGE") == "1"
                    else "django.core.files.storage.FileSystemStorage"),
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# =========================
# MEDIA FILES
# =========================

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# =========================
# DEFAULT PRIMARY KEY
# =========================

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# =========================
# PRODUCTION SECURITY
# =========================

if not DEBUG:
    CSRF_TRUSTED_ORIGINS_ENV = os.getenv("CSRF_TRUSTED_ORIGINS", "")

    CSRF_TRUSTED_ORIGINS = [
        origin.strip()
        for origin in CSRF_TRUSTED_ORIGINS_ENV.split(",")
        if origin.strip()
    ]

    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


REST_FRAMEWORK = {
    # `format` javob varaqasining DOCX/PDF turini bildiradi.
    # DRF bu parametrni renderer format suffix deb talqin qilmasin.
    "URL_FORMAT_OVERRIDE": None,
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.AllowAny",
    ],
    # Saytning umumiy paroli (Basic Auth) DRF foydalanuvchi logini deb
    # tushunilmasligi uchun faqat sessiya autentifikatsiyasi qoldiriladi.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
}

import os
from pathlib import Path

DESKTOP_RUNTIME_DIR = os.environ.get("TEST_GENERATOR_RUNTIME_DIR")

if DESKTOP_RUNTIME_DIR:
    DESKTOP_RUNTIME_DIR = Path(DESKTOP_RUNTIME_DIR)
    DESKTOP_DATA_DIR = DESKTOP_RUNTIME_DIR / "data"
    DESKTOP_MEDIA_DIR = DESKTOP_RUNTIME_DIR / "media"

    DESKTOP_DATA_DIR.mkdir(exist_ok=True)
    DESKTOP_MEDIA_DIR.mkdir(exist_ok=True)

    DATABASES["default"]["NAME"] = str(DESKTOP_DATA_DIR / "db.sqlite3")
    MEDIA_ROOT = str(DESKTOP_MEDIA_DIR)


PRIVATE_MEDIA = os.getenv("PRIVATE_MEDIA") == "1"
if os.getenv("REQUIRE_SITE_AUTH") == "1":
    if not os.getenv("SITE_USERNAME") or not os.getenv("SITE_PASSWORD"):
        raise RuntimeError("Sayt uchun SITE_USERNAME va SITE_PASSWORD kerak.")
    if DEBUG or SECRET_KEY.startswith("django-insecure-"):
        raise RuntimeError("Serverda DEBUG=False va maxfiy SECRET_KEY kerak.")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

# Har kimga alohida hisob. Lokal va desktop rejimda o'chirilgan: u yerda kirish so'ralmaydi.
ACCOUNTS = "1" in (os.getenv("REQUIRE_ACCOUNTS"), os.getenv("REQUIRE_SITE_AUTH"))
if ACCOUNTS:
    SESSION_COOKIE_AGE = 30 * 24 * 60 * 60
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
