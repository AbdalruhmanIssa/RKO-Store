'''The report endpoints (IsAdminRole: anonymous 401, customer 403).

GET /api/admin/reports/sales/        JSON
GET /api/admin/reports/sales/pdf/    PDF download
GET /api/admin/reports/sales/docx/   Word download
?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD on all three (optional, inclusive).'''
from decimal import Decimal
from io import BytesIO

import pytest
from django.urls import reverse
from docx import Document

JSON_URL = '/api/admin/reports/sales/'
PDF_URL = '/api/admin/reports/sales/pdf/'
DOCX_URL = '/api/admin/reports/sales/docx/'
DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
ALL_URLS = [JSON_URL, PDF_URL, DOCX_URL]


def test_url_names():
    assert reverse('admin-report-sales') == JSON_URL
    assert reverse('admin-report-sales-pdf') == PDF_URL
    assert reverse('admin-report-sales-docx') == DOCX_URL


@pytest.mark.django_db
@pytest.mark.parametrize('url', ALL_URLS)
def test_anonymous_gets_401(api_client, url):
    assert api_client.get(url).status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize('url', ALL_URLS)
def test_customer_gets_403(customer_client, url):
    assert customer_client.get(url).status_code == 403


@pytest.mark.django_db
def test_json_report(admin_api_client, make_order, make_product):
    make_order(lines=[(make_product(name='iPhone', price=Decimal('100.00')), 2)])

    response = admin_api_client.get(JSON_URL)

    assert response.status_code == 200
    body = response.json()
    assert body['orders'] == 1
    assert body['revenue'] == '200.00'
    assert body['units_sold'] == 2
    assert body['date_from'] is None
    assert body['by_status']['pending'] == 1
    assert body['products'] == [{'product': body['products'][0]['product'], 'name': 'iPhone',
                                 'orders': 1, 'units': 2, 'revenue': '200.00'}]


@pytest.mark.django_db
def test_json_report_with_a_period(admin_api_client):
    response = admin_api_client.get(JSON_URL, {'date_from': '2026-12-01', 'date_to': '2026-12-31'})

    assert response.status_code == 200
    assert (response.data['date_from'], response.data['date_to']) == ('2026-12-01', '2026-12-31')


@pytest.mark.django_db
def test_pdf_download(admin_api_client, make_order, make_product):
    make_order(lines=[(make_product(name='iPhone'), 1)])

    response = admin_api_client.get(PDF_URL)

    assert response.status_code == 200
    assert response['Content-Type'] == 'application/pdf'
    assert response['Content-Disposition'].startswith('attachment; filename="sales-report-')
    assert response['Content-Disposition'].endswith('.pdf"')
    assert response.content.startswith(b'%PDF-')


@pytest.mark.django_db
def test_docx_download(admin_api_client, make_order, make_product):
    make_order(lines=[(make_product(name='iPhone'), 1)])

    response = admin_api_client.get(DOCX_URL)

    assert response.status_code == 200
    assert response['Content-Type'] == DOCX_TYPE
    assert response['Content-Disposition'].endswith('.docx"')
    products_table = Document(BytesIO(response.content)).tables[1]
    assert products_table.rows[1].cells[0].text == 'iPhone'


@pytest.mark.django_db
@pytest.mark.parametrize('url', ALL_URLS)
def test_a_bad_date_is_a_json_400_on_every_url(admin_api_client, url):
    response = admin_api_client.get(url, {'date_from': '2026-13-01'})

    assert response.status_code == 400
    assert response['Content-Type'] == 'application/json'
    assert 'date_from' in response.json()


@pytest.mark.django_db
def test_date_from_after_date_to_is_400(admin_api_client):
    response = admin_api_client.get(JSON_URL, {'date_from': '2026-12-31', 'date_to': '2026-12-01'})

    assert response.status_code == 400
    assert response.data['date_to'][0].code == 'invalid_period'


@pytest.mark.django_db
def test_an_unknown_file_type_is_404(admin_api_client):
    assert admin_api_client.get('/api/admin/reports/sales/xlsx/').status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize('url', ALL_URLS)
def test_reports_are_read_only(admin_api_client, url):
    assert admin_api_client.post(url, {}).status_code == 405
