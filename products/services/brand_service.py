from django.db import transaction

from products.models import Brand


class BrandService:
    """Staff edits to brands, shared by the dashboard. The shop reads brands through ProductService."""

    model = Brand

    @transaction.atomic
    def create_brand(self, data, user) -> Brand:
        """Create a brand from form ``data`` (model fields)."""
        brand = self.model(**data, created_by=user, updated_by=user)
        brand.save()
        return brand

    @staticmethod
    @transaction.atomic
    def update_brand(brand, data, user) -> Brand:
        """Change the fields in ``data``. The code is kept: shop filter links use it."""
        data = dict(data)
        data.pop("code", None)
        for field, value in data.items():
            setattr(brand, field, value)
        brand.updated_by = user
        brand.save()
        return brand
