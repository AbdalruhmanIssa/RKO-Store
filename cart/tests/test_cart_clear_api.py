'''Phase 4, step 5: DELETE /api/cart/clear/ (url name 'cart-clear') empties the caller's cart.

An @action(detail=False): a URL on the collection (/api/cart/clear/), not on one line.
Deletes ALL the caller's lines, including lines of products that are now hidden (the customer
can't see or remove those one by one). 204 even if the cart was already empty.
Customers only: anonymous 401, admin 403. Other users' carts are never touched.'''
import pytest
from django.urls import reverse

from cart.models import CartItem
from cart.services import clear_cart
from catalog.models import Product


@pytest.fixture
def clear_url():
    return reverse('cart-clear')


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(username='other', email='other@example.com',
                                                 password='pass12345')


# ---------- the service ----------

@pytest.mark.django_db
def test_clear_cart_deletes_every_line_of_the_user_and_returns_how_many(customer_user, make_product):
    CartItem.objects.create(user=customer_user, product=make_product(name='A'))
    CartItem.objects.create(user=customer_user, product=make_product(name='B'))

    assert clear_cart(customer_user) == 2
    assert not CartItem.objects.exists()


@pytest.mark.django_db
def test_clear_cart_leaves_other_users_alone(customer_user, other_user, make_product):
    product = make_product()
    CartItem.objects.create(user=customer_user, product=product)
    theirs = CartItem.objects.create(user=other_user, product=product)

    clear_cart(customer_user)

    assert list(CartItem.objects.all()) == [theirs]


@pytest.mark.django_db
def test_clear_cart_on_an_empty_cart_returns_0(customer_user):
    assert clear_cart(customer_user) == 0


# ---------- the endpoint ----------

def test_url_is_api_cart_clear():
    assert reverse('cart-clear') == '/api/cart/clear/'


def test_anonymous_gets_401(api_client, clear_url):
    assert api_client.delete(clear_url).status_code == 401


@pytest.mark.django_db
def test_admin_gets_403(admin_api_client, admin_role_user, make_product, clear_url):
    CartItem.objects.create(user=admin_role_user, product=make_product())

    assert admin_api_client.delete(clear_url).status_code == 403
    assert CartItem.objects.count() == 1


@pytest.mark.django_db
def test_clear_returns_204_and_empties_the_cart(customer_client, customer_user, make_product, clear_url):
    CartItem.objects.create(user=customer_user, product=make_product(name='A'), count=2)
    CartItem.objects.create(user=customer_user, product=make_product(name='B'))

    response = customer_client.delete(clear_url)

    assert response.status_code == 204
    assert customer_client.get(reverse('cart-list')).data == {'items': [], 'total': '0.00'}


@pytest.mark.django_db
def test_clear_also_deletes_lines_of_hidden_products(customer_client, customer_user, make_product, clear_url):
    CartItem.objects.create(user=customer_user, product=make_product(name='Off', status=Product.Status.INACTIVE))

    customer_client.delete(clear_url)

    assert not CartItem.objects.filter(user=customer_user).exists()


@pytest.mark.django_db
def test_clear_never_touches_other_users_carts(customer_client, other_user, make_product, clear_url):
    theirs = CartItem.objects.create(user=other_user, product=make_product())

    customer_client.delete(clear_url)

    assert list(CartItem.objects.all()) == [theirs]


@pytest.mark.django_db
def test_clearing_an_empty_cart_is_still_204(customer_client, clear_url):
    assert customer_client.delete(clear_url).status_code == 204


@pytest.mark.django_db
@pytest.mark.parametrize('method', ['get', 'post', 'patch'])
def test_only_delete_is_allowed(customer_client, clear_url, method):
    assert getattr(customer_client, method)(clear_url).status_code == 405
