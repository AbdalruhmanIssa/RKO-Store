# Phase 2 summary: Brand (model + media, customer API, admin API with uploads)

Finished 2026-12-03, in 3 steps. 32 new tests (58 in total). This ticks the second Phase 2 box in `PLAN.md`.

Brand is Category plus one image. The image is what made it worth a whole summary: uploads, media settings, validation and deleting files.

## Commits

| Commit | Step |
| --- | --- |
| `6fa0239` | 1: `Brand` model with `main_image`, media settings, Django admin |
| `36b3695` | 2: read-only Brand API for customers |
| (yours) | 3: admin Brand API with image upload and file cleanup; Category test files renamed |

## The finished endpoints

| Request | Who | Result |
| --- | --- | --- |
| `GET /api/brands/` | Anyone | Active brands only, `{id, name, main_image}`, sorted by name; `main_image` is a full URL |
| `GET /api/brands/<id>/` | Anyone | 200 if active, 404 if inactive |
| `POST /api/brands/` | Anyone | 405, read-only |
| `GET /api/admin/brands/` | Admin / SuperAdmin | All brands, with `status` and timestamps |
| `POST /api/admin/brands/` (multipart) | Admin / SuperAdmin | 201. No image → 400 `required`; not an image → 400 `invalid_image`; duplicate name → 400 `unique`; `status` in the body is ignored |
| `PATCH /api/admin/brands/<id>/` (JSON or multipart) | Admin / SuperAdmin | 200; a new image **deletes the old file** |
| `DELETE /api/admin/brands/<id>/` | Admin / SuperAdmin | 204; **the image file is deleted too** |
| `PATCH /api/admin/brands/<id>/toggle-status/` | Admin / SuperAdmin | 200, status flipped |
| Any admin URL | Anonymous or customer | 403 |

## Where everything lives

```text
config/settings.py        MEDIA_URL = 'media/', MEDIA_ROOT = BASE_DIR / 'media'
config/urls.py            urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)   (dev only)
conftest.py               media_root (autouse: settings.MEDIA_ROOT = tmp_path)
                          make_image (factory: real 1x1 PNG SimpleUploadedFile)
catalog/
    models.py             Brand(BaseModel): name unique, main_image = ImageField(upload_to='brands/'), ordering
    migrations/0002_brand.py
    admin.py              BrandAdmin (list_display incl. main_image, list_filter, search_fields)
    serializers.py        BrandSerializer {id, name, main_image}
                          AdminBrandSerializer {+ status, created_at, updated_at}, status read-only
    services.py           delete_brand(brand), update_brand(brand, data)
    views.py              BrandViewSet (ReadOnly, .active(), AllowAny)
                          AdminBrandViewSet (ModelViewSet, IsAdminRole, perform_destroy / perform_update, toggle_status)
    urls.py               'brands' + 'admin/brands'
    tests/
        test_models.py            + 5 Brand tests
        test_brand_api.py         7 customer API tests
        test_admin_brand_api.py   16 admin API tests
        test_services.py          4 service tests
        test_category_api.py, test_admin_category_api.py   (renamed from test_api.py, test_admin_api.py)
media/                    uploaded files; in .gitignore
```

## How an upload travels

```
POST /api/admin/brands/   multipart: name=Nike, main_image=<my logo.png>
  MultiPartParser         form fields + the file → request.data   (= [FromForm] + IFormFile)
  IsAdminRole             role Admin/SuperAdmin → OK, otherwise 403
  AdminBrandSerializer    ImageField opens the bytes with Pillow → 400 invalid_image / required; name unique → 400
  serializer.save()       Brand(...).save():
                            1. file name from the upload:        'my logo.png'
                            2. cleaned (get_valid_name):         'my_logo.png'
                            3. upload_to folder added:           'brands/my_logo.png'
                            4. storage.save: clash → suffix, bytes written under MEDIA_ROOT
                            5. final path stored in the column, then INSERT
  response                main_image → request.build_absolute_uri(file.url) → 'http://127.0.0.1:8000/media/brands/my_logo.png'
```

AY Shop did steps 1–5 by hand in `FileService.UploadAsync` (with a Guid name) and hard-coded the host in `MainImageURL`.

---

## Step 1: The model and media

### Decisions
- **`name`** is the same as Category's: `CharField(max_length=100, unique=True)`.
- **`main_image` is required** (`blank` stays `False`). AY Shop's `MainImage` was a non-nullable string. **No `null=True`**: file fields store `''` for "no file", never NULL.
- **No shared abstract `NamedModel`** for Category + Brand. Two similar models aren't enough reason to abstract.

### `ImageField` = string column + `IFileService`

| Layer | What it is |
| --- | --- |
| Database | `main_image varchar(100) NOT NULL` that holds the path relative to `MEDIA_ROOT`, e.g. `brands/logo.png`. The bytes are never in Postgres. |
| On save | the storage writes the file under `MEDIA_ROOT/upload_to/` (= `FileService.UploadAsync`) |
| On read | `brand.main_image` is an `ImageFieldFile`, not a string |

`ImageField` is a `FileField` that also checks the file is a real image, so it needs **Pillow** (`fields.E210` without it).

### `brand.main_image` is an object, `.name` is the string

| Expression | Type | Example |
| --- | --- | --- |
| `brand.name` | `str` (your field) | `'Nike'` |
| `brand.main_image` | `ImageFieldFile` | — |
| `brand.main_image.name` | `str`, the raw DB value | `'brands/logo.png'` |
| `brand.main_image.url` | `str` | `'/media/brands/logo.png'` |
| `brand.main_image.path` | `str`, the full disk path | `'C:\dev\RKO-Store\media\brands\logo.png'` |
| `brand.main_image.storage` | the storage object | — |

`.name` is built into Django's file classes. An empty file is falsy and its `.name` is `''`.

### `MEDIA_*` vs `STATIC_*`
- `STATIC_*` holds files **you** ship (CSS, JS, admin assets).
- `MEDIA_ROOT` / `MEDIA_URL` are for files **users upload** (= `wwwroot/images` + its URL path).
- The dev server only serves media through `urlpatterns += static(...)`. That returns nothing when `DEBUG=False`. In production, nginx or S3 serves files.

### File names
- Django takes the uploaded file's own name, cleans it (spaces → `_`, strips `../`), adds `upload_to`, and adds a random suffix on a clash (`logo_aB3xY9z.png`). That replaces AY Shop's `Guid.NewGuid()`.
- The client's file name is untrusted input, like `IFormFile.FileName`. Django cleans it.
- For Guid names, `upload_to` can be a function `(instance, filename) → path`. Not used here.

### Model validation is not database validation (again)
`Brand.objects.create(name='X')` succeeds with no image and stores `''`. `blank=False` and "is it a real image" are checked by **forms and serializers**, not by `.save()` or Postgres. The admin form refuses it; the model doesn't.

### Testing files without touching `media/`
- `SimpleUploadedFile(name, bytes, content_type)` is an in-memory upload (`IFormFile` from a `MemoryStream`). The model doesn't look inside the file, so for model tests the bytes can be anything.
- The **`media_root` fixture** (`autouse=True`) sets `settings.MEDIA_ROOT = tmp_path`. Every test writes to its own temp folder, and nothing lands in the real `media/`. It works because storage re-reads `MEDIA_ROOT` when pytest-django's `settings` fixture changes it.

---

## Step 2: The customer read-only API

Same shape as Category: `BrandSerializer` (`id, name, main_image`), `BrandViewSet(ReadOnlyModelViewSet)` with `.active()` + `AllowAny`, `router.register('brands', ..., basename='brand')`.

### How DRF turns an image into JSON

| Serializer created... | `main_image` output |
| --- | --- |
| with the request in its context (any viewset) | `http://127.0.0.1:8000/media/brands/logo.png` (`request.build_absolute_uri(file.url)`) |
| without a request (shell, a service) | `/media/brands/logo.png` |
| file is empty | `null` |

- A viewset's `get_serializer()` adds `{'request', 'view', 'format'}` to the context automatically. If you create a serializer yourself, pass `context={'request': request}`.
- The host comes from the incoming request, so nothing is hard-coded. That replaces AY Shop's `[JsonIgnore] MainImage` + `MainImageURL => "https://localhost:7101/images/..."`.
- In tests the host is `testserver`: `'http://testserver/media/' + brand.main_image.name`.
- **The JSON key is `main_image`**, the same name for reading (a URL) and writing (a file).

---

## Step 3: The admin API, uploads and file cleanup

### Uploads
- JSON can't carry a file, so uploads are **`multipart/form-data`** (`[FromForm]` + `IFormFile`). DRF's default parsers already include `MultiPartParser`, so no setup is needed.
- In tests, `TEST_REQUEST_DEFAULT_FORMAT = 'json'`, so upload requests need **`format='multipart'`**.
- Postman: Body → **form-data**, with the key's type set to **File**.
- **Create needs no service.** The serializer reads the upload and the model saves it.

### Real image validation
- The serializer's `ImageField` opens the bytes with Pillow. `b'not an image'` with `content_type='image/png'` → 400. The client can claim any content type, which is why the bytes are checked.
- So API tests need real image bytes. The **`make_image` fixture** builds a 1×1 PNG:
  `io.BytesIO()` (= `MemoryStream`) → `Image.new('RGB', (1, 1)).save(buffer, format='PNG')` → `buffer.getvalue()` → `SimpleUploadedFile(name, image_bytes, content_type='image/png')`.
- It's a **factory fixture**: it returns a function, so one test can create several fresh files (`make_image()`, `make_image('new.png')`). An uploaded file is consumed when it's saved.

### Assert on error codes, not messages
- `response.data` on a 400 is `{field: [ErrorDetail, ...]}`, like `ModelState` errors.
- Each `ErrorDetail` is a string with a `.code`: `required`, `invalid_image`, `unique`.
- Assert `response.data['main_image'][0].code == 'invalid_image'`, not the English text, which changes with translation and upgrades.
- A key is only present if that field failed. A missing key gives a `KeyError`, not `False`.

### Django never deletes files
When a row is deleted, or its file field gets a new file, the old file **stays on disk**. Django can't know whether the transaction will roll back or whether another row uses the same file. The result is orphan files that keep growing and stay publicly reachable. AY Shop had the same problem.

| Option | Verdict |
| --- | --- |
| `post_delete` signal | hidden: nobody reading the view knows it runs |
| `django-cleanup` package | same hidden behaviour; ask the team |
| **service function** | explicit, testable without HTTP, fits "rules in services.py" ✓ |

### `catalog/services.py`

```python
def delete_brand(brand):
    # remember the path and storage → delete the row → then the file (if there was one)

def update_brand(brand, data):
    # remember the old path → setattr each field from data → save() → if there was an old file
    # and the path changed, delete the old file → return brand
```

- **Order: row first, then file.** If the row delete fails (later a `Product` may protect its brand), the file is still there. The other order can leave a row pointing to a missing file.
- **Update: save first, then delete the old file.** If `save()` fails, the brand and its old file are untouched.
- **`if image_name:` guard:** a brand without an image has `.name == ''`, and `storage.delete('')` raises `ValueError`.
- **`!= old_name` guard:** a name-only update keeps the same path, so the logo must not be deleted.
- `setattr(brand, 'name', 'X')` is `brand.name = 'X'` with the field name as a string (= `PropertyInfo.SetValue`).
- `data` is a plain dict: in tests you build it, and from the API it's `serializer.validated_data`.

### Wiring: `perform_destroy` / `perform_update`
`ModelViewSet.destroy()` and `.update()` already do the HTTP work: find the object (404), validate (400), build the response. They call small **hook** methods for the actual save or delete. Defining a method with the same name replaces DRF's (= a C# `override`):

```python
def perform_destroy(self, instance):          # default: instance.delete()
    catalog_services.delete_brand(instance)

def perform_update(self, serializer):         # default: serializer.save()
    serializer.instance = catalog_services.update_brand(serializer.instance, serializer.validated_data)
```

- DRF **ignores** what `perform_*` returns. The response is built from `serializer.instance`, so assign the result to it.
- `catalog.services` is imported as `catalog_services`, because `views.py` already imports `common.services` (for `toggle_status`).

### Testing it
- **Service tests** (`test_services.py`) call the functions directly, with no HTTP: they prove the **logic**.
- **API tests** call the same behaviour through the endpoint: they prove the **wiring** (view → service).
- **Remember values before the Act:** after `.delete()`, `brand.id` becomes `None`; after an update, `brand.main_image` points to the new file.
- **Sanity asserts** (`assert storage.exists(name)` before deleting) prove the file was there to begin with, so "it's gone afterwards" means something.
- `brand.refresh_from_db()` is needed when the **view** changed the row: the test's `brand` is a separate Python object.

---

## `objects.create` vs `data` + `client.post`

| | `Brand.objects.create(...)` | `data = {...}` + `client.post(url, data, ...)` |
| --- | --- | --- |
| What it is | a saved model object | a request body (what a client sends) |
| Goes through | the database only | URL → permissions → serializer → database |
| Validation | none | yes (400s happen here) |
| Returns | `Brand` | `Response` (`status_code`, `data`) |
| .NET | `_context.Brands.Add(...)` | `HttpClient.PostAsync(...)` with a DTO |
| In a test | **Arrange**: data that must already exist | **Act**: the thing you're testing |

Ask: "what must already be in the database for this request to make sense?" Create only that. The body of `.post()` is always a plain dict, never a model object.

## Exact values vs behaviour
- You control the value (`'Adidas'`) → assert `==` exactly. `!= old` accepts anything that changed.
- The system may transform it (file paths, generated ids, timestamps) → assert the part you control (`startswith('brands/new')`, `'brands/new' in url`) plus the behaviour (exists / doesn't exist).

---

## Mistakes made along the way, and the lessons

| What happened | Lesson |
| --- | --- |
| `MADIA_URL` in settings, no error | Unknown setting names are silently ignored. Check spelling against the docs |
| `def _str_` | Python only calls the exact dunder name `__str__`; a typo is just an unused method (C# `override` would catch it) |
| Field named `image`, test used `main_image` | Model keyword arguments must match field names exactly → `TypeError` |
| `upload_to='media/'` | `upload_to` is a folder **inside** `MEDIA_ROOT` → it would give `media/media/` |
| Copied the `Author` example literally: `brand.photo`, `photo_name` vs `brand_name` | Translate every name from an example. One variable must have one name everywhere (`NameError` only shows when the line runs) |
| `from django.templatetags import static` → "'module' object is not callable" | Two different `static`s. URL helper: `from django.conf.urls.static import static` |
| `from config import settings` | Always `from django.conf import settings`: the active settings, including test overrides |
| `static(...)` called but not added to `urlpatterns` | It **returns** patterns; use `urlpatterns += static(...)` (like LINQ returning a new sequence) |
| `SimpleUploadedFile` built but not passed to `create()` | Building the input isn't using it |
| `io.BytesIO().Image.new(...).save(buffer)` | Chaining only works when each call returns the object; `save()` returns `None` |
| `b'bytes'` instead of the variable; a variable named `bytes` | Quotes make a literal value. Don't shadow built-ins (`bytes`, `str`, `list`, `id`) |
| `@pytest.main.django_db` | Markers are `pytest.mark.*`; `pytest.main` runs pytest |
| `reverse('Brand-list')` | URL names are case-sensitive (`brand-list`) |
| `create` + GET in a "without image" test → 200 | The Act was in Arrange; `create` skips validation |
| `client.post(url, brand)` → "Brand is not JSON serializable" | The body is a dict of what a client sends, never a model object |
| Expected `invalid_image` for a missing image; `KeyError: 'main_image'` on duplicate name | Missing ≠ invalid (`required` vs `invalid_image`); only failing fields appear in `response.data` |
| `make_image()` used without being a parameter → `NameError` | Fixtures only exist in a test as parameters |
| `== 200` for a create | Create returns 201 |
| `status == ACTIVE == ACTIVE` | Python **chains** comparisons (`a == b and b == c`), so the extra part is silently true |
| `assert not storage.exists(old_name)` in a "keeps image" test | A reversed assert passes for the bug and fails for the fix. Break-it checks catch this |
| `storage.exists(brand.name)` | `brand.name` is `'Adidas'`, not a path; files use `brand.main_image.name` |
| `storage.delete(brand.main_image)` → `TypeError: join() argument must be str...` | Storage takes the path string: `.name` |
| `for brand, val in data.items()` | A loop variable with the same name replaces your object (`'str' has no attribute 'save'`) |
| `return` in `perform_update` | DRF ignores it; set `serializer.instance` |
| A half-written line (`brand=`) stopped all tests | A syntax or import error in one test file interrupts the **whole** run during collection |

## Python and pytest details learned

- **Factory fixtures:** a fixture that returns an inner function. `return _make_image` (no `()`) hands back the function itself.
- `autouse=True` applies a fixture to every test. pytest-django's `settings` overrides settings for one test, and `tmp_path` is a fresh temp folder per test.
- `format='multipart'` on `APIClient` requests; `pytest -s` shows `print()` output.
- `setattr(obj, 'field', value)` sets an attribute by name.
- `pass` is an empty body (like `{}`).
- Empty containers, empty strings and empty `FieldFile`s are falsy.
- `lst += other` extends a list in place (`AddRange`).
- Imports can bring in a module or a function with the same name. Check which one the docs use.
- PEP 8: spaces around `=` and after commas, two blank lines between top-level definitions, 4-space indents, no trailing whitespace.

## Commands

```bash
python manage.py makemigrations catalog
python manage.py sqlmigrate catalog 0002      # main_image is varchar(100) NOT NULL
python manage.py migrate
python manage.py makemigrations --check
python manage.py shell                        # b.main_image, .name, .url, .path; BrandSerializer(b).data
pytest -q
pytest -q -s path/to/test_file.py             # with print() output
```

## Coming later (things to remember)

- **The Django admin bypasses `delete_brand`.** Deleting a brand in `/admin/` (or bulk delete) calls `.delete()` directly, so its file stays. Fix it later by overriding `BrandAdmin.delete_model` / `delete_queryset` to call the service, or accept it for admin-only use.
- **`Product.brand` `on_delete`:** with `PROTECT`, deleting a brand that has products raises an error. `delete_brand` already deletes the row before the file, so the logo survives a failed delete. Decide in the Product step.
- **Stricter cleanup:** delete files in `transaction.on_commit(...)` so a rolled-back transaction never loses a file (Phase 5.5).
- **Upload limits:** no max file size or dimensions yet (`DATA_UPLOAD_MAX_MEMORY_SIZE`, a custom validator).
- **Guid file names:** `upload_to` as a function, if the team prefers it.
- **Production media:** nginx or S3 (`django-storages`), never `static()`.
- **Third copy of admin CRUD + toggle-status** arrives with Product. That's when a shared `ToggleStatusMixin` in `common` makes sense.
- **401 instead of 403** for anonymous requests once JWT arrives (Phase 3).
- **Open questions to answer:** why the row is deleted before the file; why `main_image` is relative in the shell but absolute in the API.
- **Questions for the team:** services for every write, or only those with rules? Signals or explicit services for side effects? `django-cleanup`?
