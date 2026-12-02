import pytest
from catalog.models import Category
from common.services import toggle_status 
    
#toggle avtive/inactive categories
@pytest.mark.django_db
def test_toggle_status_makes_active_category_inactive():
    # Create a category
    category = Category.objects.create(name='Phones', status=Category.Status.ACTIVE)
    toggle_status(category)
    category.refresh_from_db()
    # Assert the status is now INACTIVE again
    assert category.status == Category.Status.INACTIVE

@pytest.mark.django_db
def test_toggle_status_makes_inactive_category_active():
    # Create a category
    category = Category.objects.create(name='Phones', status=Category.Status.INACTIVE)
    toggle_status(category)
    category.refresh_from_db()
    # Assert the status is now ACTIVE
    assert category.status == Category.Status.ACTIVE
    
@pytest.mark.django_db
def test_toggle_status_updates_updated_at():
    # Create a category
    category = Category.objects.create(name='Phones', status=Category.Status.ACTIVE)
    original_updated_at = category.updated_at
    toggle_status(category)
    category.refresh_from_db()
    # Assert the updated_at field has changed
    assert category.updated_at != original_updated_at