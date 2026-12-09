'''reports/documents.py: the same report as PDF and Word. No database: the report is a dict.

The tests open the files the way a user would (pypdf reads the PDF text, python-docx reads
the Word tables), so they check the content, not just that some bytes came out.'''
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO

from docx import Document
from pypdf import PdfReader

from reports.documents import period_text, product_rows, sales_report_docx, sales_report_pdf, summary_rows

REPORT = {
    'date_from': date(2026, 12, 1),
    'date_to': date(2026, 12, 31),
    'generated_at': datetime(2026, 12, 9, 10, 30, tzinfo=timezone.utc),
    'orders': 3,
    'revenue': Decimal('12345.50'),
    'units_sold': 7,
    'average_order': Decimal('4115.17'),
    'by_status': {'pending': 1, 'canceled': 2, 'approved': 0, 'shipped': 1, 'delivered': 1},
    'products': [
        {'product': 1, 'name': 'iPhone', 'orders': 2, 'units': 3, 'revenue': Decimal('12000.00')},
        {'product': 2, 'name': 'Case & Cover <new>', 'orders': 1, 'units': 4, 'revenue': Decimal('345.50')},
    ],
}
EMPTY = {**REPORT, 'orders': 0, 'revenue': Decimal('0.00'), 'units_sold': 0,
         'average_order': Decimal('0.00'), 'products': [], 'date_from': None, 'date_to': None}


def pdf_text(content):
    return '\n'.join(page.extract_text() for page in PdfReader(BytesIO(content)).pages)


def docx_tables(content):
    document = Document(BytesIO(content))
    return [[[cell.text for cell in row.cells] for row in table.rows] for table in document.tables]


# ---------- the shared rows ----------

def test_summary_rows():
    rows = summary_rows(REPORT)

    assert rows[:5] == [
        ['Measure', 'Value'],
        ['Orders', '3'],
        ['Revenue', '12,345.50'],
        ['Units sold', '7'],
        ['Average order', '4,115.17'],
    ]
    assert ['Canceled orders', '2'] in rows


def test_product_rows():
    assert product_rows(REPORT) == [
        ['Product', 'Orders', 'Units', 'Revenue'],
        ['iPhone', '2', '3', '12,000.00'],
        ['Case & Cover <new>', '1', '4', '345.50'],
    ]


def test_product_rows_when_nothing_sold():
    assert product_rows(EMPTY)[1][0] == 'No sales in this period.'


def test_period_text():
    assert period_text(REPORT).startswith('From 2026-12-01 to 2026-12-31.')
    assert period_text(EMPTY).startswith('All orders.')
    assert period_text({**EMPTY, 'date_from': date(2026, 12, 1)}).startswith('From 2026-12-01.')
    assert period_text({**EMPTY, 'date_to': date(2026, 12, 31)}).startswith('Up to 2026-12-31.')
    assert 'Generated 2026-12-09 10:30 UTC' in period_text(REPORT)


# ---------- PDF ----------

def test_pdf_is_a_pdf_with_the_numbers():
    content = sales_report_pdf(REPORT)

    assert content.startswith(b'%PDF-')             # every PDF file starts with this "magic number"
    text = pdf_text(content)
    assert 'RKO Store sales report' in text
    assert '12,345.50' in text
    assert 'iPhone' in text
    assert 'Case & Cover <new>' in text             # special characters drawn as-is, not as markup


def test_pdf_title_metadata():
    assert PdfReader(BytesIO(sales_report_pdf(REPORT))).metadata.title == 'RKO Store sales report'


def test_pdf_of_an_empty_report():
    assert 'No sales in this period.' in pdf_text(sales_report_pdf(EMPTY))


def test_a_long_product_list_flows_onto_more_pages():
    many = {**REPORT, 'products': [
        {'product': n, 'name': f'Product {n:03}', 'orders': 1, 'units': 1, 'revenue': Decimal('1.00')}
        for n in range(120)
    ]}

    reader = PdfReader(BytesIO(sales_report_pdf(many)))

    assert len(reader.pages) > 1
    assert 'Product 119' in pdf_text(sales_report_pdf(many))


# ---------- Word ----------

def test_docx_is_a_zip_with_the_two_tables():
    content = sales_report_docx(REPORT)

    assert content.startswith(b'PK')                # a .docx is a ZIP of XML files
    summary, products = docx_tables(content)
    assert summary == summary_rows(REPORT)
    assert products == product_rows(REPORT)


def test_docx_title_and_period():
    paragraphs = [p.text for p in Document(BytesIO(sales_report_docx(REPORT))).paragraphs]

    assert paragraphs[0] == 'RKO Store sales report'
    assert paragraphs[1] == period_text(REPORT)


def test_docx_header_row_is_bold():
    table = Document(BytesIO(sales_report_docx(REPORT))).tables[1]

    assert all(run.bold for cell in table.rows[0].cells for run in cell.paragraphs[0].runs)
