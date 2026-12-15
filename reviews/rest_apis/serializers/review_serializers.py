from rest_framework import serializers

from reviews.models import Review
from reviews.models.review import BODY_MAX_LENGTH, TITLE_MAX_LENGTH


def author_name(user):
    """How a reviewer is shown: "Rahim K." (first name and last initial) or "Customer". Never contact details."""
    first, last = user.first_name.strip(), user.last_name.strip()
    if not first:
        return "Customer"
    return f"{first} {last[0].upper()}." if last else first


class ReviewInputSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(required=False, allow_blank=True, max_length=TITLE_MAX_LENGTH, default="")
    body = serializers.CharField(required=False, allow_blank=True, max_length=BODY_MAX_LENGTH, default="")


class ReviewSerializer(serializers.ModelSerializer):
    """A review as anyone sees it."""
    author = serializers.SerializerMethodField(help_text='"Rahim K." or "Customer".')
    edited = serializers.SerializerMethodField(help_text="Changed by its author after posting.")

    class Meta:
        model = Review
        fields = ["id", "rating", "title", "body", "author", "created_at", "edited"]

    def get_author(self, obj):
        return author_name(obj.user)

    def get_edited(self, obj):
        return obj.edited_at is not None


class MyReviewSerializer(ReviewSerializer):
    """The user's own review, with whether staff hid it (the reason stays internal)."""

    class Meta(ReviewSerializer.Meta):
        fields = ReviewSerializer.Meta.fields + ["is_hidden"]
