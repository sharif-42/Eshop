"""
SMS backends. ``SMS_BACKEND`` names the class to use; a real provider is one more subclass of
BaseSmsBackend that sends over HTTP.
"""
from django.conf import settings
from django.utils.module_loading import import_string

from .base import BaseSmsBackend, SmsSendError
from .console import ConsoleSmsBackend
from .locmem import LocmemSmsBackend, outbox


def get_backend() -> BaseSmsBackend:
    return import_string(settings.SMS_BACKEND)()
