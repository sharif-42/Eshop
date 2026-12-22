import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from catalogs.models import CatalogImage
from catalogs.services import CatalogService

pytestmark = pytest.mark.django_db


class TestCatalogImageModel:
    def test_files_go_under_the_catalog_code_and_images_come_in_sort_order(self, catalog_factory,
                                                                           catalog_image_factory):
        eid = catalog_factory.create(code="eid")
        second = catalog_image_factory.create(catalog=eid, sort_order=1, image__filename="b.png")
        first = catalog_image_factory.create(catalog=eid, sort_order=0, image__filename="a.png")

        assert first.image.name == "catalogs/eid/a.webp"
        assert list(eid.images.all()) == [first, second]

    def test_deleting_the_catalog_deletes_its_images_and_files(self, catalog, catalog_image_factory,
                                                              django_capture_on_commit_callbacks):
        image = catalog_image_factory.create(catalog=catalog)
        storage, name = image.image.storage, image.image.name

        with django_capture_on_commit_callbacks(execute=True):
            catalog.delete()

        assert not CatalogImage.objects.exists()
        assert not storage.exists(name)


class TestCatalogImageService:
    def test_add_images_puts_them_after_the_existing_ones(self, catalog, catalog_image_factory, image_file):
        existing = catalog_image_factory.create(catalog=catalog, sort_order=4)

        added = CatalogService().add_images(catalog, [image_file("one.png"), image_file("two.png")])

        assert [image.sort_order for image in added] == [5, 6]
        assert list(catalog.images.all()) == [existing, *added]

    def test_a_bad_file_is_named_and_nothing_is_saved(self, catalog, image_file):
        bad = SimpleUploadedFile("notes.txt", b"plain text", content_type="text/plain")

        with pytest.raises(ValidationError, match="notes.txt"):
            CatalogService().add_images(catalog, [image_file("ok.png"), bad])

        assert not CatalogImage.objects.exists()

    def test_update_image_sets_the_alt_text_and_checks_its_length(self, catalog_image):
        CatalogService.update_image(catalog_image, "Eid banner")
        catalog_image.refresh_from_db()
        assert catalog_image.alt_text == "Eid banner"

        with pytest.raises(ValidationError):
            CatalogService.update_image(catalog_image, "x" * 300)

    def test_move_image_swaps_places_and_renumbers(self, catalog, catalog_image_factory):
        first = catalog_image_factory.create(catalog=catalog, sort_order=3)
        second = catalog_image_factory.create(catalog=catalog, sort_order=7)

        CatalogService().move_image(second, -1)
        assert list(catalog.images.values_list("pk", "sort_order")) == [(second.pk, 0), (first.pk, 1)]

        CatalogService().move_image(second, -1)  # already first: stays
        assert list(catalog.images.values_list("pk", flat=True)) == [second.pk, first.pk]

    def test_delete_image_removes_the_row_and_the_file_after_commit(self, catalog_image,
                                                                    django_capture_on_commit_callbacks):
        storage, name = catalog_image.image.storage, catalog_image.image.name

        with django_capture_on_commit_callbacks(execute=True):
            CatalogService.delete_image(catalog_image)

        assert not CatalogImage.objects.exists()
        assert not storage.exists(name)
