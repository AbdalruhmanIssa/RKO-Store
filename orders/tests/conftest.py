from decimal import Decimal

import pytest

from orders.models import Order, OrderItem


# Factory fixture (same idea as make_product): builds an order straight in the DB, with no
# checkout, for tests that need an order to already exist (models, lists, status changes).
#   make_order()                                   -> customer_user's order, 1 line of a new product
#   make_order(user=other, status='shipped')       -> any Order field can be overridden
#   make_order(lines=[(product, 2), (other, 1)])   -> (product, count) pairs; price = final_price
@pytest.fixture
def make_order(customer_user, make_product):
    def _make_order(lines=None, **overrides):
        if lines is None:
            lines = [(make_product(), 1)]
        fields = {
            'user': customer_user,
            'total': sum((product.final_price * count for product, count in lines), Decimal('0.00')),
            'city': 'Amman',
            'street': 'Rainbow St 5',
        }
        fields.update(overrides)
        order = Order.objects.create(**fields)
        for product, count in lines:
            OrderItem.objects.create(order=order, product=product, product_name=product.name,
                                     price=product.final_price, count=count)
        return order

    return _make_order


# customer_user with an address: checkout copies city + street, and refuses a blank one.
# Same Python object as customer_user, so customer_client (logged in as customer_user)
# sees the address too.
@pytest.fixture
def shopper(customer_user):
    customer_user.city = 'Amman'
    customer_user.street = 'Rainbow St 5'
    customer_user.save(update_fields=['city', 'street'])
    return customer_user


@pytest.fixture
def other_user(django_user_model):
    return django_user_model.objects.create_user(username='other', email='other@example.com',
                                                 password='pass12345', city='Irbid', street='University St 1')
