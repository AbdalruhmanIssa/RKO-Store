'''Bonus: object storage with Garage (S3-compatible, open source).

settings.py switches the default file storage to Garage when S3_ENDPOINT_URL is in .env;
without it, uploads stay in the local media/ folder.

The root conftest makes every test use a temp folder. Only the tests marked `garage` put the
real settings.STORAGES back and talk to Garage; they are SKIPPED when .env has no S3_ENDPOINT_URL.
    pytest -m garage          only these
    pytest -m "not garage"    everything else'''
import copy
import os
import urllib.error
import urllib.request

import pytest
from django.conf import settings as django_settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, storages
from django.urls import reverse

from catalog.models import Brand

# Read at import time, before the autouse media_root fixture swaps STORAGES for a temp folder:
# this is exactly what config/settings.py built from .env.
REAL_STORAGES = copy.deepcopy(django_settings.STORAGES)

# settings.py loaded .env into os.environ (environ.Env.read_env)
skip_without_garage = pytest.mark.skipif(not os.environ.get('S3_ENDPOINT_URL'),
                                         reason='no S3_ENDPOINT_URL in .env')


# ---------- always run ----------

def test_tests_store_files_in_a_temp_folder_not_in_garage(settings, tmp_path):
    storage = storages['default']

    assert isinstance(storage, FileSystemStorage)
    assert storage.location == str(tmp_path)


def test_settings_keep_a_staticfiles_storage():
    # Setting STORAGES replaces Django's whole default dict: forgetting 'staticfiles'
    # breaks {% static %} (the admin's CSS) with InvalidStorageError
    assert 'staticfiles' in REAL_STORAGES


# ---------- Garage ----------

@pytest.fixture
def garage(settings):
    '''The real Garage storage from settings.py; deletes what the test saved.'''
    settings.STORAGES = copy.deepcopy(REAL_STORAGES)   # the setting_changed signal resets `storages`
    storage = storages['default']
    saved = []
    storage.saved_names = saved
    yield storage
    for name in saved:
        storage.delete(name)


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return response.status, response.read()


@pytest.mark.garage
@skip_without_garage
def test_settings_switch_to_garage_when_s3_endpoint_is_set():
    default = REAL_STORAGES['default']
    options = default.get('OPTIONS', {})

    assert default['BACKEND'] == 'storages.backends.s3.S3Storage'
    # values come from .env, never typed into settings.py
    assert options['endpoint_url'] == os.environ['S3_ENDPOINT_URL']
    assert options['bucket_name'] == os.environ['S3_BUCKET']
    assert options['access_key'] == os.environ['S3_ACCESS_KEY']
    assert options['secret_key'] == os.environ['S3_SECRET_KEY']
    # Garage specifics: its region name, and bucket in the path (http://host:3900/<bucket>/<key>)
    assert options['region_name'] == 'garage'
    assert options['addressing_style'] == 'path'
    # private files: links are signed and expire after 15 minutes
    assert options['querystring_auth'] is True
    assert options['querystring_expire'] == 15 * 60
    # never overwrite another file with the same name (two products uploading "front.png")
    assert options['file_overwrite'] is False



@pytest.mark.garage
@skip_without_garage
def test_save_read_and_delete_a_file(garage):
    name = garage.save('pytest/hello.txt', ContentFile(b'hello garage'))
    garage.saved_names.append(name)

    assert garage.exists(name)
    with garage.open(name) as f:
        assert f.read() == b'hello garage'

    garage.delete(name)
    assert not garage.exists(name)


@pytest.mark.garage
@skip_without_garage
def test_same_name_twice_gets_two_files(garage):
    first = garage.save('pytest/same.txt', ContentFile(b'one'))
    second = garage.save('pytest/same.txt', ContentFile(b'two'))
    garage.saved_names.extend([first, second])

    # file_overwrite=False: Django adds a random suffix, like the local folder does
    assert first != second
    with garage.open(first) as f:
        assert f.read() == b'one'


@pytest.mark.garage
@skip_without_garage
def test_url_is_signed_expires_and_works(garage):
    name = garage.save('pytest/signed.txt', ContentFile(b'signed'))
    garage.saved_names.append(name)

    url = garage.url(name)

    assert url.startswith(f"{os.environ['S3_ENDPOINT_URL']}/{os.environ['S3_BUCKET']}/pytest/")
    assert 'X-Amz-Signature=' in url
    assert 'X-Amz-Expires=900' in url
    assert fetch(url) == (200, b'signed')


@pytest.mark.garage
@skip_without_garage
def test_url_without_the_signature_is_refused(garage):
    name = garage.save('pytest/private.txt', ContentFile(b'private'))
    garage.saved_names.append(name)

    unsigned = garage.url(name).split('?')[0]

    # the bucket is private: no signature, no file
    with pytest.raises(urllib.error.HTTPError) as exc:
        fetch(unsigned)
    assert exc.value.code == 403


@pytest.mark.django_db
@pytest.mark.garage
@skip_without_garage
def test_admin_brand_upload_goes_to_garage_and_delete_removes_it(admin_api_client, garage, make_image):
    response = admin_api_client.post(reverse('admin-brand-list'),
                                     {'name': 'Garage Brand', 'main_image': make_image('logo.png')},
                                     format='multipart')

    assert response.status_code == 201
    name = Brand.objects.get().main_image.name
    garage.saved_names.append(name)          # cleanup if the delete below fails
    assert garage.exists(name)
    # the JSON gives the client a signed Garage link, not /media/...
    assert response.data['main_image'].startswith(os.environ['S3_ENDPOINT_URL'])
    assert fetch(response.data['main_image'])[0] == 200

    # delete_brand only calls the storage API, so it works with Garage unchanged
    response = admin_api_client.delete(reverse('admin-brand-detail', args=[response.data['id']]))

    assert response.status_code == 204
    assert not garage.exists(name)
