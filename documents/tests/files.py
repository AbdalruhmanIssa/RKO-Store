'''Builds real PDF and Word files in memory for the documents tests.

Real bytes, not fakes: the service opens them with pypdf / python-docx, the same way it
opens a user's upload. Nothing is written to disk.'''
import zipfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from docx import Document
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

PDF_TYPE = 'application/pdf'
DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'


def upload(name, data, content_type='application/octet-stream'):
    '''An uploaded file, like the one DRF hands to the serializer (= IFormFile).'''
    return SimpleUploadedFile(name, data, content_type=content_type)


def pdf_bytes(*page_texts):
    '''One page per argument. An empty string makes a page with no text layer: what a
    scanned page looks like to pypdf.'''
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    for text in page_texts:
        if text:
            pdf.drawString(72, 750, text)
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def scanned_pdf_bytes(text):
    '''A PDF whose only page is a picture of `text`: no text layer, so only OCR can read it.'''
    image = Image.new('RGB', (1600, 300), 'white')
    ImageDraw.Draw(image).text((40, 100), text, fill='black', font=ImageFont.load_default(size=80))

    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.drawImage(ImageReader(image), 36, 600, width=520, height=98)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def encrypted_pdf_bytes():
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.encrypt('secret')
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def docx_bytes(paragraphs=(), table=None):
    '''Paragraphs first, then the table (a list of rows, each a list of cell texts).'''
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table:
        word_table = document.add_table(rows=len(table), cols=len(table[0]))
        for row, values in zip(word_table.rows, table):
            for cell, value in zip(row.cells, values):
                cell.text = value
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def zip_bytes():
    '''A valid zip that is not a Word file: starts with the same bytes as a .docx.'''
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('notes.txt', 'just a zip')
    return buffer.getvalue()
