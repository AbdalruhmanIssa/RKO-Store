'''Phase 6: the Django admin's review page is moderation only, and its deletes recalculate the rate.'''
from decimal import Decimal

import pytest
from django.contrib.admin.sites import site
from django.test import RequestFactory

from orders.models import Order
from reviews import services
from reviews.models import Review


@pytest.fixture
def review_admin():
    return site._registry[Review]


@pytest.fixture
def request_(admin_role_user):
    request = RequestFactory().get('/admin/')
    request.user = admin_role_user
    return request


@pytest.fixture
def reviews(customer_user, django_user_model, make_product, make_order):
    product = make_product()
    other = django_user_model.objects.create_user(username='other', email='other@example.com', password='pass12345')
    for user in (customer_user, other):
        make_order(lines=[(product, 1)], user=user, status=Order.Status.DELIVERED)
    return product, services.add_review(customer_user, product, rate=2), services.add_review(other, product, rate=5)


@pytest.mark.django_db
def test_no_add_or_change(review_admin, request_):
    assert review_admin.has_add_permission(request_) is False
    assert review_admin.has_change_permission(request_) is False


@pytest.mark.django_db
def test_delete_one_recalculates(review_admin, request_, reviews):
    product, low, _ = reviews

    review_admin.delete_model(request_, low)

    product.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('5.00'), 1)


@pytest.mark.django_db
def test_delete_selected_recalculates(review_admin, request_, reviews):
    product, *_ = reviews

    review_admin.delete_queryset(request_, Review.objects.all())

    product.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('0.00'), 0)
    assert not Review.objects.exists()
