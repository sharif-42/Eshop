from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.forms import StaffAddForm
from dashboard.mixins import StaffRequiredMixin
from dashboard.services import StaffQueries
from users.exceptions import StaffChangeNotAllowedException
from users.services import UserService


class SuperuserRequiredMixin(StaffRequiredMixin):
    """Staff pages for superusers only; other staff get 403."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff and not request.user.is_superuser:
            raise PermissionDenied("Only superusers can manage staff.")
        return super().dispatch(request, *args, **kwargs)


class StaffListView(SuperuserRequiredMixin, View):
    template_name = "dashboard/staff_list.html"
    queries_class = StaffQueries
    service_class = UserService

    def get(self, request):
        return self.show(request, StaffAddForm())

    def post(self, request):
        """Add staff access to the account with this phone number or email."""
        form = StaffAddForm(request.POST)
        if not form.is_valid():
            return self.show(request, form)
        user = self.service_class().get_by_identifier(form.cleaned_data["identifier"])
        if user is None:
            form.add_error("identifier", "No account with this phone number or email. They sign up in the shop first.")
            return self.show(request, form)
        if user.is_staff:
            form.add_error("identifier", f"{user.get_full_name() or user.phone_number} is staff already.")
            return self.show(request, form)
        try:
            self.service_class.set_staff(user, True, by=request.user)
        except StaffChangeNotAllowedException as error:
            form.add_error("identifier", str(error.default_detail))
            return self.show(request, form)
        messages.success(request, f"{user.get_full_name() or user.phone_number} can use the dashboard now. "
                                  "They log in with their own password.")
        return redirect("dashboard:staff-list")

    def show(self, request, form):
        return render(request, self.template_name, {"form": form, "staff": self.queries_class.list_staff()})


class StaffRemoveView(SuperuserRequiredMixin, View):
    queries_class = StaffQueries
    service_class = UserService

    def post(self, request, pk):
        user = self.queries_class.find_user(pk)
        if user is None:
            raise Http404("No such account.")
        try:
            changed = self.service_class.set_staff(user, False, by=request.user)
        except StaffChangeNotAllowedException as error:
            messages.error(request, str(error.default_detail))
        else:
            if changed:
                messages.success(request, f"Took away {user.get_full_name() or user.phone_number}'s dashboard access. "
                                          "Their session ends at their next click.")
        return redirect("dashboard:staff-list")
