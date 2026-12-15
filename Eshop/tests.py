"""
With these settings, tests run faster.
"""
from Eshop.settings.base import *  # noqa: F401,F403
from Eshop.settings.base import env

# GENERAL
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#debug
DEBUG = False
# https://docs.djangoproject.com/en/dev/ref/settings/#secret-key
SECRET_KEY = env(
    "DJANGO_SECRET_KEY",
    default="Sug2QQcTjYeA9rGFZUQtsj0O4uilvxukQeN7JBwhtnKBVnCXoFXV8Z1QF5mbCGwg",
)
# https://docs.djangoproject.com/en/dev/ref/settings/#allowed-hosts
ALLOWED_HOSTS = ["*"]

# PASSWORDS
# ------------------------------------------------------------------------------
# https://docs.djangoproject.com/en/dev/ref/settings/#password-hashers
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# CACHES
# ------------------------------------------------------------------------------
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "",
    }
}

# SMS
# ------------------------------------------------------------------------------
SMS_BACKEND = "notifications.backends.LocmemSmsBackend"
SHOP_NAME = "Eshop"
STOREFRONT_URL = "https://shop.test"
