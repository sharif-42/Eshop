from django.db.models import Count

from products.models import Brand


class BrandQueries:
    """What the dashboard reads about brands."""

    model = Brand

    def list_brands(self):
        """Every brand, inactive ones included, by name, with ``product_count``."""
        return list(self.model.objects.annotate(product_count=Count("products")).order_by("name", "id"))

    def find_brand(self, code) -> Brand | None:
        return self.model.objects.filter(code=code).first()
