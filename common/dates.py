from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.conf import settings
from django.utils import timezone


# The last day a date field starts on in the dashboard: so far off that it reads as "no end".
NO_END_DAY = date(2099, 12, 31)


def shop_today() -> date:
    """Today in the shop's time zone (SHOP_TIME_ZONE): the day product and price dates are compared with."""
    return timezone.localdate(timezone=ZoneInfo(settings.SHOP_TIME_ZONE))


def shop_day_start(day: date) -> datetime:
    """The moment ``day`` begins in the shop's time zone."""
    return datetime.combine(day, time.min, tzinfo=ZoneInfo(settings.SHOP_TIME_ZONE))


def shop_date(moment: datetime) -> date:
    """The shop's day a moment falls on."""
    return timezone.localdate(moment, timezone=ZoneInfo(settings.SHOP_TIME_ZONE))
