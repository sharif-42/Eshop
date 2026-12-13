from django.utils.translation import gettext_lazy as _

from rest_utils.exceptions import NotFoundException


class CatalogNotFoundException(NotFoundException):
    default_code = "CATALOG_NOT_FOUND"
    default_detail = _("Catalog not found.")
