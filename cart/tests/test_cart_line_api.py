'''Phase 4, step 4: one cart line, /api/cart/<id>/ (url name 'cart-detail').

PATCH {"count": n} -> 200 with the line; SETS the count. count < 1 -> 400 (use DELETE);
                      over the stock -> 400 'out_of_stock'; "product" in the body is ignored.
DELETE             -> 204, the line is gone.
Another user's line, a line whose product is now hidden, or an unknown id -> 404
(get_object() only searches the caller's visible lines). PUT and GET -> 405.
Customers only: anonymous 401, admin 403.'''
from decimal import Decimal

import pytest
from django.urls import reverse

from cart.models import CartItem
from catalog.models import Product


def line_url(item_id):
    return reverse('cart-detail', args=[item_id])


@pytest.fixture
def product(make_product):
    return make_product(price=Decimal('200.00'), discount=Decimal('10'), quantity=10)


@pytest.fixture
def item(customer_user, product):
    return CartItem.objects.create(user=customer_user, product=product, count=2)


@pytest.fixture
def others_item(django_user_model, make_product):
    other = django_user_model.objects.create_user(username='other', email='other@example.com',
                                                  password='pass12345')
    return CartItem.objects.create(user=other, product=make_product(name='Theirs'), count=4)


# ---------- who may call it ----------

def test_anonymous_patch_gets_401(api_client):
    assert api_client.patch(line_url(1), {'count': 3}).status_code == 401


def test_anonymous_delete_gets_401(api_client):
    assert api_client.delete(line_url(1)).status_code == 401


@pytest.mark.django_db
def test_admin_gets_403(admin_api_client, item):
    assert admin_api_client.patch(line_url(item.id), {'count': 3}).status_code == 403
    assert admin_api_client.delete(line_url(item.id)).status_code == 403
    assert CartItem.objects.get(pk=item.pk).count == 2


# ---------- PATCH: change the count ----------

@pytest.mark.django_db
def test_patch_sets_the_count_and_returns_the_line(customer_client, item, product):
    response = customer_client.patch(line_url(item.id), {'count': 5})

    assert response.status_code == 200
    assert response.data == {
        'id': item.id,
        'product': product.id,
        'product_name': 'iPhone',
        'count': 5,
        'unit_price': '180.00',
        'line_total': '900.00',     # recomputed for the NEW count
    }
    item.refresh_from_db()
    assert item.count == 5


@pytest.mark.django_db
def test_patch_twice_with_the_same_count_is_harmless(customer_client, item):
    # Idempotent: a double-click or a retry can't add twice (unlike POST /api/cart/)
    customer_client.patch(line_url(item.id), {'count': 3})
    response = customer_client.patch(line_url(item.id), {'count': 3})

    assert response.data['count'] == 3


@pytest.mark.django_db
def test_patch_over_the_stock_is_400_and_unchanged(customer_client, item):
    response = customer_client.patch(line_url(item.id), {'count': 11})

    assert response.status_code == 400
    assert response.data['count'][0].code == 'out_of_stock'
    item.refresh_from_db()
    assert item.count == 2


@pytest.mark.django_db
@pytest.mark.parametrize('count', [0, -1, 'abc'])
def test_patch_bad_count_is_400_and_unchanged(customer_client, item, count):
    response = customer_client.patch(line_url(item.id), {'count': count})

    assert response.status_code == 400
    assert 'count' in response.data
    item.refresh_from_db()
    assert item.count == 2


@pytest.mark.django_db
def test_patch_without_count_is_400(customer_client, item):
    response = customer_client.patch(line_url(item.id), {})

    assert response.status_code == 400
    assert response.data['count'][0].code == 'required'


@pytest.mark.django_db
def test_patch_cannot_move_the_line_to_another_product(customer_client, item, product, make_product):
    other_product = make_product(name='Galaxy')

    response = customer_client.patch(line_url(item.id), {'count': 3, 'product': other_product.id})

    assert response.status_code == 200
    item.refresh_from_db()
    assert item.product == product


@pytest.mark.django_db
def test_patch_another_users_line_is_404_and_unchanged(customer_client, others_item):
    # 404, not 403: the caller isn't even told that this id exists
    response = customer_client.patch(line_url(others_item.id), {'count': 1})

    assert response.status_code == 404
    others_item.refresh_from_db()
    assert others_item.count == 4


@pytest.mark.django_db
def test_patch_a_line_whose_product_is_now_hidden_is_404(customer_client, item, product):
    product.status = Product.Status.INACTIVE
    product.save()

    response = customer_client.patch(line_url(item.id), {'count': 1})

    assert response.status_code == 404


@pytest.mark.django_db
def test_patch_unknown_id_is_404(customer_client):
    assert customer_client.patch(line_url(999999), {'count': 1}).status_code == 404


@pytest.mark.django_db
def test_put_is_405(customer_client, item):
    assert customer_client.put(line_url(item.id), {'count': 3}).status_code == 405


@pytest.mark.django_db
def test_get_one_line_is_405(customer_client, item):
    # the cart is read as a whole: GET /api/cart/
    assert customer_client.get(line_url(item.id)).status_code == 405


# ---------- DELETE: remove the line ----------

@pytest.mark.django_db
def test_delete_removes_only_that_line(customer_client, customer_user, item, make_product):
    keep = CartItem.objects.create(user=customer_user, product=make_product(name='Galaxy'))

    response = customer_client.delete(line_url(item.id))

    assert response.status_code == 204
    assert list(CartItem.objects.all()) == [keep]


@pytest.mark.django_db
def test_delete_another_users_line_is_404_and_it_stays(customer_client, others_item):
    response = customer_client.delete(line_url(others_item.id))

    assert response.status_code == 404
    assert CartItem.objects.filter(pk=others_item.pk).exists()


@pytest.mark.django_db
def test_deleted_line_is_gone_from_get(customer_client, item):
    customer_client.delete(line_url(item.id))

    response = customer_client.get(reverse('cart-list'))

    assert response.data == {'items': [], 'total': '0.00'}
