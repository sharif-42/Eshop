from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.views import View

from dashboard.forms import AttributeForm, AttributeValueInlineFormSet
from dashboard.mixins import StaffRequiredMixin
from products.services import AttributeService


class AttributeListView(StaffRequiredMixin, View):
    service_class = AttributeService

    def get(self, request):
        return render(request, "dashboard/attribute_list.html",
                      {"attributes": self.service_class().list_attributes()})


class AttributeEditView(StaffRequiredMixin, View):
    """Create (no code) or edit an attribute and its values on one form."""

    template_name = "dashboard/attribute_form.html"
    service_class = AttributeService

    def load(self, code):
        if code is None:
            return None
        attribute = self.service_class().find_attribute(code)
        if attribute is None:
            raise Http404("No such attribute.")
        return attribute

    def get(self, request, code=None):
        attribute = self.load(code)
        return self.show(request, attribute, AttributeForm(instance=attribute),
                         AttributeValueInlineFormSet(instance=attribute, prefix="values"))

    def post(self, request, code=None):
        attribute = self.load(code)
        form = AttributeForm(request.POST, instance=attribute)
        formset = AttributeValueInlineFormSet(request.POST, instance=attribute, prefix="values")
        if not (form.is_valid() and formset.is_valid()):
            return self.show(request, attribute, form, formset)
        saved = self.service_class.save(form, formset)
        messages.success(request, f"Saved {saved.name}.")
        return redirect("dashboard:attribute-edit", code=saved.code)

    def show(self, request, attribute, form, formset):
        used_by = self.service_class.products_with(attribute) if attribute else []
        return render(request, self.template_name,
                      {"attribute": attribute, "form": form, "formset": formset, "used_by": used_by})
