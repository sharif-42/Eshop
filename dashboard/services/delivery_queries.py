from django.db.models import Count

from orders.models import DeliveryOption


class DeliveryQueries:
    """What the dashboard reads about delivery options."""

    model = DeliveryOption

    def list_options(self):
        """Every option, inactive ones included, in checkout order, with ``district_count`` (0 = every district)."""
        return list(self.model.objects.annotate(district_count=Count("districts")).order_by("sort_order", "id"))

    def find_option(self, code) -> DeliveryOption | None:
        return self.model.objects.filter(code=code).first()
