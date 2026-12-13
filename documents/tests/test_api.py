'''POST /api/admin/documents/extract-text/ (IsAdminRole: anonymous 401, customer 403).

The body is multipart/form-data with one field, `file` (a .pdf or .docx).
The reply is JSON with the text: nothing is saved.'''
import pytest
from django.urls import reverse

from documents import services
from documents.tests.files import DOCX_TYPE, PDF_TYPE, docx_bytes, pdf_bytes, upload

URL = '/api/admin/documents/extract-text/'


def post_file(client, file):
    # format='multipart': the settings make APIClient send JSON by default, and a file
    # can't travel inside JSON.
    return client.post(URL, {'file': file}, format='multipart')


def test_url_name():
    assert reverse('admin-document-extract-text') == URL


@pytest.mark.django_db
def test_anonymous_gets_401(api_client):
    assert post_file(api_client, upload('a.pdf', pdf_bytes('hi'), PDF_TYPE)).status_code == 401


@pytest.mark.django_db
def test_customer_gets_403(customer_client):
    assert post_file(customer_client, upload('a.pdf', pdf_bytes('hi'), PDF_TYPE)).status_code == 403


@pytest.mark.django_db
def test_pdf(admin_api_client):
    response = post_file(admin_api_client, upload('spec.pdf', pdf_bytes('Page one', 'Page two'), PDF_TYPE))

    assert response.status_code == 200
    assert response.json() == {
        'filename': 'spec.pdf',
        'file_type': 'pdf',
        'page_count': 2,
        'ocr_used': False,
        'page_methods': ['text', 'text'],
        'text': 'Page one\n\nPage two',
        'warnings': [],
    }


@pytest.mark.django_db
def test_scanned_pdf_uses_ocr(admin_api_client, monkeypatch):
    monkeypatch.setattr(services, 'ocr_available', lambda: True)
    monkeypatch.setattr(services, '_ocr_page', lambda pdf, index: 'read by OCR')

    response = post_file(admin_api_client, upload('scan.pdf', pdf_bytes(''), PDF_TYPE))

    assert response.status_code == 200
    assert response.json()['ocr_used'] is True
    assert response.json()['text'] == 'read by OCR'


@pytest.mark.django_db
def test_docx(admin_api_client):
    response = post_file(admin_api_client, upload('notes.docx', docx_bytes(['Hello', 'World']), DOCX_TYPE))

    assert response.status_code == 200
    body = response.json()
    assert body['file_type'] == 'docx'
    assert body['text'] == 'Hello\nWorld'


@pytest.mark.django_db
def test_the_extension_is_not_case_sensitive(admin_api_client):
    response = post_file(admin_api_client, upload('SCAN.PDF', pdf_bytes('hi'), PDF_TYPE))

    assert response.status_code == 200


@pytest.mark.django_db
def test_no_file(admin_api_client):
    response = admin_api_client.post(URL, {}, format='multipart')

    assert response.status_code == 400
    assert 'file' in response.json()


@pytest.mark.django_db
def test_empty_file(admin_api_client):
    response = post_file(admin_api_client, upload('empty.pdf', b'', PDF_TYPE))

    assert response.status_code == 400
    assert 'file' in response.json()


@pytest.mark.django_db
def test_json_body_is_415(admin_api_client):
    # Only multipart is accepted (parser_classes): JSON can't carry a file.
    response = admin_api_client.post(URL, {'file': 'aGVsbG8='}, format='json')

    assert response.status_code == 415


@pytest.mark.django_db
@pytest.mark.parametrize('name', ['notes.txt', 'old-word.doc', 'sheet.xlsx', 'no-extension'])
def test_unsupported_extension(admin_api_client, name):
    response = post_file(admin_api_client, upload(name, pdf_bytes('hi')))

    assert response.status_code == 400
    assert response.json() == {'file': ['Only .pdf and .docx files are supported.']}


@pytest.mark.django_db
@pytest.mark.parametrize('name, data', [
    ('fake.pdf', b'this is not a pdf'),     # a renamed text file
    ('swapped.pdf', docx_bytes(['hi'])),    # a real .docx renamed to .pdf
    ('swapped.docx', pdf_bytes('hi')),      # a real .pdf renamed to .docx
])
def test_content_must_match_the_extension(admin_api_client, name, data):
    response = post_file(admin_api_client, upload(name, data))

    assert response.status_code == 400
    assert 'does not match' in response.json()['file'][0]


@pytest.mark.django_db
def test_file_too_big(admin_api_client, settings):
    settings.DOCUMENT_MAX_UPLOAD_SIZE = 100     # bytes; the real limit is in settings.py

    response = post_file(admin_api_client, upload('spec.pdf', pdf_bytes('hi'), PDF_TYPE))

    assert response.status_code == 400
    assert 'too big' in response.json()['file'][0]


@pytest.mark.django_db
def test_damaged_pdf_is_400_not_500(admin_api_client):
    response = post_file(admin_api_client, upload('broken.pdf', b'%PDF-1.7 then nothing useful', PDF_TYPE))

    assert response.status_code == 400
    assert response.json() == {'file': ['The PDF is damaged or is not a real PDF.']}
