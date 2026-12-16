import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
SECRET_KEY = os.environ["LETSGO_SECRET_KEY"]
DEBUG = os.environ.get("LETSGO_DEBUG") == "1"
ALLOWED_HOSTS = os.environ.get("LETSGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
ROOT_URLCONF = "config.urls"
AUTH_USER_MODEL = "users.User"
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "users.apps.UsersConfig",
    "saving.apps.SavingConfig",
    "trips.apps.TripsConfig",
    "itinerary.apps.ItineraryConfig",
    "finance.apps.FinanceConfig",
    "viewer.apps.ViewerConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("LETSGO_DB_NAME", "lets_go"),
        "USER": os.environ.get("LETSGO_DB_USER", "lets_go"),
        "PASSWORD": os.environ["LETSGO_DB_PASSWORD"],
        "HOST": os.environ.get("LETSGO_DB_HOST", "127.0.0.1"),
        "PORT": os.environ.get("LETSGO_DB_PORT", "55432"),
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "ru"
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
CSRF_FAILURE_VIEW = "users.views.csrf_failure"
DEMO_LOGIN_ENABLED = os.environ.get("LETSGO_DEMO_LOGIN") == "1"
DEMO_USER_EMAIL = os.environ.get("LETSGO_DEMO_EMAIL", "demo@letsgo.local")
