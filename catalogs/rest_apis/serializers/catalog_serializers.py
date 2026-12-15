from rest_framework import serializers

from catalogs.models import Catalog


class CatalogSerializer(serializers.ModelSerializer):
    class Meta:
        model = Catalog
        fields = [
            'code',
            'name',
            'description',
            'sort_order',
        ]
