'''Read the text out of an uploaded PDF or Word (.docx) file. Nothing is saved.

PDF:  pypdf reads each page's text layer. A page with no text layer is usually a scan (a
      picture of text): pypdfium2 draws it as an image and Tesseract reads the image (OCR).
DOCX: python-docx reads the paragraphs and tables in document order.

Errors the client caused (damaged file, password, too big) are raised as ValidationError
on the `file` field, so the view returns 400, like the other services in this project.

Tesseract is a separate program (not a pip package): see TESSERACT_CMD in .env.example.
Without it, scanned pages come back empty with a warning instead of failing the request.'''
import zipfile
from io import BytesIO

import pypdfium2
import pytesseract
from django.conf import settings
from docx import Document
from docx.table import Table
from pypdf import PdfReader
from rest_framework.exceptions import ValidationError

PDF = 'pdf'
DOCX = 'docx'

# The first bytes of a file say what it really is ("magic bytes"); the name can lie.
# A .docx is a zip archive, so it starts like any zip (an .xlsx does too: python-docx
# rejects those later).
MAGIC_BYTES = {PDF: b'%PDF-', DOCX: b'PK\x03\x04'}

# How each PDF page was read, returned in page_methods
TEXT, OCR, NONE = 'text', 'ocr', 'none'

OCR_DPI = 300                  # Tesseract works best on 300 DPI images
OCR_MAX_IMAGE_SIDE = 5000      # pixels: a poster-sized page would otherwise eat the RAM


def detect_file_type(file):
    '''pdf, docx or None, from the first bytes. Leaves the file at the start.'''
    file.seek(0)
    head = file.read(len(max(MAGIC_BYTES.values(), key=len)))
    file.seek(0)
    for file_type, magic in MAGIC_BYTES.items():
        if head.startswith(magic):
            return file_type
    return None


def extract_text(file):
    '''The text of an uploaded .pdf or .docx, as a dict (see ExtractedTextSerializer).'''
    file_type = detect_file_type(file)
    if file_type is None:
        raise _file_error('Only PDF and Word (.docx) files are supported.', 'unsupported_type')

    data = file.read()     # bytes: both parsers need to jump around inside the file
    result = _extract_pdf(data) if file_type == PDF else _extract_docx(data)
    return {'filename': file.name, 'file_type': file_type, **result}


# --- PDF ----------------------------------------------------------------------------------

def _extract_pdf(data):
    texts = _read_text_layer(data)
    methods = [TEXT if text.strip() else NONE for text in texts]
    warnings = []

    scanned = [index for index, method in enumerate(methods) if method == NONE]
    if scanned:
        _ocr_scanned_pages(data, scanned, texts, methods, warnings)

    return {
        'page_count': len(texts),
        'ocr_used': OCR in methods,
        'page_methods': methods,
        'text': '\n\n'.join(text.strip() for text in texts if text.strip()),
        'warnings': warnings,
    }


def _read_text_layer(data):
    '''One string per page ('' for a page with no text layer).'''
    try:
        reader = PdfReader(BytesIO(data))
        locked = reader.is_encrypted and not _open_with_empty_password(reader)
        if not locked:
            return [page.extract_text() or '' for page in reader.pages]
    except Exception as error:
        # A damaged or hand-crafted PDF can make pypdf raise almost anything (its own
        # PdfReadError, but also KeyError, ValueError...). The file came from a user: any
        # failure to parse it is their bad file (400), not a bug in our code (500).
        # `from error` keeps the original error in the traceback for debugging.
        raise _file_error('The PDF is damaged or is not a real PDF.', 'corrupt_file') from error
    raise _file_error('The PDF is password-protected. Upload a copy without a password.', 'encrypted')


def _open_with_empty_password(reader):
    # Many "encrypted" PDFs only block printing or copying, with an empty open password:
    # those can still be read.
    try:
        return bool(reader.decrypt(''))
    except Exception:
        return False


def _ocr_scanned_pages(data, scanned, texts, methods, warnings):
    '''Fills texts/methods/warnings in place for the pages listed in `scanned`.'''
    if not ocr_available():
        warnings.append(f'{len(scanned)} page(s) have no text layer (probably scanned) and OCR '
                        'is not installed on the server, so they were left empty.')
        return

    limit = settings.OCR_MAX_PAGES
    if len(scanned) > limit:
        skipped = ', '.join(str(index + 1) for index in scanned[limit:])
        warnings.append(f'OCR is limited to {limit} page(s) per file: page(s) {skipped} were left empty.')
        scanned = scanned[:limit]

    pdf = pypdfium2.PdfDocument(data)
    try:
        for index in scanned:
            try:
                texts[index] = _ocr_page(pdf, index)
            except RuntimeError as error:
                # pytesseract raises RuntimeError on a timeout and TesseractError (a subclass)
                # when Tesseract itself fails, e.g. a missing language pack.
                warnings.append(f'OCR failed on page {index + 1}: {error}')
                continue
            methods[index] = OCR if texts[index].strip() else NONE
    finally:
        pdf.close()    # pdfium is C code: free its memory now, don't wait for the GC


def _ocr_page(pdf, index):
    '''Draw one page as an image and read it with Tesseract.'''
    page = pdf[index]
    try:
        width, height = page.get_size()      # in points: 72 per inch
        scale = min(OCR_DPI / 72, OCR_MAX_IMAGE_SIDE / max(width, height))
        image = page.render(scale=scale).to_pil()
    finally:
        page.close()
    return pytesseract.image_to_string(image, lang=settings.OCR_LANGUAGES, timeout=settings.OCR_TIMEOUT)


def ocr_available():
    '''True when the Tesseract program can be found and run.'''
    pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD
    try:
        pytesseract.get_tesseract_version()
    except (pytesseract.TesseractNotFoundError, OSError):
        return False
    return True


# --- Word ---------------------------------------------------------------------------------

def _extract_docx(data):
    _check_unzipped_size(data)
    try:
        document = Document(BytesIO(data))
        # iter_inner_content(): paragraphs AND tables, in the order they appear in the file
        # (document.paragraphs alone skips every table).
        blocks = [_block_text(block) for block in document.iter_inner_content()]
    except Exception as error:
        # Same reason as in _read_text_layer: a bad upload is a 400, whatever python-docx raises.
        raise _file_error('The Word file is damaged or is not a real .docx file.', 'corrupt_file') from error

    return {
        'page_count': None,      # a .docx has no fixed pages: Word lays them out when it opens
        'ocr_used': False,
        'page_methods': [],
        'text': '\n'.join(blocks).strip(),
        'warnings': [],
    }


def _block_text(block):
    if isinstance(block, Table):
        # One line per row, cells separated by " | "
        return '\n'.join(' | '.join(cell.text for cell in row.cells) for row in block.rows)
    return block.text


def _check_unzipped_size(data):
    '''Stop zip bombs: a small .docx that unzips to gigabytes and fills the server's RAM.'''
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            # file_size = the unzipped size in the zip's index. Python's zipfile never unzips
            # more than that, so the sum is a real upper bound.
            unzipped = sum(info.file_size for info in archive.infolist())
    except zipfile.BadZipFile as error:
        raise _file_error('The Word file is damaged or is not a real .docx file.', 'corrupt_file') from error
    if unzipped > settings.DOCX_MAX_UNZIPPED_SIZE:
        raise _file_error('The Word file is too big once unzipped.', 'too_big')


def _file_error(message, code):
    return ValidationError({'file': [message]}, code=code)
