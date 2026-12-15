from itertools import count

import pytest
from django.contrib.admin.sites import site
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from orders.constants import OrderStatus
from reviews.models import Review
from reviews.services import ReviewService

pytestmark = pytest.mark.django_db

PRODUCT_LIST_URL = reverse("api/v1/:products:product-list")


def reviews_url(code):
    return reverse("api/v1/:reviews:product-reviews", kwargs={"code": code})


def my_review_url(code):
    return reverse("api/v1/:reviews:my-product-review", kwargs={"code": code})


def detail(code, user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client.get(reverse("api/v1/:products:product-details", kwargs={"code": code})).data


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


_phones = count(1)


def make_reviews(product, ratings, django_user_model, **fields):
    """One review per rating, each from a new customer."""
    for rating in ratings:
        reviewer = django_user_model.objects.create_user(phone_number=f"0181{next(_phones):07d}", password="x")
        Review.objects.create(user=reviewer, product=product, rating=rating, **fields)


def test_buyer_creates_then_updates_one_review_shown_without_contact_details(user, product_factory, buy):
    product = product_factory.create(code="kettle")
    buy(user, product)
    client = client_for(user)

    created = client.put(my_review_url("kettle"), {"rating": 4, "title": "  Good  ", "body": "Boils fast"}, format="json")
    updated = client.put(my_review_url("kettle"), {"rating": 5}, format="json")

    assert (created.status_code, updated.status_code) == (status.HTTP_201_CREATED, status.HTTP_200_OK)
    assert created.data["title"] == "Good" and created.data["edited"] is False
    listed = APIClient().get(reviews_url("kettle")).data["results"]
    assert len(listed) == 1
    assert {k: listed[0][k] for k in ("rating", "title", "body", "author", "edited")} == {
        "rating": 5, "title": "", "body": "", "author": "Rahim K.", "edited": True,
    }
    assert "01711000031" not in str(listed) and "rahim@example.com" not in str(listed)


@pytest.mark.parametrize("bought_status", [None, OrderStatus.PENDING, OrderStatus.SHIPPED, OrderStatus.CANCELLED])
def test_only_customers_with_a_delivered_order_may_review(user, product_factory, buy, bought_status):
    product = product_factory.create(code="kettle")
    if bought_status:
        buy(user, product, bought_status)

    response = client_for(user).put(my_review_url("kettle"), {"rating": 5}, format="json")

    assert (response.status_code, response.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "REVIEW_NOT_ALLOWED")
    assert not Review.objects.exists()


@pytest.mark.parametrize("payload", [{"rating": 0}, {"rating": 6}, {}, {"rating": 3, "body": "x" * 2001}])
def test_invalid_reviews_are_refused(user, product_factory, buy, payload):
    buy(user, product_factory.create(code="kettle"))

    response = client_for(user).put(my_review_url("kettle"), payload, format="json")

    assert (response.status_code, response.data["error_code"]) == (status.HTTP_400_BAD_REQUEST, "INVALID_INPUT")


def test_ratings_count_visible_reviews_only(product_factory, django_user_model):
    product = product_factory.create(code="kettle")
    make_reviews(product, [5, 4, 4], django_user_model)
    hidden = Review.objects.create(
        user=django_user_model.objects.create_user(phone_number="01719999999", password="x"),
        product=product, rating=1, is_hidden=True,
    )

    data = detail("kettle")
    listed = APIClient().get(PRODUCT_LIST_URL).data["results"][0]

    assert (data["average_rating"], data["review_count"]) == (4.3, 3)
    assert data["rating_breakdown"] == {"5": 1, "4": 2, "3": 0, "2": 0, "1": 0}
    assert (listed["average_rating"], listed["review_count"]) == (4.3, 3)
    assert [r["rating"] for r in APIClient().get(reviews_url("kettle")).data["results"]] == [4, 4, 5]
    assert hidden.pk not in [r["id"] for r in APIClient().get(reviews_url("kettle")).data["results"]]


def test_unrated_product_has_null_average(product_factory):
    product_factory.create(code="new")

    assert (detail("new")["average_rating"], detail("new")["review_count"]) == (None, 0)
    assert APIClient().get(PRODUCT_LIST_URL).data["results"][0]["average_rating"] is None


def test_top_rated_ordering_puts_unrated_products_last(product_factory, django_user_model):
    # Highest average first; at 4.5 apiece, more reviews first.
    for code, ratings in [("unrated", []), ("ok", [3]), ("good", [5, 4]), ("good-many", [5, 4, 5, 4]), ("best", [5])]:
        make_reviews(product_factory.create(code=code), ratings, django_user_model)

    codes = [p["code"] for p in APIClient().get(PRODUCT_LIST_URL, {"ordering": "rating"}).data["results"]]

    assert codes == ["best", "good-many", "good", "ok", "unrated"]


def test_hidden_review_stays_hidden_when_edited_and_its_author_sees_why_not(user, product_factory, buy):
    product = product_factory.create(code="kettle")
    buy(user, product)
    assert detail("kettle", user)["can_review"] is True
    review, _ = ReviewService().save_review(user, product, rating=1, body="rude words")
    ReviewService().set_hidden(Review.objects.filter(pk=review.pk), True, "abusive")

    client_for(user).put(my_review_url("kettle"), {"rating": 2, "body": "still rude"}, format="json")

    mine = detail("kettle", user)
    assert mine["my_review"]["is_hidden"] is True and "hidden_reason" not in mine["my_review"]
    assert mine["can_review"] is False and mine["review_count"] == 0
    assert APIClient().get(reviews_url("kettle")).data["count"] == 0
    assert client_for(user).delete(my_review_url("kettle")).status_code == status.HTTP_204_NO_CONTENT
    assert not Review.objects.exists()


def test_guest_detail_has_no_personal_review_state(product_factory):
    product_factory.create(code="kettle")

    data = detail("kettle")

    assert (data["my_review"], data["can_review"], data["in_wishlist"]) == (None, False, False)


def test_admin_hide_action_stores_the_reason(user, product_factory, rf, django_user_model):
    product = product_factory.create(code="kettle")
    review = Review.objects.create(user=user, product=product, rating=1)
    request = rf.post("/", {"reason": "spam"})
    request.user = django_user_model.objects.create_superuser(phone_number="01719000000", password="x")
    request._messages = type("M", (), {"add": lambda *a, **k: None})()
    model_admin = site._registry[Review]

    model_admin.hide_reviews(request, Review.objects.filter(pk=review.pk))

    review.refresh_from_db()
    assert (review.is_hidden, review.hidden_reason) == (True, "spam")
