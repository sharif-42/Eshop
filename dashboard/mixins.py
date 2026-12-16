from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import SESSION_KEY, logout
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from dashboard.htmx import hx_redirect, is_htmx
from users.authentication import user_can_authenticate


class StaffRequiredMixin:
    """
    Every dashboard view: only active, unblocked staff. Checked on each request, so blocking a staff
    user (or taking away staff) ends their session at once. Pages show and read dates in
    DASHBOARD_TIME_ZONE.
    """

    def dispatch(self, request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated and SESSION_KEY in request.session:
            # The session names a user the login backend now refuses (blocked or deactivated): end it,
            # so unblocking doesn't quietly bring it back.
            return self._refuse(request)
        if not user.is_authenticated:
            return self._to_login(request, next_url=request.get_full_path())
        if not (user.is_staff and user_can_authenticate(user)):
            return self._refuse(request)
        with timezone.override(ZoneInfo(settings.DASHBOARD_TIME_ZONE)):
            response = super().dispatch(request, *args, **kwargs)
            # Template responses render after dispatch returns; render them while the time zone is set.
            if hasattr(response, "render") and not getattr(response, "is_rendered", True):
                response.render()
        return response

    def _refuse(self, request):
        logout(request)
        messages.error(request, "This account can't use the dashboard.")
        return self._to_login(request)

    @staticmethod
    def _to_login(request, next_url=None):
        url = reverse("dashboard:login")
        if next_url and not is_htmx(request):
            url = f"{url}?{urlencode({'next': next_url})}"
        return hx_redirect(url) if is_htmx(request) else redirect(url)
