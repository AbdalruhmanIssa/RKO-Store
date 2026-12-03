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
