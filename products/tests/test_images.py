import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from products.models import ProductImage

pytestmark = pytest.mark.django_db

PRODUCT_LIST_URL = reverse(f"{settings.API_VERSION_NAMESPACE}:products:product-list")


def details_url(code):
    return reverse(f"{settings.API_VERSION_NAMESPACE}:products:product-details", kwargs={"code": code})


def test_list_returns_all_images_in_order(product_factory, product_image_factory):
    with_images = product_factory.create(code="kettle")
    product_image_factory.create(product=with_images, sort_order=2, alt_text="Side", image__filename="side.png")
    product_image_factory.create(product=with_images, sort_order=1, alt_text="Front", image__filename="front.png")
    product_factory.create(code="no-images")

    results = APIClient().get(PRODUCT_LIST_URL).data["results"]
    images = {p["code"]: p["images"] for p in results}

    assert images == {
        "kettle": [
            {"url": "http://testserver/media/products/kettle/front.webp", "alt": "Front", "option": None},
            {"url": "http://testserver/media/products/kettle/side.webp", "alt": "Side", "option": None},
        ],
        "no-images": [],
    }


def test_details_list_all_images_in_order(product, product_image_factory):
    product_image_factory.create(product=product, sort_order=2, alt_text="Back", image__filename="back.png")
    product_image_factory.create(product=product, sort_order=1, alt_text="Front", image__filename="front.png")

    images = APIClient().get(details_url(product.code)).data["images"]

    assert images == [
        {"url": f"http://testserver/media/products/{product.code}/front.webp", "alt": "Front", "option": None},
        {"url": f"http://testserver/media/products/{product.code}/back.webp", "alt": "Back", "option": None},
    ]


@pytest.mark.parametrize(
    "name, size",
    [("photo.gif", 10), ("photo.png", 5 * 1024 * 1024 + 1)],
    ids=["wrong-type", "over-5-mb"],
)
def test_upload_rules(product, name, size):
    image = ProductImage(product=product, image=SimpleUploadedFile(name, b"x" * size))

    with pytest.raises(ValidationError) as error:
        image.full_clean()

    assert "image" in error.value.message_dict


@pytest.mark.parametrize("delete", ["image", "product"])
def test_deleting_removes_the_file(product_image, django_capture_on_commit_callbacks, delete):
    storage, name = product_image.image.storage, product_image.image.name
    assert storage.exists(name)

    with django_capture_on_commit_callbacks(execute=True):
        (product_image if delete == "image" else product_image.product).delete()

    assert not storage.exists(name)
