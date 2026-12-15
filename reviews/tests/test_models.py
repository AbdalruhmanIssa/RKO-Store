'''Phase 6: the Review model's database rules (one per customer per product, rate 1-5).'''
from decimal import Decimal

import pytest
from django.db import IntegrityError

from reviews.models import Review


@pytest.mark.django_db
def test_a_new_product_has_no_rate_yet(make_product):
    product = make_product()
    assert product.rate == Decimal('0')
    assert product.reviews_count == 0


@pytest.mark.django_db
def test_one_review_per_user_per_product(customer_user, make_product):
    product = make_product()
    Review.objects.create(user=customer_user, product=product, rate=5)
    with pytest.raises(IntegrityError):
        Review.objects.create(user=customer_user, product=product, rate=4)


@pytest.mark.django_db
@pytest.mark.parametrize('rate', [0, 6])
def test_the_database_refuses_a_rate_outside_1_to_5(customer_user, make_product, rate):
    with pytest.raises(IntegrityError):
        Review.objects.create(user=customer_user, product=make_product(), rate=rate)


@pytest.mark.django_db
def test_reviews_are_listed_newest_first(customer_user, admin_role_user, make_product):
    product = make_product()
    first = Review.objects.create(user=customer_user, product=product, rate=5)
    second = Review.objects.create(user=admin_role_user, product=product, rate=3)
    assert list(product.reviews.all()) == [second, first]


@pytest.mark.django_db
def test_str(customer_user, make_product):
    product = make_product()
    review = Review.objects.create(user=customer_user, product=product, rate=4)
    assert str(review) == f'4/5 for {product.pk} by {customer_user.pk}'
