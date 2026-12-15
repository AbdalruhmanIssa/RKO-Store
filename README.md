# RKO Store API

[![tests](https://github.com/AbdalruhmanIssa/RKO-Store/actions/workflows/tests.yml/badge.svg)](https://github.com/AbdalruhmanIssa/RKO-Store/actions/workflows/tests.yml)

An e-commerce REST API built with **Django REST Framework** and **PostgreSQL**: catalog, JWT auth, cart, cash-on-delivery checkout, order tracking, product reviews, user management, sales reports in PDF and Word, text extraction from uploaded PDF and Word files (with OCR for scans), and background jobs with Celery.

It's a rebuild of my ASP.NET Core project [AY Shop](https://github.com/AbdalruhmanIssa/AY_Shop), made to learn Django the way my team works: test-first with pytest, one app per domain, and business rules in services.

**API docs:** [rko-store-api.docs.buildwithfern.com](https://rko-store-api.docs.buildwithfern.com/rko-store-api) (every endpoint, with who can call it, what to send, and the errors you can get). When the server runs locally, Swagger is at `/api/docs/` and ReDoc at `/api/redoc/`.

![Swagger UI of the RKO Store API](docs/images/swagger.png)

---

## Features

- **Accounts:** register, log in with email (JWT access + refresh tokens), profile, and password reset by email link. Roles: customer, admin, super admin.
- **User management:** admins list, search and filter users, and block or unblock them. A blocked user's tokens stop working on the next request. You can only manage users below your own role, and only a super admin can make someone an admin.
- **Catalog:** categories, brands and products with images. Customers see only active items; admins manage everything and switch items on and off. Products support search, filters (category, brand, price range), ordering and pagination.
- **Cart:** one line per product, stock checked on every change, and prices worked out from the current price and discount when the cart is read.
- **Reviews:** a customer can rate a product (1 to 5, with an optional comment) once its order has been delivered, one review per product. The product's average rate and review count are recalculated after each review, and products can be sorted by rate.
- **Orders:** checkout turns the cart into an order in one database transaction. Prices are copied onto the order, stock goes down, and the cart is emptied; if anything fails, nothing is saved. Orders move through `pending → approved → shipped → delivered`, and canceling puts the stock back.
- **Reports:** a sales report for any date range as JSON, PDF or Word (.docx): totals, orders by status, and sales per product.
- **Background jobs:** Celery with a Redis broker. The order confirmation email is sent by a worker after the order is saved, with retries if the mail server is down.
- **Scheduled jobs (Celery Beat):** every hour, orders left pending for 24 hours are canceled and their stock is put back. Every Monday, the admins get last week's sales report by email, with the PDF and Word files attached.
- **Document text extraction:** upload a PDF or Word (.docx) file and get its text back as JSON. Nothing is saved. PDF pages with no text layer (scans) are read with OCR (Tesseract), and the reply says how each page was read.
- **File storage:** uploads go to the local `media/` folder, or to any S3-compatible storage ([Garage](https://garagehq.deuxfleurs.fr/) in development) when it's configured in `.env`.

## Tech stack

| | |
|---|---|
| Language / framework | Python, Django 6.1, Django REST Framework |
| Database | PostgreSQL 16 (Docker) |
| Auth | JWT (djangorestframework-simplejwt) |
| Background jobs | Celery 5 + Redis, Celery Beat for scheduled jobs |
| Documents | ReportLab (PDF), python-docx (Word), pypdf (PDF text) |
| OCR | Tesseract (pytesseract), pypdfium2 to render PDF pages |
| API docs | drf-spectacular (OpenAPI 3, Swagger UI, ReDoc) |
| Storage | django-storages (S3-compatible) |
| Tests | pytest, pytest-django, pytest-cov |

## Project structure

One Django app per business domain. Views and serializers stay thin; the rules live in each app's `services.py`.

```
accounts/   users, roles, JWT login, profile, password reset, user management
catalog/    categories, brands, products, images, filters
cart/       cart lines and totals
orders/     checkout, order status changes, Celery tasks (email, stale-order cancel)
reviews/    product reviews and the average rate
reports/    sales report: queries, PDF and Word builders, weekly email task
documents/  text extraction from uploaded PDF and Word files, OCR fallback
common/     shared base model, permissions, pagination, error handler
config/     settings, URLs, Celery app
docs/       learning plan and phase notes
```

## A few things worth a look

- **Checkout under concurrency:** product rows are locked with `select_for_update()`, always in the same order to avoid deadlocks. A threaded test has two customers race for the last item and checks that exactly one wins and the other gets a clean `400`.
- **Rollback is tested:** a test breaks the last step of checkout on purpose and checks that the order, the stock and the cart are all unchanged.
- **Emails after commit:** the email task is queued with `transaction.on_commit`, so a worker never looks for an order that might still be rolled back.
- **Scheduled jobs are safe to run twice:** the stale-order job cancels through the same service as a customer, under a row lock. An order an admin approves at that moment is skipped, and running the job again changes nothing.
- **Uploads are checked by content, not by name:** a file's first bytes must match its extension, so a renamed file is rejected. A damaged or password-protected file gets a clear `400`, not a `500`, and a `.docx` (a zip archive) is refused if it would unzip to more than 50 MB, which stops zip bombs.
- **OCR only where it's needed:** each PDF page is read from its text layer first, and only pages with no text go through OCR, up to 5 per file. If Tesseract isn't installed, those pages come back empty with a warning instead of failing the request.
- **Permissions on the object, not just the endpoint:** user management uses a DRF object permission that compares the caller's role with the target's, so an admin gets a `403` for another admin or a super admin, and nobody can block themselves or change their own role.
- **Query counts:** list endpoints are tested to run a fixed number of SQL queries (no N+1).
- **The API schema is tested:** the OpenAPI schema is generated and validated in the test suite, with zero warnings.
- **CI:** GitHub Actions runs every test on each push, against a real PostgreSQL 16 and Tesseract, and fails if a model change has no migration.

## Running it locally

You need Python 3.12+, Docker, and Git.

```powershell
git clone https://github.com/AbdalruhmanIssa/RKO-Store.git
cd RKO-Store
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill in `.env` (at least `SECRET_KEY` and the database password), then start PostgreSQL and Redis:

```powershell
docker run -d --name rko-db -e POSTGRES_PASSWORD=change-me -e POSTGRES_DB=rko_store -p 127.0.0.1:5432:5432 -v rko-db-data:/var/lib/postgresql/data postgres:16
docker run -d --name rko-redis --restart unless-stopped -p 127.0.0.1:6379:6379 redis:7
```

Create the tables and an account for the Django admin:

```powershell
python manage.py migrate
python manage.py createsuperuser
```

New accounts are customers. To use the admin endpoints, open `http://127.0.0.1:8000/admin/` and set your user's role to **Super Admin** (or **Admin**). After that, a super admin can promote other users with `PATCH /api/admin/users/{id}/role/`.

Run the API, the Celery worker and Celery Beat, each in its own terminal:

```powershell
python manage.py runserver
celery -A config worker -l info --pool=solo
celery -A config beat -l info
```

`--pool=solo` is needed on Windows only. Beat is only needed for the scheduled jobs. To run one now instead of waiting, use `celery -A config call orders.tasks.cancel_stale_orders` (or `reports.tasks.send_weekly_sales_report`). Without `MAIL_PASSWORD` in `.env`, emails are printed in the terminal instead of being sent.

**OCR (optional):** reading scanned PDFs needs [Tesseract](https://github.com/tesseract-ocr/tesseract), a separate program. On Windows:

```powershell
winget install --id tesseract-ocr.tesseract -e
```

Then set `TESSERACT_CMD` in `.env` to the full path of `tesseract.exe` (winget puts it under `C:/Users/<you>/AppData/Local/Tesseract-OCR/`). To read other languages, add their `.traineddata` files to Tesseract's `tessdata` folder and set `OCR_LANGUAGES`, for example `eng+ara`. Without Tesseract, everything else works and scanned pages come back empty.

## Tests

```powershell
pytest -q
```

About 740 tests, covering 99% of the app code (`pytest --cov`). They need the PostgreSQL container but never Redis: Celery tasks run inside the test process. Tests marked `garage` talk to a real Garage server and are skipped unless `S3_ENDPOINT_URL` is set (`pytest -m garage` runs only those). Tests marked `ocr` run the real Tesseract program and are skipped when it isn't installed; the other OCR tests replace it with a fake.

## Endpoints

| Area | Endpoints | Who |
|---|---|---|
| Auth | `POST auth/register/`, `auth/login/`, `auth/refresh/`, `auth/password/forgot/`, `auth/password/reset/`; `GET/PATCH auth/me/` | anyone / logged in |
| Catalog | `GET products/` (also `?ordering=-rate`), `products/{id}/`, `categories/`, `brands/` | anyone |
| Reviews | `GET products/{id}/reviews/` | anyone |
| | `POST products/{id}/reviews/` (`rate` 1–5, `comment`) | customer who received it |
| Catalog admin | CRUD on `admin/categories/`, `admin/brands/`, `admin/products/`, plus `toggle-status/` and image delete | admin |
| Cart | `GET/POST cart/`, `PATCH/DELETE cart/{id}/`, `DELETE cart/clear/` | customer |
| Orders | `POST orders/` (checkout), `GET orders/`, `GET orders/{id}/`, `POST orders/{id}/cancel/` | customer |
| Orders admin | `GET admin/orders/?status=`, `GET admin/orders/{id}/`, `PATCH admin/orders/{id}/status/` | admin |
| Reports | `GET admin/reports/sales/`, `sales/pdf/`, `sales/docx/` | admin |
| Users admin | `GET admin/users/?role=&is_active=&search=`, `GET admin/users/{id}/`, `POST admin/users/{id}/block/`, `POST admin/users/{id}/unblock/` | admin, on users below their role |
| | `PATCH admin/users/{id}/role/` (`customer` or `admin`) | super admin |
| Documents | `POST admin/documents/extract-text/` (multipart, field `file`: a `.pdf` or `.docx` up to 5 MB) | admin |

All paths start with `/api/`. The [API docs](https://rko-store-api.docs.buildwithfern.com/rko-store-api) have the details.

## Status

- [x] Project setup, catalog, auth, cart
- [x] Orders with cash on delivery
- [x] Sales reports (JSON, PDF, Word) and Swagger docs
- [x] S3-compatible file storage (Garage)
- [x] Celery: order emails in a background task, hourly cancel of stale orders, weekly sales report by email
- [x] Text extraction from PDF and Word uploads, with OCR for scanned pages
- [x] Product reviews and user management
- [x] GitHub Actions running the tests on every push

## How this was built

This is a learning project. I'm a .NET developer (ASP.NET Core, EF Core) learning Django REST Framework for a new role, so I rebuilt my own C# project feature by feature, following the plan in [docs/PLAN.md](docs/PLAN.md). My notes for each phase are in [docs/notes/](docs/notes/).

I used [Claude Code](https://claude.com/claude-code), an AI coding assistant, as a tutor: it explained Django concepts by comparing them with .NET, reviewed my code, and helped me with code.