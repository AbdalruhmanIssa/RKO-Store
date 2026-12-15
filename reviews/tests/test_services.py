'''Phase 6: reviews/services.py, the business rules (= AY Shop's ReviewService).

add_review(user, product, rate, comment)
  - 400 not_delivered    unless the user has a DELIVERED order with this product
  - 400 already_reviewed on the second review of the same product
  - then recalculates product.rate (average, 2 decimals) and product.reviews_count
delete_review(review)   (used by the Django admin) recalculates the same way'''
from decimal import Decimal

import pytest
from rest_framework.exceptions import ValidationError

from orders.models import Order
from reviews import services
from reviews.models import Review


@pytest.fixture
def product(make_product):
    return make_product()


# A customer who received the product (their order with it is Delivered).
@pytest.fixture
def buyer(customer_user, product, make_order):
    make_order(lines=[(product, 1)], status=Order.Status.DELIVERED)
    return customer_user


# Another customer who also received it, for the average tests.
@pytest.fixture
def make_buyer(django_user_model, product, make_order):
    def _make_buyer(name):
        user = django_user_model.objects.create_user(username=name, email=f'{name}@example.com', password='pass12345')
        make_order(lines=[(product, 1)], user=user, status=Order.Status.DELIVERED)
        return user

    return _make_buyer


def error_code(exc_info):
    # ValidationError({'product': [...]}, code=...) -> {'product': ['code']}
    return exc_info.value.get_codes()['product'][0]


# ---------- who may review ----------

@pytest.mark.django_db
def test_a_delivered_buyer_can_review(buyer, product):
    review = services.add_review(buyer, product, rate=4, comment='Good phone')

    assert review.pk is not None
    assert (review.user, review.product, review.rate, review.comment) == (buyer, product, 4, 'Good phone')


@pytest.mark.django_db
def test_comment_is_optional(buyer, product):
    assert services.add_review(buyer, product, rate=5).comment == ''


@pytest.mark.django_db
def test_never_bought_it_is_refused(customer_user, product):
    with pytest.raises(ValidationError) as exc_info:
        services.add_review(customer_user, product, rate=5)

    assert error_code(exc_info) == 'not_delivered'
    assert not Review.objects.exists()


# Bought it, but it hasn't arrived yet (or the order was canceled): not yet.
@pytest.mark.django_db
@pytest.mark.parametrize('status', [Order.Status.PENDING, Order.Status.APPROVED,
                                    Order.Status.SHIPPED, Order.Status.CANCELED])
def test_an_order_that_is_not_delivered_is_not_enough(customer_user, product, make_order, status):
    make_order(lines=[(product, 1)], status=status)

    with pytest.raises(ValidationError) as exc_info:
        services.add_review(customer_user, product, rate=5)
    assert error_code(exc_info) == 'not_delivered'


@pytest.mark.django_db
def test_a_delivered_order_of_another_product_is_not_enough(customer_user, product, make_product, make_order):
    make_order(lines=[(make_product(name='Galaxy'), 1)], status=Order.Status.DELIVERED)

    with pytest.raises(ValidationError) as exc_info:
        services.add_review(customer_user, product, rate=5)
    assert error_code(exc_info) == 'not_delivered'


@pytest.mark.django_db
def test_someone_elses_delivered_order_is_not_enough(customer_user, product, make_buyer):
    make_buyer('other')

    with pytest.raises(ValidationError) as exc_info:
        services.add_review(customer_user, product, rate=5)
    assert error_code(exc_info) == 'not_delivered'


@pytest.mark.django_db
def test_only_one_review_per_product(buyer, product):
    services.add_review(buyer, product, rate=5)

    with pytest.raises(ValidationError) as exc_info:
        services.add_review(buyer, product, rate=1)

    assert error_code(exc_info) == 'already_reviewed'
    assert Review.objects.count() == 1
    product.refresh_from_db()
    assert product.rate == Decimal('5.00')     # the refused review changed nothing


# Two delivered orders of the same product still allow one review only.
@pytest.mark.django_db
def test_two_delivered_orders_still_allow_one_review(buyer, product, make_order):
    make_order(lines=[(product, 2)], status=Order.Status.DELIVERED)
    services.add_review(buyer, product, rate=5)

    with pytest.raises(ValidationError):
        services.add_review(buyer, product, rate=5)


# ---------- the average ----------

@pytest.mark.django_db
def test_the_first_review_sets_the_rate_and_count(buyer, product):
    services.add_review(buyer, product, rate=4)

    product.refresh_from_db()
    assert product.rate == Decimal('4.00')
    assert product.reviews_count == 1


@pytest.mark.django_db
def test_the_rate_is_the_average_of_all_reviews(buyer, make_buyer, product):
    services.add_review(buyer, product, rate=4)
    services.add_review(make_buyer('second'), product, rate=5)

    product.refresh_from_db()
    assert product.rate == Decimal('4.50')
    assert product.reviews_count == 2


# 14 / 3 = 4.666... -> 4.67 (rounded half up, 2 decimals)
@pytest.mark.django_db
def test_the_average_is_rounded_to_2_decimals(buyer, make_buyer, product):
    services.add_review(buyer, product, rate=4)
    services.add_review(make_buyer('second'), product, rate=5)
    services.add_review(make_buyer('third'), product, rate=5)

    product.refresh_from_db()
    assert product.rate == Decimal('4.67')
    assert product.reviews_count == 3


@pytest.mark.django_db
def test_reviews_of_other_products_do_not_count(buyer, product, make_product, make_order):
    other = make_product(name='Galaxy')
    make_order(lines=[(other, 1)], status=Order.Status.DELIVERED)
    services.add_review(buyer, other, rate=1)

    services.add_review(buyer, product, rate=5)

    product.refresh_from_db()
    other.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('5.00'), 1)
    assert (other.rate, other.reviews_count) == (Decimal('1.00'), 1)


# The rate is a review statistic, not an edit of the product: updated_at stays as it was.
@pytest.mark.django_db
def test_a_review_does_not_touch_the_products_updated_at(buyer, product):
    before = product.updated_at
    services.add_review(buyer, product, rate=5)

    product.refresh_from_db()
    assert product.updated_at == before


# ---------- delete ----------

@pytest.mark.django_db
def test_deleting_a_review_recalculates(buyer, make_buyer, product):
    services.add_review(buyer, product, rate=2)
    review = services.add_review(make_buyer('second'), product, rate=5)

    services.delete_review(review)

    product.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('2.00'), 1)


@pytest.mark.django_db
def test_deleting_the_last_review_resets_the_rate_to_0(buyer, product):
    review = services.add_review(buyer, product, rate=4)

    services.delete_review(review)

    product.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('0.00'), 0)
    assert not Review.objects.exists()


# After a delete, the customer may review the product again.
@pytest.mark.django_db
def test_a_deleted_review_can_be_written_again(buyer, product):
    services.delete_review(services.add_review(buyer, product, rate=1))

    services.add_review(buyer, product, rate=5)

    product.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('5.00'), 1)
