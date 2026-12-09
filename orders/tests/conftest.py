import pytest

# make_order moved to the root conftest.py: the reports tests need orders too.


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
