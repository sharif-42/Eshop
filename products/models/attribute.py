from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

CODE_HELP = _("Used in filter links (e.g. ?options=size:m). Filled from the name when left blank; "
              "changing it breaks links shoppers have saved.")


def unique_code(queryset, text, fallback):
    """
    A slug of ``text`` (``fallback`` when it has no Latin letters or digits) that no row of
    ``queryset`` uses, numbered ``-2``, ``-3``... on a clash; at most 50 characters.
    """
    base = slugify(text)[:50].strip("-") or fallback
    code, number = base, 1
    while queryset.filter(code=code).exists():
        number += 1
        suffix = f"-{number}"
        code = f"{base[:50 - len(suffix)]}{suffix}"
    return code


class Attribute(models.Model):
    """
    A shop-wide choice customers make, e.g. "Size", "Colour" or "Storage". Defined once; each
    product picks the attributes it uses (ProductAttribute). Use separate attributes for different
    value sets ("Clothing size", "Shoe size"); customers see the name.
    """

    name = models.CharField(max_length=50, unique=True)
    code = models.SlugField(max_length=50, unique=True, blank=True, help_text=CODE_HELP)
    sort_order = models.IntegerField(default=0, help_text=_("Order of attributes on every product (Size before Colour)."))

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Filters lower-case the codes they're given, so a code is stored lower-case to be matchable.
        self.code = (self.code or "").lower()
        if not self.code:
            self.code = unique_code(Attribute.objects.exclude(pk=self.pk), self.name, "attribute")
        super().save(*args, **kwargs)
