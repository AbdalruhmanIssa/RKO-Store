from decimal import Decimal

import pytest
from django.db import IntegrityError
from django.db.models import ProtectedError
from django.urls import reverse

from catalog.models import Brand, Category, Product, ProductImage


# ---------------------------------------------------------------------------
# Repeated patterns (written for you: same ideas as the Category/Brand tests)
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_product_str(make_product):
    product = make_product(name='Galaxy S25')
    assert str(product) == 'Galaxy S25'


@pytest.mark.django_db
def test_new_product_is_active_by_default(make_product):
    product = make_product()
    assert product.status == Product.Status.ACTIVE


@pytest.mark.django_db
def test_product_objects_active(make_product):
    active = make_product(name='Active one')
    inactive = make_product(name='Inactive one', status=Product.Status.INACTIVE)
    result = Product.objects.active()
    assert active in result
    assert inactive not in result


@pytest.mark.django_db
def test_product_discount_defaults_to_zero(make_product):
    product = make_product()
    product.refresh_from_db()
    assert product.discount == Decimal('0')


@pytest.mark.django_db
def test_product_brand_is_optional(make_product):
    product = make_product()
    product.refresh_from_db()
    assert product.brand is None


@pytest.mark.django_db
def test_related_name_products_on_category_and_brand(make_product, category):
    brand = Brand.objects.create(name='Samsung')
    product = make_product(brand=brand)
    # related_name='products' gives the reverse side, with no field declared on Category/Brand
    assert list(category.products.all()) == [product]
    assert list(brand.products.all()) == [product]


@pytest.mark.django_db
def test_product_main_image_saved_under_products(make_product):
    product = make_product()
    assert product.main_image.name.startswith('products/')
    assert product.main_image.storage.exists(product.main_image.name)


@pytest.mark.django_db
def test_product_quantity_cannot_be_negative_in_db(make_product):
    # PositiveIntegerField creates CHECK (quantity >= 0) in Postgres
    with pytest.raises(IntegrityError):
        make_product(quantity=-1)


@pytest.mark.django_db
def test_product_discount_over_100_rejected_by_db(make_product):
    with pytest.raises(IntegrityError):
        make_product(discount=Decimal('100.01'))


# ---------------------------------------------------------------------------
# Your tests (the new concepts): see the step 1 guide
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_deleting_category_with_products_is_protected(make_product):
    category = Category.objects.create(name='To Be Deleted')
    make_product(category=category)
    # PROTECT: Django refuses before any SQL runs
    with pytest.raises(ProtectedError):
        category.delete()


@pytest.mark.django_db
def test_price_must_be_positive_in_db(make_product):
    # 0 is the edge: the smallest value the CHECK (price > 0) must reject
    with pytest.raises(IntegrityError):
        make_product(price=Decimal('0'))


@pytest.mark.django_db
def test_deleting_brand_sets_product_brand_to_null(make_product):
    brand = Brand.objects.create(name='To Be Deleted')
    product = make_product(brand=brand)
    brand.delete()
    # the test's product object is stale; reload it from Postgres
    product.refresh_from_db()
    assert product.brand is None

@pytest.mark.django_db
def test_product_can_have_several_images(make_product, make_image):
    product = make_product()
    # children are created from the child side: the FK (product_id) lives on ProductImage
    first = ProductImage.objects.create(product=product, image=make_image('first.png'))
    second = ProductImage.objects.create(product=product, image=make_image('second.png'))
    # one assert checks count AND order (Meta.ordering = ['id'])
    assert list(product.images.all()) == [first, second]


@pytest.mark.django_db
def test_deleting_product_deletes_its_images(make_product, make_image):
    product = make_product()
    # same as ProductImage.objects.create(product=product, ...): the related manager fills product in
    image = product.images.create(image=make_image())
    image_id = image.id  # remember before the Act
    product.delete()
    # ask the database, not the Python object
    assert not ProductImage.objects.filter(id=image_id).exists()
   


# ---------------------------------------------------------------------------
# Step 2, repeated patterns 
# ---------------------------------------------------------------------------

@pytest.mark.django_db
def test_product_image_saved_under_products_images(make_product, make_image):
    image = make_product().images.create(image=make_image('front.png'))
    assert image.image.name.startswith('products/images/front')
    assert image.image.storage.exists(image.image.name)


@pytest.mark.django_db
def test_product_image_str_is_its_path(make_product, make_image):
    image = make_product().images.create(image=make_image('front.png'))
    assert str(image) == image.image.name


# Smoke test: the admin product page renders, with the images inline on it.
# The Django admin needs is_staff, so this uses a real superuser + Django's test client
# (pytest-django's `client` fixture), not our APIClient.
@pytest.mark.django_db
def test_admin_product_page_shows_images_inline(client, django_user_model, make_product):
    superuser = django_user_model.objects.create_superuser(username='boss', email='boss@example.com', password='pass12345')
    client.force_login(superuser)
    product = make_product()
    response = client.get(reverse('admin:catalog_product_change', args=[product.id]))
    assert response.status_code == 200
    # the inline formset's prefix is the related_name: 'images'
    assert 'images-TOTAL_FORMS' in response.content.decode()

@pytest.mark.django_db
def test_visible_hides_product_in_inactive_category(make_product,category):
    product = make_product()
    category.status = Category.Status.INACTIVE
    category.save()
    assert not Product.objects.filter(id=product.id).visible().exists()

@pytest.mark.django_db
def test_visible_hides_inactive_brand_but_keeps_brandless_product(make_product):
    brand = Brand.objects.create(name='Sam', status=Brand.Status.INACTIVE)
    make_product(name='Galaxy', brand=brand)
    brandless = make_product(name='No-name phone', brand=None)

    # the inactive-brand product is gone, the brandless one must survive
    assert list(Product.objects.visible()) == [brandless]


@pytest.mark.django_db
def test_final_price_applies_discount(make_product):
    product = make_product(price=Decimal('200.00'),discount=Decimal('10'))
    assert product.final_price == Decimal('180.00')

@pytest.mark.django_db
def test_visible_hides_inactive_product_itself(make_product):
    make_product(name='Shown')
    make_product(name='Off', status=Product.Status.INACTIVE)
    assert [p.name for p in Product.objects.visible()] == ['Shown']


@pytest.mark.django_db
def test_final_price_without_discount_equals_price(make_product):
    product = make_product(price=Decimal('999.99'))
    assert product.final_price == Decimal('999.99')


@pytest.mark.django_db
def test_final_price_is_rounded_to_cents(make_product):
    # 999.99 * 0.85 = 849.9915 -> 849.99
    product = make_product(price=Decimal('999.99'), discount=Decimal('15'))
    assert product.final_price == Decimal('849.99')


@pytest.mark.django_db
def test_final_price_rounds_half_cents_up(make_product):
    # 10.01 * 0.50 = 5.005 -> 5.01 (half up, same as Postgres ROUND()), not 5.00 (Python's default)
    product = make_product(price=Decimal('10.01'), discount=Decimal('50'))
    assert product.final_price == Decimal('5.01')
