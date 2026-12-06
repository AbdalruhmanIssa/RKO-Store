'''Product services (no HTTP): create_product (step 4b), delete_product (step 4c).
data is a plain dict, like serializer.validated_data: category is a Category object, not an id.'''
from decimal import Decimal

import pytest

from catalog.models import Product, ProductImage
from catalog.services import create_product, delete_product, delete_product_image, update_product


@pytest.fixture
def product_data(category, make_image):
    # The shape serializer.validated_data has after a valid POST
    return {
        'name': 'Pixel',
        'price': Decimal('499.00'),
        'category': category,
        'main_image': make_image('pixel.png'),
    }


@pytest.mark.django_db
def test_create_product_saves_extra_images(product_data, make_image):
    product_data['uploaded_images'] = [make_image('front.png'), make_image('back.png')]

    product = create_product(product_data)

    assert product.pk is not None
    assert product.images.count() == 2
    assert all(img.image.name.startswith('products/images/') for img in product.images.all())


@pytest.mark.django_db
def test_create_product_without_extra_images(product_data):
    # uploaded_images is optional: the key may be missing entirely
    product = create_product(product_data)

    assert Product.objects.get(pk=product.pk).name == 'Pixel'
    assert product.images.count() == 0


# ---------- Yours (step 4b) ----------

@pytest.mark.django_db
def test_create_product_rolls_back_if_an_image_fails(product_data, make_image, monkeypatch):
    # Make every ProductImage save crash, for this test only (pytest restores it afterwards).
    # C#: like a Moq .Setup(...).Throws(...), but no interface needed.
    def fail(*args, **kwargs):
        raise RuntimeError('disk full')
    monkeypatch.setattr(ProductImage, 'save', fail)
    product_data['uploaded_images'] = [make_image('front.png')]

    # The product row is created first, then the image save explodes...
    with pytest.raises(RuntimeError):
        create_product(product_data)

    # ...and transaction.atomic() undid the product row too: all or nothing
    assert not Product.objects.exists()


# ---------- Step 4c: update / delete and file cleanup ----------

@pytest.mark.django_db
def test_delete_product_removes_rows_and_all_files(make_product, make_image):
    product = make_product()
    image = product.images.create(image=make_image('front.png'))
    # Remember everything BEFORE deleting
    product_id, image_id = product.id, image.id
    storage = product.main_image.storage
    names = [product.main_image.name, image.image.name]
    assert all(storage.exists(n) for n in names)  # sanity check

    delete_product(product)

    assert not Product.objects.filter(id=product_id).exists()
    assert not ProductImage.objects.filter(id=image_id).exists()  # CASCADE
    assert not any(storage.exists(n) for n in names)              # no orphan files


@pytest.mark.django_db
def test_update_product_new_main_image_deletes_old_file(make_product, make_image):
    product = make_product()
    old_name = product.main_image.name
    storage = product.main_image.storage

    update_product(product, {'main_image': make_image('new.png')})

    assert product.main_image.name != old_name
    assert storage.exists(product.main_image.name)
    assert not storage.exists(old_name)


@pytest.mark.django_db
def test_update_product_without_new_image_keeps_file(make_product):
    product = make_product()
    old_name = product.main_image.name

    update_product(product, {'name': 'Renamed'})

    product.refresh_from_db()
    assert product.name == 'Renamed'
    assert product.main_image.name == old_name
    assert product.main_image.storage.exists(old_name)


@pytest.mark.django_db
def test_update_product_uploaded_images_are_added(make_product, make_image):
    product = make_product()
    product.images.create(image=make_image('first.png'))

    update_product(product, {'uploaded_images': [make_image('second.png')]})

    assert product.images.count() == 2  # added, not replaced


@pytest.mark.django_db
def test_delete_product_image_removes_row_and_file_but_keeps_product(make_product, make_image):
    product = make_product()
    image = product.images.create(image=make_image('front.png'))
    image_id, name, storage = image.id, image.image.name, image.image.storage

    delete_product_image(image)

    assert Product.objects.filter(id=product.id).exists()
    assert not ProductImage.objects.filter(id=image_id).exists()
    assert not storage.exists(name)
