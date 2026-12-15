from django.db import migrations, models
from django.utils.text import slugify

CODE_HELP = ("Used in filter links (e.g. ?options=size:m). Filled from the name when left blank; "
             "changing it breaks links shoppers have saved.")


def _unique(taken, text, fallback):
    base = slugify(text)[:50].strip("-") or fallback
    code, number = base, 1
    while code in taken:
        number += 1
        suffix = f"-{number}"
        code = f"{base[:50 - len(suffix)]}{suffix}"
    taken.add(code)
    return code


def fill_codes(apps, schema_editor):
    Attribute = apps.get_model("products", "Attribute")
    AttributeValue = apps.get_model("products", "AttributeValue")
    taken = set()
    for attribute in Attribute.objects.order_by("id"):
        attribute.code = _unique(taken, attribute.name, "attribute")
        attribute.save(update_fields=["code"])
        value_codes = set()
        for value in AttributeValue.objects.filter(attribute=attribute).order_by("id"):
            value.code = _unique(value_codes, value.value, "value")
            value.save(update_fields=["code"])


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0007_remove_product_stock"),
    ]

    operations = [
        migrations.AddField(
            model_name="attribute",
            name="code",
            field=models.SlugField(blank=True, db_index=False, max_length=50, null=True),
        ),
        migrations.AddField(
            model_name="attributevalue",
            name="code",
            field=models.SlugField(blank=True, db_index=False, max_length=50, null=True),
        ),
        migrations.RunPython(fill_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="attribute",
            name="code",
            field=models.SlugField(blank=True, help_text=CODE_HELP, max_length=50, unique=True),
        ),
        migrations.AlterField(
            model_name="attributevalue",
            name="code",
            field=models.SlugField(blank=True, help_text=CODE_HELP, max_length=50),
        ),
        migrations.AddConstraint(
            model_name="attributevalue",
            constraint=models.UniqueConstraint(fields=("attribute", "code"), name="attribute_value_code_unique"),
        ),
    ]
