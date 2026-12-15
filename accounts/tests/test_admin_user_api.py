'''Phase 7: user management for admins (= AY Shop's Admin/UsersController).

GET   /api/admin/users/                 admins; paginated; ?role= ?is_active= ?search=   ('admin-user-list')
GET   /api/admin/users/<id>/            admins                                            ('admin-user-detail')
POST  /api/admin/users/<id>/block/      admins, on a user ranked below them               ('admin-user-block')
POST  /api/admin/users/<id>/unblock/    same                                              ('admin-user-unblock')
PATCH /api/admin/users/<id>/role/       SuperAdmin only, {role: customer|admin}           ('admin-user-role')

Ranks: SuperAdmin > Admin > customer. You manage only users below you (never yourself, never an
equal), so an Admin manages customers and a SuperAdmin manages admins and customers.'''
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from accounts.models import User

LIST_URL = '/api/admin/users/'
CUSTOMER, ADMIN, SUPERADMIN = User.Role.CUSTOMER, User.Role.ADMIN, User.Role.SUPERADMIN


def detail_url(user):
    return reverse('admin-user-detail', args=[user.pk])


def block_url(user):
    return reverse('admin-user-block', args=[user.pk])


def unblock_url(user):
    return reverse('admin-user-unblock', args=[user.pk])


def role_url(user):
    return reverse('admin-user-role', args=[user.pk])


@pytest.fixture
def make_user(django_user_model):
    def _make_user(name, role=CUSTOMER, **extra):
        return django_user_model.objects.create_user(username=name, email=f'{name}@example.com',
                                                     password='pass12345', role=role, **extra)

    return _make_user


# A real login: tokens from POST /api/auth/login/, not force_authenticate, so the tests see
# what a real client sees after a block.
def login(email):
    client = APIClient()
    tokens = client.post(reverse('auth-login'), {'email': email, 'password': 'pass12345'}).data
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
    return client, tokens


def test_url_names():
    assert reverse('admin-user-list') == LIST_URL
    assert reverse('admin-user-detail', args=[5]) == '/api/admin/users/5/'
    assert reverse('admin-user-block', args=[5]) == '/api/admin/users/5/block/'
    assert reverse('admin-user-unblock', args=[5]) == '/api/admin/users/5/unblock/'
    assert reverse('admin-user-role', args=[5]) == '/api/admin/users/5/role/'


# ---------- who ----------

ENDPOINTS = [('get', LIST_URL), ('get', '/api/admin/users/1/'), ('post', '/api/admin/users/1/block/'),
             ('post', '/api/admin/users/1/unblock/'), ('patch', '/api/admin/users/1/role/')]


@pytest.mark.django_db
@pytest.mark.parametrize('method, url', ENDPOINTS)
def test_anonymous_gets_401(api_client, method, url):
    assert getattr(api_client, method)(url).status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize('method, url', ENDPOINTS)
def test_customer_gets_403(customer_client, method, url):
    assert getattr(customer_client, method)(url).status_code == 403


# No create, update or delete: users register themselves, and a user with orders can't be deleted
@pytest.mark.django_db
@pytest.mark.parametrize('method, url', [('post', LIST_URL), ('put', '/api/admin/users/1/'),
                                         ('patch', '/api/admin/users/1/'), ('delete', '/api/admin/users/1/')])
def test_no_create_update_or_delete(admin_api_client, method, url):
    assert getattr(admin_api_client, method)(url).status_code == 405


# ---------- list and detail ----------

@pytest.mark.django_db
def test_list_shows_every_user_oldest_first(admin_api_client, admin_role_user, customer_user, superadmin_user):
    response = admin_api_client.get(LIST_URL)

    assert response.status_code == 200
    assert response.data['count'] == 3
    assert [u['id'] for u in response.data['results']] == sorted([admin_role_user.pk, customer_user.pk,
                                                                  superadmin_user.pk])


@pytest.mark.django_db
def test_detail_fields_and_no_password(admin_api_client, make_user):
    user = make_user('ali', full_name='Ali Ahmad', city='Amman', street='Rainbow St 5')

    data = admin_api_client.get(detail_url(user)).data

    assert data == {
        'id': user.pk, 'email': 'ali@example.com', 'username': 'ali', 'full_name': 'Ali Ahmad',
        'city': 'Amman', 'street': 'Rainbow St 5', 'role': 'customer', 'is_active': True,
        'date_joined': data['date_joined'],
    }


# Viewing is not managing: an Admin may look at a SuperAdmin's account
@pytest.mark.django_db
def test_admin_can_view_a_superadmin(admin_api_client, superadmin_user):
    assert admin_api_client.get(detail_url(superadmin_user)).status_code == 200


@pytest.mark.django_db
def test_unknown_user_is_404(admin_api_client):
    assert admin_api_client.get('/api/admin/users/999999/').status_code == 404


@pytest.mark.django_db
def test_filter_by_role(admin_api_client, admin_role_user, make_user):
    make_user('ali')
    make_user('sara')

    response = admin_api_client.get(LIST_URL, {'role': 'admin'})

    assert [u['id'] for u in response.data['results']] == [admin_role_user.pk]


@pytest.mark.django_db
def test_filter_blocked_users(admin_api_client, make_user):
    blocked = make_user('ali', is_active=False)
    make_user('sara')

    response = admin_api_client.get(LIST_URL, {'is_active': 'false'})

    assert [u['id'] for u in response.data['results']] == [blocked.pk]


@pytest.mark.django_db
@pytest.mark.parametrize('term', ['ali@exam', 'ALI', 'Ahmad'])
def test_search_by_email_username_or_full_name(admin_api_client, make_user, term):
    ali = make_user('ali', full_name='Ali Ahmad')
    make_user('sara', full_name='Sara Khaled')

    response = admin_api_client.get(LIST_URL, {'search': term})

    assert [u['id'] for u in response.data['results']] == [ali.pk]


@pytest.mark.django_db
def test_list_is_paginated(admin_api_client, make_user):
    for i in range(3):
        make_user(f'user{i}')

    response = admin_api_client.get(LIST_URL, {'page_size': 2})

    assert response.data['count'] == 4          # 3 + the admin
    assert len(response.data['results']) == 2


@pytest.mark.django_db
def test_list_query_count_is_fixed(admin_api_client, make_user, django_assert_num_queries):
    for i in range(5):
        make_user(f'user{i}')

    # COUNT + the page (force_authenticate needs no user query)
    with django_assert_num_queries(2):
        admin_api_client.get(LIST_URL)


# ---------- block / unblock ----------

@pytest.mark.django_db
def test_admin_blocks_a_customer(admin_api_client, customer_user):
    response = admin_api_client.post(block_url(customer_user))

    assert response.status_code == 200
    assert response.data['is_active'] is False
    customer_user.refresh_from_db()
    assert customer_user.is_active is False


@pytest.mark.django_db
def test_admin_unblocks_a_customer(admin_api_client, customer_user):
    admin_api_client.post(block_url(customer_user))

    response = admin_api_client.post(unblock_url(customer_user))

    assert response.status_code == 200
    assert response.data['is_active'] is True
    customer_user.refresh_from_db()
    assert customer_user.is_active is True


@pytest.mark.django_db
@pytest.mark.parametrize('action_url', [block_url, unblock_url])
def test_admin_cannot_block_or_unblock_another_admin(admin_api_client, make_user, action_url):
    other_admin = make_user('admin2', role=ADMIN)

    response = admin_api_client.post(action_url(other_admin))

    assert response.status_code == 403
    other_admin.refresh_from_db()
    assert other_admin.is_active is True


@pytest.mark.django_db
def test_admin_cannot_block_a_superadmin(admin_api_client, superadmin_user):
    assert admin_api_client.post(block_url(superadmin_user)).status_code == 403


@pytest.mark.django_db
def test_admin_cannot_block_themselves(admin_api_client, admin_role_user):
    assert admin_api_client.post(block_url(admin_role_user)).status_code == 403


@pytest.mark.django_db
def test_superadmin_blocks_an_admin(superadmin_client, admin_role_user):
    assert superadmin_client.post(block_url(admin_role_user)).status_code == 200
    admin_role_user.refresh_from_db()
    assert admin_role_user.is_active is False


@pytest.mark.django_db
def test_superadmin_cannot_block_another_superadmin(superadmin_client, make_user):
    other = make_user('boss2', role=SUPERADMIN)
    assert superadmin_client.post(block_url(other)).status_code == 403


@pytest.mark.django_db
def test_block_unknown_user_is_404(admin_api_client):
    assert admin_api_client.post('/api/admin/users/999999/block/').status_code == 404


# ---------- a blocked user's tokens stop working ----------

@pytest.mark.django_db
def test_a_blocked_users_access_token_stops_working(admin_api_client, customer_user):
    client, _ = login('customer@example.com')
    assert client.get(reverse('auth-me')).status_code == 200

    admin_api_client.post(block_url(customer_user))

    # the same, still unexpired token: simplejwt loads the user on each request and refuses
    # an inactive one
    response = client.get(reverse('auth-me'))
    assert response.status_code == 401
    assert response.data['code'] == 'user_inactive'


@pytest.mark.django_db
def test_a_blocked_user_cannot_refresh_or_log_in(admin_api_client, customer_user):
    _, tokens = login('customer@example.com')
    admin_api_client.post(block_url(customer_user))

    anonymous = APIClient()
    assert anonymous.post(reverse('auth-refresh'), {'refresh': tokens['refresh']}).status_code == 401
    assert anonymous.post(reverse('auth-login'),
                          {'email': 'customer@example.com', 'password': 'pass12345'}).status_code == 401


@pytest.mark.django_db
def test_an_unblocked_user_can_log_in_again(admin_api_client, customer_user):
    admin_api_client.post(block_url(customer_user))
    admin_api_client.post(unblock_url(customer_user))

    client, _ = login('customer@example.com')
    assert client.get(reverse('auth-me')).status_code == 200


# ---------- change role ----------

@pytest.mark.django_db
def test_superadmin_promotes_a_customer_to_admin(superadmin_client, customer_user):
    response = superadmin_client.patch(role_url(customer_user), {'role': 'admin'})

    assert response.status_code == 200
    assert response.data['role'] == 'admin'
    customer_user.refresh_from_db()
    assert customer_user.role == ADMIN


@pytest.mark.django_db
def test_superadmin_demotes_an_admin_to_customer(superadmin_client, admin_role_user):
    assert superadmin_client.patch(role_url(admin_role_user), {'role': 'customer'}).status_code == 200
    admin_role_user.refresh_from_db()
    assert admin_role_user.role == CUSTOMER


# The plan's test: an Admin can't promote anyone, and certainly not to SuperAdmin
@pytest.mark.django_db
@pytest.mark.parametrize('role', ['superadmin', 'admin', 'customer'])
def test_admin_cannot_change_roles(admin_api_client, customer_user, role):
    response = admin_api_client.patch(role_url(customer_user), {'role': role})

    assert response.status_code == 403
    customer_user.refresh_from_db()
    assert customer_user.role == CUSTOMER


@pytest.mark.django_db
def test_admin_cannot_promote_themselves(admin_api_client, admin_role_user):
    assert admin_api_client.patch(role_url(admin_role_user), {'role': 'superadmin'}).status_code == 403
    admin_role_user.refresh_from_db()
    assert admin_role_user.role == ADMIN


# SuperAdmins are made from the command line, never through the API
@pytest.mark.django_db
def test_superadmin_cannot_be_given_through_the_api(superadmin_client, admin_role_user):
    response = superadmin_client.patch(role_url(admin_role_user), {'role': 'superadmin'})

    assert response.status_code == 400
    admin_role_user.refresh_from_db()
    assert admin_role_user.role == ADMIN


# Stops the last SuperAdmin from locking everyone out
@pytest.mark.django_db
def test_superadmin_cannot_change_their_own_role(superadmin_client, superadmin_user):
    assert superadmin_client.patch(role_url(superadmin_user), {'role': 'customer'}).status_code == 403


@pytest.mark.django_db
def test_superadmin_cannot_demote_another_superadmin(superadmin_client, make_user):
    other = make_user('boss2', role=SUPERADMIN)
    assert superadmin_client.patch(role_url(other), {'role': 'customer'}).status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize('body', [{}, {'role': 'owner'}])
def test_bad_role_is_400(superadmin_client, customer_user, body):
    assert superadmin_client.patch(role_url(customer_user), body).status_code == 400


# The role is read from the database on every request, so a demotion counts at once
@pytest.mark.django_db
def test_a_demoted_admin_loses_access_at_once(superadmin_client, admin_role_user):
    client, _ = login('admin@example.com')
    assert client.get(LIST_URL).status_code == 200

    superadmin_client.patch(role_url(admin_role_user), {'role': 'customer'})

    assert client.get(LIST_URL).status_code == 403
