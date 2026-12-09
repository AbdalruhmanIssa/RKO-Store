# Turn the sales report dict (reports/services.py) into files: PDF (ReportLab) and Word
# (python-docx). Both are built in memory and returned as bytes: nothing is saved on disk.
#
# The rows are built ONCE (summary_rows / product_rows) and drawn twice, so the PDF and the
# Word file always show the same numbers. Only the drawing code differs.
from io import BytesIO

from docx import Document
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from orders.models import Order

TITLE = 'RKO Store sales report'


def money(value):
    return f'{value:,.2f}'          # 12345.5 -> '12,345.50'


def period_text(report):
    date_from, date_to = report['date_from'], report['date_to']
    if date_from and date_to:
        period = f'From {date_from} to {date_to}'
    elif date_from:
        period = f'From {date_from}'
    elif date_to:
        period = f'Up to {date_to}'
    else:
        period = 'All orders'
    generated = report['generated_at'].strftime('%Y-%m-%d %H:%M UTC')
    return f'{period}. Canceled orders are left out of revenue, units and products. Generated {generated}.'


# Lists of lists of strings: row 0 is the header. Strings only, so both libraries can draw them.
def summary_rows(report):
    rows = [
        ['Measure', 'Value'],
        ['Orders', str(report['orders'])],
        ['Revenue', money(report['revenue'])],
        ['Units sold', str(report['units_sold'])],
        ['Average order', money(report['average_order'])],
    ]
    for status, count in report['by_status'].items():
        rows.append([f'{Order.Status(status).label} orders', str(count)])
    return rows


def product_rows(report):
    rows = [['Product', 'Orders', 'Units', 'Revenue']]
    for p in report['products']:
        rows.append([p['name'], str(p['orders']), str(p['units']), money(p['revenue'])])
    if not report['products']:
        rows.append(['No sales in this period.', '', '', ''])
    return rows


# ---------- PDF (ReportLab "platypus": a list of blocks that flow onto pages) ----------

def sales_report_pdf(report):
    buffer = BytesIO()                                  # an in-memory file (= MemoryStream)
    pdf = SimpleDocTemplate(buffer, pagesize=A4, title=TITLE)
    styles = getSampleStyleSheet()
    # Paragraph text is a small XML markup: only fixed text goes in Paragraphs here.
    # Table cells are plain strings, so a product named "A & B <new>" is drawn as-is.
    blocks = [
        Paragraph(TITLE, styles['Title']),
        Paragraph(period_text(report), styles['Normal']),
        Spacer(1, 12),
        Paragraph('Summary', styles['Heading2']),
        _pdf_table(summary_rows(report)),
        Spacer(1, 12),
        Paragraph('Sales by product', styles['Heading2']),
        _pdf_table(product_rows(report)),
    ]
    pdf.build(blocks)                                   # lays out the pages and writes the bytes
    return buffer.getvalue()


def _pdf_table(rows):
    table = Table(rows, hAlign='LEFT', repeatRows=1)    # repeatRows: header again on each new page
    table.setStyle(TableStyle([
        # (column, row) ranges; -1 = last
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('BACKGROUND', (0, 0), (-1, 0), colors.lightgrey),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('ALIGN', (1, 0), (-1, -1), 'RIGHT'),           # numbers right-aligned
    ]))
    return table


# ---------- Word (.docx) ----------

def sales_report_docx(report):
    document = Document()                               # a new, empty .docx
    document.add_heading(TITLE, level=0)                # level 0 = the "Title" style
    document.add_paragraph(period_text(report))
    document.add_heading('Summary', level=1)
    _docx_table(document, summary_rows(report))
    document.add_heading('Sales by product', level=1)
    _docx_table(document, product_rows(report))
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _docx_table(document, rows):
    table = document.add_table(rows=0, cols=len(rows[0]))
    table.style = 'Table Grid'                          # a built-in Word style with borders
    for row in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, row):
            cell.text = value
    for cell in table.rows[0].cells:                    # bold header
        for run in cell.paragraphs[0].runs:
            run.bold = True
    return table
