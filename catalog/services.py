from django.db import transaction

from catalog.models import Product, ProductImage


def delete_brand(brand):
    photo_name = brand.main_image.name
    storage = brand.main_image.storage
    brand.delete()
    if photo_name:
        storage.delete(photo_name)


def update_brand(brand, data):
    # Remember the current image path BEFORE changing anything
    old_name = brand.main_image.name

    # data is a dict like {'name': 'Adidas'} or {'main_image': <file>}
    # setattr(brand, 'name', 'Adidas') does the same as brand.name = 'Adidas'
    for field, value in data.items():
        setattr(brand, field, value)

    # Saves the row; if main_image got a new file, storage writes it and sets the new path
    brand.save()

    # Only if there WAS an image and it was replaced: delete the old file
    # (a name-only update keeps the same path, so nothing is deleted)
    
    if old_name and brand.main_image.name != old_name:
        brand.main_image.storage.delete(old_name)

    return brand


# ---------- Product ----------

def create_product(data):
    # Copy first: don't change the caller's dict (serializer.validated_data)
    data = dict(data)
    # Not a model field, so take it out before Product.objects.create(**data);
    # [] = no extra images were sent
    uploaded_images = data.pop('uploaded_images', [])

    # All or nothing: if any image fails, the product row is rolled back too
    # (rows only; a file already written to storage stays, see the known gaps)
    with transaction.atomic():
        product = Product.objects.create(**data)
        for image in uploaded_images:
            ProductImage.objects.create(product=product, image=image)
    return product


def update_product(product, data):
    # Same idea as update_brand, plus: uploaded_images on PATCH ADDS images (never replaces)
    data = dict(data)
    uploaded_images = data.pop('uploaded_images', [])
    old_main_image = product.main_image.name

    for field, value in data.items():
        setattr(product, field, value)

    with transaction.atomic():
        product.save()
        for image in uploaded_images:
            ProductImage.objects.create(product=product, image=image)

    # Only after the save worked: drop the old main file if it was replaced
    if old_main_image and product.main_image.name != old_main_image:
        product.main_image.storage.delete(old_main_image)
    return product


def delete_product(product):
    # Remember every file path BEFORE deleting: afterwards the rows are gone
    # (CASCADE deletes the ProductImage rows together with the product)
    storage = product.main_image.storage
    file_names = [product.main_image.name] + [img.image.name for img in product.images.all()]

    # Row first, then files: if the delete fails, no file is lost
    product.delete()
    for name in file_names:
        if name:
            storage.delete(name)


def delete_product_image(image):
    # One extra image: the row, then its file. The product stays.
    name = image.image.name
    storage = image.image.storage
    image.delete()
    if name:
        storage.delete(name)
