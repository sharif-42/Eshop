"""
Give every product its default variant (coded like the product) with the product's stock, and
point existing cart items, stock movements and order lines at it.
"""
from django.db import migrations
from django.db.models import OuterRef, Subquery


def create_default_variants(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    ProductVariant = apps.get_model("products", "ProductVariant")
    ProductVariant.objects.bulk_create([
        ProductVariant(product=product, code=product.code, is_default=True, is_active=True, stock=product.stock)
        for product in Product.objects.exclude(variants__is_default=True)
    ])
    default = Subquery(
        ProductVariant.objects.filter(product=OuterRef("product"), is_default=True).values("pk")[:1]
    )
    for model in (apps.get_model("carts", "CartItem"), apps.get_model("inventory", "StockMovement"),
                  apps.get_model("orders", "OrderItem")):
        model.objects.filter(variant__isnull=True, product__isnull=False).update(variant=default)


def copy_stock_back(apps, schema_editor):
    Product = apps.get_model("products", "Product")
    ProductVariant = apps.get_model("products", "ProductVariant")
    for variant in ProductVariant.objects.filter(is_default=True):
        Product.objects.filter(pk=variant.product_id).update(stock=variant.stock)


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0005_variants"),
        ("carts", "0002_variant"),
        ("inventory", "0002_variant"),
        ("orders", "0005_variant"),
    ]

    operations = [migrations.RunPython(create_default_variants, copy_stock_back)]
