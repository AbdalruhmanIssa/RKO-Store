'''Admin Brand API: the parts copied from the Category admin tests.
Permissions: anonymous and customer get 403; Admin and SuperAdmin get 200.
List includes inactive brands and shows status.
PATCH (JSON, no image) renames and keeps the brand.
Toggle flips the status; missing id is 404; a customer can't toggle.
The upload/image/file-cleanup tests are new for Brand and go below.'''
from django.core.files.uploadedfile import SimpleUploadedFile
import pytest
from django.urls import reverse

from accounts.models import User
from catalog.models import Brand


# ---------- Permissions ----------

@pytest.mark.django_db
def test_anonymous_cannot_list_admin_brands(api_client):
    response = api_client.get(reverse('admin-brand-list'))

    # 401, not 403: no credentials at all, and JWT (the first auth class) asks for a Bearer token
    assert response.status_code == 401


@pytest.mark.django_db
def test_customer_cannot_list_admin_brands(api_client, customer_user):
    api_client.force_authenticate(user=customer_user)

    response = api_client.get(reverse('admin-brand-list'))

    assert response.status_code == 403


@pytest.mark.django_db
@pytest.mark.parametrize("role", [User.Role.ADMIN, User.Role.SUPERADMIN])
def test_admin_roles_can_list_admin_brands(api_client, role):
    user = User.objects.create_user(username="staff", email="staff@example.com", password="pass12345", role=role)
    api_client.force_authenticate(user=user)

    response = api_client.get(reverse('admin-brand-list'))

    assert response.status_code == 200


# ---------- Behaviour (as admin) ----------

@pytest.mark.django_db
def test_brand_list_includes_inactive_brands(admin_api_client):
    Brand.objects.create(name='Nike', status=Brand.Status.ACTIVE)
    Brand.objects.create(name='Puma', status=Brand.Status.INACTIVE)

    response = admin_api_client.get(reverse('admin-brand-list'))

    assert response.status_code == 200
    names = [brand['name'] for brand in response.data]
    assert names == ['Nike', 'Puma']
    # Admins see the status (customers don't)
    assert 'status' in response.data[0]


@pytest.mark.django_db
def test_brand_patch_renames(admin_api_client):
    # PATCH is a partial update, so the required main_image doesn't have to be sent again
    brand = Brand.objects.create(name='Old Name')

    response = admin_api_client.patch(reverse('admin-brand-detail', args=[brand.id]), {'name': 'New Name'})

    assert response.status_code == 200
    brand.refresh_from_db()
    assert brand.name == 'New Name'


@pytest.mark.django_db
def test_brand_toggle_status(admin_api_client):
    brand = Brand.objects.create(name='Toggle Me')

    response = admin_api_client.patch(reverse('admin-brand-toggle-status', args=[brand.id]))

    assert response.status_code == 200
    brand.refresh_from_db()
    assert brand.status == Brand.Status.INACTIVE
    assert response.data['status'] == 'inactive'


@pytest.mark.django_db
def test_brand_toggle_status_missing_id(admin_api_client):
    response = admin_api_client.patch(reverse('admin-brand-toggle-status', args=[999999]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_customer_cannot_toggle_brand_status(api_client, customer_user):
    brand = Brand.objects.create(name='Toggle Me')
    api_client.force_authenticate(user=customer_user)

    response = api_client.patch(reverse('admin-brand-toggle-status', args=[brand.id]))

    assert response.status_code == 403


# ---------- Upload, validation and file cleanup (yours, new for Brand) ----------

@pytest.mark.django_db
def test_brand_create_with_image(admin_api_client, make_image):
    data = {'name': 'Nike', 'main_image': make_image()}

    # multipart = [FromForm] with an IFormFile; JSON (the test default) can't carry a file
    response = admin_api_client.post(reverse('admin-brand-list'), data, format='multipart')

    assert response.status_code == 201
    brand = Brand.objects.get(name='Nike')
    # The path saved in the DB is under brands/, and the bytes really landed in storage
    assert brand.main_image.name.startswith('brands/')
    assert brand.main_image.storage.exists(brand.main_image.name)
    # The response gives the full URL, built from the stored path
    assert response.data['main_image'] == 'http://testserver/media/' + brand.main_image.name


@pytest.mark.django_db
def test_brand_create_with_invalid_image_returns_400(admin_api_client):
    main_image = SimpleUploadedFile('photo.png', b'not an image', content_type='image/png')
    data = {'name': 'Nike', 'main_image': main_image}

    response = admin_api_client.post(reverse('admin-brand-list'), data, format='multipart')

    assert response.status_code == 400
    assert response.data['main_image'][0].code == 'invalid_image'


@pytest.mark.django_db
def test_brand_create_without_image_returns_400(admin_api_client):
    data = {'name': 'Nike'}
    
    response = admin_api_client.post(reverse('admin-brand-list'), data, format='multipart')

    assert response.status_code == 400
    assert response.data['main_image'][0].code == 'required'

    
@pytest.mark.django_db
def test_brand_create_duplicate_name_returns_400(admin_api_client,make_image):
    Brand.objects.create(name='Nike')# so its already created
    data={'name': 'Nike', 'main_image': make_image()}

    response = admin_api_client.post(reverse('admin-brand-list'), data, format='multipart')

    assert response.status_code == 400
    assert response.data['name'][0].code == 'unique'


@pytest.mark.django_db
def test_brand_create_ignores_status(admin_api_client,make_image):
    data={'name': 'Nike', 'main_image': make_image(),'status':Brand.Status.INACTIVE}
    response= admin_api_client.post(reverse('admin-brand-list'),data,format='multipart' )
    assert  response.status_code == 201
    assert Brand.objects.get(name='Nike').status == Brand.Status.ACTIVE== Brand.Status.ACTIVE


# ---------- File cleanup through the API (viewset must call catalog/services.py) ----------

@pytest.mark.django_db
def test_brand_delete_removes_image_file(admin_api_client, make_image):
    # Arrange: a brand with a real file; remember what we need before it's deleted
    brand = Brand.objects.create(name='Nike', main_image=make_image())
    brand_id = brand.id
    image_name = brand.main_image.name
    storage = brand.main_image.storage
    assert storage.exists(image_name)  # sanity check

    # Act: delete through the API, like a real admin client
    response = admin_api_client.delete(reverse('admin-brand-detail', args=[brand_id]))

    # Assert: 204, the row is gone, and so is the file (no orphan left in media/)
    assert response.status_code == 204
    assert not Brand.objects.filter(id=brand_id).exists()
    assert not storage.exists(image_name)


@pytest.mark.django_db
def test_brand_patch_new_image_deletes_old_file(admin_api_client, make_image):
    # Arrange: a brand with its first image; remember the old path
    brand = Brand.objects.create(name='Nike', main_image=make_image())
    old_name = brand.main_image.name
    storage = brand.main_image.storage
    assert storage.exists(old_name)  # sanity check

    # Act: send only a new image (PATCH = partial update), as form data
    data = {'main_image': make_image('new.png')}
    response = admin_api_client.patch(reverse('admin-brand-detail', args=[brand.id]), data, format='multipart')

    # Assert: 200, the response shows the new file, the new file exists, the old one is gone
    assert response.status_code == 200
    assert 'brands/new' in response.data['main_image']
    brand.refresh_from_db()
    assert storage.exists(brand.main_image.name)
    assert not storage.exists(old_name)
