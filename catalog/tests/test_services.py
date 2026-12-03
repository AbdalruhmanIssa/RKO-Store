import pytest

from catalog.models import Brand
from catalog.services import delete_brand, update_brand


@pytest.mark.django_db
def test_delete_brand_removes_row_and_file(make_image):
    # Arrange: a saved brand with a real file on disk
    brand = Brand.objects.create(name='Nike', main_image=make_image())
    # Remember these BEFORE deleting: after .delete(), Django sets brand.id to None
    brand_id = brand.id
    image_name = brand.main_image.name
    storage = brand.main_image.storage
    assert storage.exists(image_name)  # sanity check: the file is really there to begin with

    # Act: call the service directly, no HTTP
    delete_brand(brand)

    # Assert: both the row and the file are gone
    assert not Brand.objects.filter(id=brand_id).exists()
    assert not storage.exists(image_name)


@pytest.mark.django_db
def test_delete_brand_without_image():
    brand = Brand.objects.create(name='Nike')
    # Remember these BEFORE deleting: after .delete(), Django sets brand.id to None
    brand_id = brand.id

    delete_brand(brand)
    assert not Brand.objects.filter(id=brand_id).exists()


@pytest.mark.django_db
def test_update_brand_with_new_image_deletes_old_file(make_image):
    # Arrange: a saved brand with its first image ('logo.png') on disk
    brand = Brand.objects.create(name='Nike', main_image=make_image())
    # Remember the OLD path now: after the update, brand.main_image points to the new file
    old_name = brand.main_image.name
    storage = brand.main_image.storage
    assert storage.exists(old_name)  # sanity check: the old file is really there to begin with

    # Act: replace the image; data is a plain dict, like serializer.validated_data will be
    update_brand(brand, {'main_image': make_image('new.png')})

    # Assert: the brand now points to a different file, the new file exists, the old one is gone
    assert brand.main_image.name != old_name
    assert storage.exists(brand.main_image.name)
    assert not storage.exists(old_name)


@pytest.mark.django_db
def test_update_brand_name_only_keeps_image(make_image):
    # Arrange: a saved brand with its image on disk; remember the image path
    brand = Brand.objects.create(name='Nike', main_image=make_image())
    old_name = brand.main_image.name
    storage = brand.main_image.storage

    # Act: change only the name; no main_image in data
    update_brand(brand, {'name': 'Adidas'})

    # Assert: the new name was saved, and the brand still has the same image, still on disk
    brand.refresh_from_db()
    assert brand.name == 'Adidas'
    assert brand.main_image.name == old_name
    assert storage.exists(old_name)
