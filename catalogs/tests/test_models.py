import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction

from catalogs.models import CatalogProduct

pytestmark = pytest.mark.django_db


def test_duplicate_catalog_code_is_rejected(catalog_factory):
    catalog_factory.create(code="summer")

    with pytest.raises(ValidationError):
        catalog_factory.create(code="summer")


def test_same_product_twice_in_one_catalog_is_rejected(catalog, product, catalog_product_factory):
    catalog_product_factory.create(catalog=catalog, product=product)

    # CatalogProduct is a plain model (no validation on save), so the database rejects it.
    with pytest.raises(IntegrityError), transaction.atomic():
        catalog_product_factory.create(catalog=catalog, product=product)


def test_same_product_in_two_catalogs_is_allowed(product, catalog_factory, catalog_product_factory):
    catalog_product_factory.create(catalog=catalog_factory.create(), product=product)
    catalog_product_factory.create(catalog=catalog_factory.create(), product=product)

    assert CatalogProduct.objects.filter(product=product).count() == 2


@pytest.mark.parametrize(
    "name, size",
    [("banner.gif", 10), ("banner.png", 5 * 1024 * 1024 + 1)],
    ids=["wrong-type", "over-5-mb"],
)
def test_banner_upload_rules(catalog_factory, name, size):
    with pytest.raises(ValidationError) as error:
        catalog_factory.create(banner_image=SimpleUploadedFile(name, b"x" * size))

    assert "banner_image" in error.value.message_dict
