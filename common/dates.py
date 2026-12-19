from datetime import date
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


def shop_today() -> date:
    """Today in the shop's time zone (SHOP_TIME_ZONE): the day product and price dates are compared with."""
    return timezone.localdate(timezone=ZoneInfo(settings.SHOP_TIME_ZONE))
