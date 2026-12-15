'''Phase 6: the review endpoints, nested under a product.

GET  /api/products/<id>/reviews/   anyone; newest first, paginated     (url name 'product-reviews')
POST /api/products/<id>/reviews/   customers only (anonymous 401, admin 403) {rate, comment?}
A product customers can't see (inactive, or its category is) is a 404 for both.
The product endpoints now also return `rate` and `reviews_count`.'''
from decimal import Decimal

import pytest
from django.urls import reverse

from catalog.models import Product
from orders.models import Order
from reviews.models import Review


def reviews_url(product):
    return reverse('product-reviews', args=[product.pk])


@pytest.fixture
def product(make_product):
    return make_product()


# customer_user received the product, so customer_client may review it
@pytest.fixture
def delivered(product, make_order):
    return make_order(lines=[(product, 1)], status=Order.Status.DELIVERED)


@pytest.fixture
def make_review(django_user_model):
    def _make_review(product, rate=5, comment='', name='reviewer', full_name=''):
        user = django_user_model.objects.create_user(username=name, email=f'{name}@example.com',
                                                     password='pass12345', full_name=full_name)
        return Review.objects.create(user=user, product=product, rate=rate, comment=comment)

    return _make_review


def test_url_name():
    assert reverse('product-reviews', args=[5]) == '/api/products/5/reviews/'


# ---------- who ----------

@pytest.mark.django_db
def test_anonymous_can_list(api_client, product):
    assert api_client.get(reviews_url(product)).status_code == 200


@pytest.mark.django_db
def test_anonymous_cannot_post(api_client, product):
    assert api_client.post(reviews_url(product), {'rate': 5}).status_code == 401


@pytest.mark.django_db
def test_admin_cannot_post(admin_api_client, product):
    assert admin_api_client.post(reviews_url(product), {'rate': 5}).status_code == 403


# ---------- list ----------

@pytest.mark.django_db
def test_list_shows_the_products_reviews_newest_first(api_client, product, make_product, make_review):
    older = make_review(product, rate=4, comment='Fine', name='ali', full_name='Ali Ahmad')
    newer = make_review(product, rate=2, name='sara')
    make_review(make_product(name='Galaxy'), name='omar')          # another product's review

    response = api_client.get(reviews_url(product))

    assert response.data['count'] == 2
    assert [r['id'] for r in response.data['results']] == [newer.pk, older.pk]
    assert response.data['results'][1] == {
        'id': older.pk, 'user_name': 'Ali Ahmad', 'rate': 4, 'comment': 'Fine',
        'created_at': response.data['results'][1]['created_at'],
    }


# No full name in the profile: show the username. Never the email (this list is public).
@pytest.mark.django_db
def test_user_name_falls_back_to_the_username(api_client, product, make_review):
    make_review(product, name='sara')

    result = api_client.get(reviews_url(product)).data['results'][0]

    assert result['user_name'] == 'sara'
    assert 'sara@example.com' not in str(result)


@pytest.mark.django_db
def test_list_is_paginated(api_client, product, make_review):
    for i in range(3):
        make_review(product, name=f'user{i}')

    response = api_client.get(reviews_url(product), {'page_size': 2})

    assert response.data['count'] == 3
    assert len(response.data['results']) == 2
    assert response.data['next'] is not None


# product + COUNT + reviews joined with their users: 3, however many reviews there are
@pytest.mark.django_db
def test_list_query_count_is_fixed(api_client, product, make_review, django_assert_num_queries):
    for i in range(5):
        make_review(product, name=f'user{i}')

    with django_assert_num_queries(3):
        api_client.get(reviews_url(product))


@pytest.mark.django_db
def test_unknown_product_is_404(api_client):
    assert api_client.get('/api/products/999999/reviews/').status_code == 404


@pytest.mark.django_db
def test_a_hidden_product_is_404(api_client, customer_client, product, delivered):
    product.status = Product.Status.INACTIVE
    product.save()

    assert api_client.get(reviews_url(product)).status_code == 404
    assert customer_client.post(reviews_url(product), {'rate': 5}).status_code == 404


# ---------- post ----------

@pytest.mark.django_db
def test_a_delivered_buyer_posts_a_review(customer_client, customer_user, product, delivered):
    customer_user.full_name = 'Abdulrahman'
    customer_user.save()

    response = customer_client.post(reviews_url(product), {'rate': 4, 'comment': 'Solid'})

    assert response.status_code == 201
    review = Review.objects.get()
    assert response.data == {'id': review.pk, 'user_name': 'Abdulrahman', 'rate': 4, 'comment': 'Solid',
                              'created_at': response.data['created_at']}
    assert (review.user, review.product) == (customer_user, product)


@pytest.mark.django_db
def test_posting_updates_the_products_rate(customer_client, api_client, product, delivered, make_review):
    make_review(product, rate=2, name='other')        # made straight in the DB: rate not updated yet

    customer_client.post(reviews_url(product), {'rate': 5})

    detail = api_client.get(reverse('product-detail', args=[product.pk])).data
    assert detail['rate'] == '3.50'
    assert detail['reviews_count'] == 2


@pytest.mark.django_db
def test_never_bought_it_gets_400(customer_client, product):
    response = customer_client.post(reviews_url(product), {'rate': 5})

    assert response.status_code == 400
    assert response.data['product'][0].code == 'not_delivered'
    assert not Review.objects.exists()


@pytest.mark.django_db
def test_second_review_gets_400(customer_client, product, delivered):
    customer_client.post(reviews_url(product), {'rate': 5})

    response = customer_client.post(reviews_url(product), {'rate': 1})

    assert response.status_code == 400
    assert response.data['product'][0].code == 'already_reviewed'


# The shape of the input is the serializer's job: checked before the service runs.
@pytest.mark.django_db
@pytest.mark.parametrize('body', [{}, {'rate': 0}, {'rate': 6}, {'rate': 'five'}, {'rate': 4.5},
                                  {'rate': 5, 'comment': 'x' * 2001}])
def test_bad_input_gets_400(customer_client, product, delivered, body):
    response = customer_client.post(reviews_url(product), body)

    assert response.status_code == 400
    assert not Review.objects.exists()


# The product comes from the URL, never from the body
@pytest.mark.django_db
def test_a_product_in_the_body_is_ignored(customer_client, product, delivered, make_product):
    other = make_product(name='Galaxy')

    customer_client.post(reviews_url(product), {'rate': 5, 'product': other.pk})

    assert Review.objects.get().product == product


# ---------- the product endpoints show the rate ----------

@pytest.mark.django_db
def test_products_show_rate_and_reviews_count(api_client, admin_api_client, product):
    Product.objects.filter(pk=product.pk).update(rate=Decimal('4.25'), reviews_count=4)

    customer_view = api_client.get(reverse('product-detail', args=[product.pk])).data
    admin_view = admin_api_client.get(reverse('admin-product-detail', args=[product.pk])).data

    for data in (customer_view, admin_view):
        assert (data['rate'], data['reviews_count']) == ('4.25', 4)


# Only the review service sets them: the admin's product form can't
@pytest.mark.django_db
def test_admin_cannot_write_the_rate(admin_api_client, product):
    admin_api_client.patch(reverse('admin-product-detail', args=[product.pk]),
                           {'rate': '5.00', 'reviews_count': 100})

    product.refresh_from_db()
    assert (product.rate, product.reviews_count) == (Decimal('0'), 0)


@pytest.mark.django_db
def test_products_can_be_ordered_by_rate(api_client, make_product):
    low = make_product(name='Low', rate=Decimal('2.00'))
    high = make_product(name='High', rate=Decimal('4.80'))

    results = api_client.get('/api/products/', {'ordering': '-rate'}).data['results']

    assert [p['id'] for p in results] == [high.pk, low.pk]
