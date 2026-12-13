'''documents/services.py: extract_text() and detect_file_type().

No database. OCR is replaced with monkeypatch in most tests, so they pass on machines
without Tesseract; test_real_ocr is the one that runs the real engine (skipped if missing).'''
import pytest
from rest_framework.exceptions import ValidationError

from documents import services
from documents.tests.files import (
    docx_bytes, encrypted_pdf_bytes, pdf_bytes, scanned_pdf_bytes, upload, zip_bytes,
)


def error_code(excinfo):
    '''The code of the single error on the `file` field: {'file': ['encrypted']} -> 'encrypted'.'''
    return excinfo.value.get_codes()['file'][0]


# Tests that reach the OCR step decide whether Tesseract "is installed" and what it reads.
@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.setattr(services, 'ocr_available', lambda: True)
    monkeypatch.setattr(services, '_ocr_page', lambda pdf, index: f'scanned words {index + 1}')


# --- detect_file_type -------------------------------------------------------------------

@pytest.mark.parametrize('data, expected', [
    (pdf_bytes('hi'), 'pdf'),
    (docx_bytes(['hi']), 'docx'),
    (b'plain text, not a document', None),
    (b'', None),
])
def test_detect_file_type(data, expected):
    assert services.detect_file_type(upload('any.name', data)) == expected


def test_detect_file_type_leaves_the_file_at_the_start():
    file = upload('a.pdf', pdf_bytes('hi'))

    services.detect_file_type(file)

    assert file.read(5) == b'%PDF-'


# --- PDF with a text layer ----------------------------------------------------------------

def test_pdf_text_from_every_page():
    result = services.extract_text(upload('spec.pdf', pdf_bytes('First page', 'Second page')))

    assert result == {
        'filename': 'spec.pdf',
        'file_type': 'pdf',
        'page_count': 2,
        'ocr_used': False,
        'page_methods': ['text', 'text'],
        'text': 'First page\n\nSecond page',
        'warnings': [],
    }


# --- PDF without a text layer (scanned) ---------------------------------------------------

def test_scanned_pages_are_read_with_ocr(fake_ocr):
    result = services.extract_text(upload('mixed.pdf', pdf_bytes('Typed page', '')))

    assert result['page_methods'] == ['text', 'ocr']
    assert result['ocr_used'] is True
    assert result['text'] == 'Typed page\n\nscanned words 2'
    assert result['warnings'] == []


def test_ocr_not_installed_leaves_scanned_pages_empty_with_a_warning(monkeypatch):
    monkeypatch.setattr(services, 'ocr_available', lambda: False)

    result = services.extract_text(upload('scan.pdf', pdf_bytes('Typed page', '')))

    assert result['page_methods'] == ['text', 'none']
    assert result['ocr_used'] is False
    assert result['text'] == 'Typed page'
    assert len(result['warnings']) == 1
    assert 'OCR is not installed' in result['warnings'][0]


def test_ocr_is_not_checked_when_every_page_has_text(monkeypatch):
    def fail():
        raise AssertionError('ocr_available() should not be called')
    monkeypatch.setattr(services, 'ocr_available', fail)

    services.extract_text(upload('typed.pdf', pdf_bytes('Typed page')))


def test_ocr_stops_at_the_page_limit(fake_ocr, settings):
    settings.OCR_MAX_PAGES = 1

    result = services.extract_text(upload('long-scan.pdf', pdf_bytes('', '', '')))

    assert result['page_methods'] == ['ocr', 'none', 'none']
    assert result['text'] == 'scanned words 1'
    assert result['warnings'] == ['OCR is limited to 1 page(s) per file: page(s) 2, 3 were left empty.']


def test_an_ocr_error_on_one_page_does_not_fail_the_file(monkeypatch):
    monkeypatch.setattr(services, 'ocr_available', lambda: True)

    def ocr_page(pdf, index):
        if index == 0:
            raise RuntimeError('Tesseract process timeout')
        return 'page two words'
    monkeypatch.setattr(services, '_ocr_page', ocr_page)

    result = services.extract_text(upload('scan.pdf', pdf_bytes('', '')))

    assert result['page_methods'] == ['none', 'ocr']
    assert result['text'] == 'page two words'
    assert result['warnings'] == ['OCR failed on page 1: Tesseract process timeout']


@pytest.mark.ocr
def test_real_ocr():
    if not services.ocr_available():
        pytest.skip('Tesseract is not installed (set TESSERACT_CMD in .env)')

    result = services.extract_text(upload('scan.pdf', scanned_pdf_bytes('HELLO OCR 2026')))

    assert result['page_methods'] == ['ocr']
    assert 'HELLO OCR 2026' in result['text']


# --- PDF errors ---------------------------------------------------------------------------

def test_password_protected_pdf():
    with pytest.raises(ValidationError) as excinfo:
        services.extract_text(upload('locked.pdf', encrypted_pdf_bytes()))

    assert error_code(excinfo) == 'encrypted'


def test_damaged_pdf():
    with pytest.raises(ValidationError) as excinfo:
        services.extract_text(upload('broken.pdf', b'%PDF-1.7 then nothing useful'))

    assert error_code(excinfo) == 'corrupt_file'


# --- Word ---------------------------------------------------------------------------------

def test_docx_paragraphs_and_tables_in_document_order():
    data = docx_bytes(
        paragraphs=['Product sheet', 'Prices below'],
        table=[['Name', 'Price'], ['iPhone', '999']],
    )

    result = services.extract_text(upload('sheet.docx', data))

    assert result == {
        'filename': 'sheet.docx',
        'file_type': 'docx',
        'page_count': None,          # a .docx has no fixed pages: Word lays them out when it opens
        'ocr_used': False,
        'page_methods': [],
        'text': 'Product sheet\nPrices below\nName | Price\niPhone | 999',
        'warnings': [],
    }


def test_a_zip_that_is_not_a_word_file():
    with pytest.raises(ValidationError) as excinfo:
        services.extract_text(upload('fake.docx', zip_bytes()))

    assert error_code(excinfo) == 'corrupt_file'


def test_damaged_zip():
    with pytest.raises(ValidationError) as excinfo:
        services.extract_text(upload('broken.docx', b'PK\x03\x04 then nothing useful'))

    assert error_code(excinfo) == 'corrupt_file'


def test_docx_that_unzips_too_big(settings):
    # A zip bomb is a tiny .docx that unzips to gigabytes. A normal file is enough to test
    # the check: lower the limit instead of building a real bomb.
    settings.DOCX_MAX_UNZIPPED_SIZE = 100

    with pytest.raises(ValidationError) as excinfo:
        services.extract_text(upload('big.docx', docx_bytes(['hi'])))

    assert error_code(excinfo) == 'too_big'


def test_unsupported_content():
    with pytest.raises(ValidationError) as excinfo:
        services.extract_text(upload('notes.txt', b'plain text'))

    assert error_code(excinfo) == 'unsupported_type'
