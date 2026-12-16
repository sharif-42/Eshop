from django.contrib import messages
from django.contrib.auth import login, logout
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views import View

from dashboard.forms import LoginForm
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import LoginLimiter
from rest_utils.exceptions import BaseException as ServiceException
from users.exceptions import AccountBlockedException
from users.models.user_login_log import LoginSource
from users.services import AuthService

SESSION_HOURS = 12


class LoginView(View):
    template_name = "dashboard/login.html"
    service_class = AuthService

    def get(self, request):
        if request.user.is_authenticated and request.user.is_staff:
            return redirect(self._next_url(request))
        return render(request, self.template_name, {"form": LoginForm(), "next": request.GET.get("next", "")})

    def post(self, request):
        form = LoginForm(request.POST)
        if form.is_valid():
            user = self._check(request, form)
            if user is not None:
                login(request, user, backend="users.backends.PhoneOrEmailBackend")
                request.session.set_expiry(SESSION_HOURS * 3600)
                return redirect(self._next_url(request))
        return render(request, self.template_name, {"form": form, "next": request.POST.get("next", "")})

    def _check(self, request, form):
        """The user, or None with the reason added to the form."""
        ip_address = request.META.get("REMOTE_ADDR")  # proxy headers can be forged until a trusted proxy is set up
        if not LoginLimiter().allow(ip_address):
            form.add_error(None, "Too many tries. Wait a minute and try again.")
            return None
        try:
            return self.service_class().check_credentials(
                form.cleaned_data["identifier"], form.cleaned_data["password"], ip_address=ip_address,
                user_agent=request.META.get("HTTP_USER_AGENT", ""), source=LoginSource.DASHBOARD, staff_only=True,
            )
        except (ServiceException, AccountBlockedException) as error:
            form.add_error(None, str(error))
            return None

    @staticmethod
    def _next_url(request) -> str:
        """``next`` when it is a dashboard page on this site; the dashboard home otherwise."""
        home = reverse("dashboard:home")
        next_url = request.POST.get("next") or request.GET.get("next") or ""
        safe = url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                               require_https=request.is_secure())
        return next_url if safe and next_url.startswith(home) else home


class LogoutView(View):
    def post(self, request):
        logout(request)
        messages.info(request, "You're logged out.")
        return redirect("dashboard:login")


class HomeView(StaffRequiredMixin, View):
    """Products until the overview page exists."""

    def get(self, request):
        return redirect("dashboard:product-list")
