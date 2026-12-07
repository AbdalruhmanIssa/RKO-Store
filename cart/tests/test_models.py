import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from cart.models import CartItem


# make_product, customer_user and admin_role_user come from the root conftest.py
@pytest.fixture
def product(make_product):
    return make_product()


def test_count_defaults_to_1(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product)

    assert item.count == 1


def test_str_shows_count_and_product(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product, count=2)

    assert str(item) == '2 x iPhone'


# --- the unique (user, product) pair: one line per product per user ---

def test_same_user_and_product_twice_is_rejected_by_the_database(customer_user, product):
    CartItem.objects.create(user=customer_user, product=product)

    # IntegrityError = the database refused the INSERT (= DbUpdateException in EF Core)
    with pytest.raises(IntegrityError):
        CartItem.objects.create(user=customer_user, product=product)


def test_two_users_can_have_the_same_product(customer_user, admin_role_user, product):
    CartItem.objects.create(user=customer_user, product=product)
    CartItem.objects.create(user=admin_role_user, product=product)

    assert CartItem.objects.filter(product=product).count() == 2


def test_one_user_can_have_several_products(customer_user, make_product):
    CartItem.objects.create(user=customer_user, product=make_product(name='iPhone'))
    CartItem.objects.create(user=customer_user, product=make_product(name='Galaxy'))

    assert CartItem.objects.filter(user=customer_user).count() == 2


# --- count must be at least 1 ---

def test_count_0_is_rejected_by_the_database(customer_user, product):
    # PositiveIntegerField alone allows 0, so this proves the CheckConstraint
    with pytest.raises(IntegrityError):
        CartItem.objects.create(user=customer_user, product=product, count=0)


def test_count_0_fails_validation_on_the_count_field(customer_user, product):
    item = CartItem(user=customer_user, product=product, count=0)

    # full_clean() runs field validators + constraints in Python, no INSERT.
    # .create() never calls it; ModelSerializer and the admin use the same validators.
    with pytest.raises(ValidationError) as exc:
        item.full_clean()

    # 'count' as the key = the error comes from the field's own validator
    # (a CheckConstraint error has no field, it lands under '__all__')
    assert 'count' in exc.value.message_dict


# --- relations: reverse names and on_delete ---

def test_reverse_names_are_cart_items(customer_user, product):
    item = CartItem.objects.create(user=customer_user, product=product)

    assert list(customer_user.cart_items.all()) == [item]
    assert list(product.cart_items.all()) == [item]


def test_deleting_a_product_removes_it_from_every_cart(customer_user, admin_role_user, product):
    CartItem.objects.create(user=customer_user, product=product)
    CartItem.objects.create(user=admin_role_user, product=product)

    product.delete()

    assert not CartItem.objects.exists()


def test_deleting_a_user_deletes_their_cart(customer_user, admin_role_user, product):
    CartItem.objects.create(user=customer_user, product=product)
    CartItem.objects.create(user=admin_role_user, product=product)

    customer_user.delete()

    assert list(CartItem.objects.values_list('user', flat=True)) == [admin_role_user.id]


def test_lines_come_back_oldest_first(customer_user, make_product):
    first = CartItem.objects.create(user=customer_user, product=make_product(name='Zeta'))
    second = CartItem.objects.create(user=customer_user, product=make_product(name='Alpha'))
    # Postgres writes an updated row as a NEW copy at the end of the table, so without
    # ORDER BY it would now return [second, first]. Only Meta.ordering keeps the order.
    CartItem.objects.filter(pk=first.pk).update(count=2)
    first.refresh_from_db()

    # Meta.ordering = ['id'] (insertion order), NOT the product's name order
    assert list(CartItem.objects.all()) == [first, second]
