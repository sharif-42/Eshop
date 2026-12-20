from rest_framework import serializers

from promotions.models import Promotion
from rest_utils.fields import image_url


class PromotionSerializer(serializers.ModelSerializer):
    """The storefront hero: ``link`` names the catalog or product to open; ``image`` is ``{url, alt}`` or null."""

    link = serializers.SerializerMethodField()
    image = serializers.SerializerMethodField()

    class Meta:
        model = Promotion
        fields = ['title', 'text', 'button_label', 'link', 'image']

    def get_link(self, promotion):
        return {"type": promotion.link_type, "code": promotion.target.code}

    def get_image(self, promotion):
        if not promotion.image:
            return None
        return {"url": image_url(promotion.image, self.context.get("request")), "alt": promotion.image_alt}
