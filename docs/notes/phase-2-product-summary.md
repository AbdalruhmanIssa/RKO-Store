# Phase 2 summary: Product + ProductImage (models, customer API, admin API, filtering, pagination)

Finished 2026-12-06. 92 new tests (150 in total). This ticks the last Phase 2 boxes in `PLAN.md`, so **Phase 2 is done**.

Product is the first model that pulls in everything else: two FKs, a reverse FK (images), money, a computed field, several files per row, query performance, and list features (search, filter, order, paginate).

## Commits

| Commit | Step |
| --- | --- |
| `267c243` | 1 + 2: `Product` and `ProductImage` models, constraints, admin with an image inline |
| `acd51ed` | 3: read-only customer API, nested category/brand/images, N+1 fixed |
| `f45fd4b` | 3b: `ProductQuerySet.visible()` and the `final_price` property |
| `c7fca8a` | 4a: admin Product API, shared `ToggleStatusMixin`, global `ProtectedError` → 400 handler |
| `b703162` | 4b + 4c: create/update/delete services, extra image uploads, file cleanup, delete-one-image action |
| `fd8d6bf` | 5: search, filters and ordering with django-filter |
| `a104d71` | 6: pagination on the customer and admin product lists |

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| `category` on_delete | `PROTECT` | Deleting a category must not delete its products. A blocked delete → 400 |
| `brand` on_delete | `SET_NULL` (nullable) | The brand is optional; a product survives its brand |
| `discount` | percentage, `DecimalField(5, 2)`, 0–100, default 0 | Validator for the API + `CheckConstraint` for the database |
| `price` | `DecimalField(10, 2)`, > 0 | Never `float` for money (`decimal` in C#) |
| `name` | **not** unique | Two sellers can list "iPhone 15" |
| `ProductImage` | plain `models.Model`, `CASCADE`, `related_name='images'` | An image is part of its product: no status, no timestamps |
| `Rate` | deferred to Phase 6 (Reviews) | It is computed from reviews |
| PATCH `uploaded_images` | **appends** images | Removing one image is its own endpoint |
| Filtering library | django-filter | Validates query params like a serializer |
| Pagination | per view (product lists only) | Category and brand lists feed dropdowns, so they stay plain lists |

## The finished endpoints

| Request | Who | Result |
| --- | --- | --- |
| `GET /api/products/` | Anyone | Visible products only, paginated `{count, next, previous, results}`; nested `category`, `brand`, `images`; `final_price` |
| `GET /api/products/?search=phone&category=3&brand=2&min_price=100&max_price=900&ordering=-price&page=2&page_size=5` | Anyone | All of them combine; unknown category/brand id → 400; ordering outside the whitelist is ignored |
| `GET /api/products/<id>/` | Anyone | 200 if visible, else 404 |
| `GET /api/admin/products/` | Admin / SuperAdmin | **All** products (inactive and hidden too), paginated; `category`/`brand` as ids |
| `POST /api/admin/products/` (multipart) | Admin / SuperAdmin | 201; `main_image` required; optional `uploaded_images` (many files under one key); all or nothing |
| `PATCH /api/admin/products/<id>/` | Admin / SuperAdmin | 200; a new `main_image` deletes the old file; `uploaded_images` adds images |
| `DELETE /api/admin/products/<id>/` | Admin / SuperAdmin | 204; the row, the main file and every extra image file are deleted |
| `DELETE /api/admin/products/<id>/images/<image_id>/` | Admin / SuperAdmin | 204; another product's image id → 404 |
| `PATCH /api/admin/products/<id>/toggle-status/` | Admin / SuperAdmin | 200, status flipped (same mixin for categories and brands) |
| `DELETE /api/admin/categories/<id>/` with products | Admin / SuperAdmin | 400 `"Cannot delete: N related record(s) still use it."` |
| Any admin URL | Anonymous or customer | 403 (401 after JWT) |

## Where everything lives

```text
config/settings.py        REST_FRAMEWORK['EXCEPTION_HANDLER'] = 'common.exceptions.api_exception_handler'
                          'django_filters' in THIRD_PARTY_APPS; django-filter==26.2 in requirements.txt
common/
    views.py              ToggleStatusMixin (the toggle-status @action, shared by 3 admin viewsets)
    exceptions.py         api_exception_handler: ProtectedError -> 400, else DRF's exception_handler
    pagination.py         StandardPagination (20 per page, ?page_size=, max 100)
catalog/
    models.py             ProductQuerySet(BaseQuerySet).visible(); Product (constraints, final_price); ProductImage
    migrations/           0003_product, 0004_productimage
    admin.py              ProductAdmin (list_select_related) + ProductImageInline
    serializers.py        ProductImageSerializer; ProductSerializer (nested); AdminProductSerializer (ids + uploaded_images)
    services.py           create_product, update_product, delete_product, delete_product_image
    filters.py            ProductFilter (min_price / max_price + category / brand)
    views.py              ProductViewSet (visible, filters, pagination); AdminProductViewSet (perform_*, delete_image)
    urls.py               'products' + 'admin/products'
    tests/
        conftest.py               category, make_product(**overrides)
        test_product_models.py    23: constraints, ordering, images, visible(), final_price
        test_product_api.py       13: customer list/detail, nesting, hidden products, query count
        test_admin_product_api.py 22: permissions, CRUD, validation, toggle, uploads, file cleanup
        test_product_services.py   8: create/update/delete services, rollback
        test_product_filters.py   13: search, filter, ordering, combined, query count
        test_product_pagination.py 10: envelope, page size, page + page_size, filters in next
```

---

## Step 1 + 2: The models

### Two layers of validation, again
- `MinValueValidator` / `MaxValueValidator` run in **forms and serializers** (400 with a field error).
- `CheckConstraint(condition=Q(price__gt=0), ...)` runs in **Postgres** (an `IntegrityError` even from the shell or a bulk insert).
- Use both for money rules: the first gives a nice error, the second makes bad data impossible.

### FK naming
- The FK field is named after **what it points to**: `product = ForeignKey(Product, ...)` → column `product_id`.
- `related_name` names the **reverse** side: `category.products.all()`, `product.images.all()`. It's the navigation collection in EF (`ICollection<Product> Products`).

### Admin inline
`ProductImageInline(admin.TabularInline)` edits the sub-images as rows on the product page. It must be defined **above** `ProductAdmin`, because the class body uses the name.

---

## Step 3: The customer API and N+1

### Nesting
`category = CategorySerializer(read_only=True)` turns the id into an object. `images = ProductImageSerializer(many=True, read_only=True)` follows the reverse FK.

### N+1 and its fix

| Tool | Relation | SQL | EF Core |
| --- | --- | --- | --- |
| `select_related('category', 'brand')` | FK (one) | JOIN in the same query | `.Include(p => p.Category)` |
| `prefetch_related('images')` | reverse FK / M2M (many) | 1 extra query `WHERE product_id IN (...)` | `.Include(p => p.Images)` with split query |

Measured: 3 products went from **10 queries to 2**. `django_assert_num_queries(n)` pins it in a test, so a later change that adds a query fails.

With pagination the list costs **3** (COUNT + products + images); with `?category=` **4** (django-filter checks the id exists).

---

## Step 3b: `visible()` and `final_price`

### A custom QuerySet
```python
class ProductQuerySet(BaseQuerySet):          # inherits .active()
    def visible(self):
        return (self.active()
                .filter(category__status=Category.Status.ACTIVE)
                .filter(Q(brand__isnull=True) | Q(brand__status=Brand.Status.ACTIVE)))

class Product(BaseModel):
    objects = ProductQuerySet.as_manager()     # a CLASS attribute, not a local variable
```
- `category__status` = a JOIN through the FK (`p.Category.Status` in LINQ).
- **The nullable FK trap:** `brand__status='active'` alone drops brandless products, because in SQL `NULL = 'active'` is not true. `Q(...) | Q(...)` is an OR.
- A QuerySet method is chainable: `Product.objects.visible().filter(...).order_by(...)`.

### `@property` = a get-only C# property
`final_price` is computed per instance and is not a column, so `filter(final_price=...)` is impossible. `.quantize(Decimal('0.01'))` rounds to cents. A serializer only shows it if it's declared (`DecimalField(read_only=True)`) **and** listed in `fields`. Declaring it without listing it raises an `AssertionError`.

---

## Step 4a: The admin API, the mixin and the exception handler

### `ToggleStatusMixin`
The third copy of `toggle_status` was the moment to share it. A mixin is a small class that adds one feature; a viewset lists it as a parent: `class AdminProductViewSet(ToggleStatusMixin, viewsets.ModelViewSet)`. **Mixins go first**, because Python looks up methods left to right (the MRO). The router finds `@action`s on parent classes too.

### FKs as ids for the admin
`ModelSerializer` turns a FK into a `PrimaryKeyRelatedField`, so the admin sends and receives `{"category": 3}`. An unknown id → 400 with the code `does_not_exist`. Customers get nested objects, admins get ids: two serializers for two audiences (two DTOs).

### A global exception handler
`PROTECT` raises `ProtectedError`, which DRF doesn't know, so it became a 500. `common/exceptions.py` maps it to 400 and passes every other exception to DRF's `exception_handler`. It's the same idea as `UseExceptionHandler` / an `IExceptionFilter`, registered once in settings.

---

## Step 4b + 4c: Uploads with several files, transactions, cleanup

### Many files under one key
`uploaded_images = ListField(child=ImageField(), write_only=True, required=False)` is `List<IFormFile>`. In Postman, add several form-data rows with the same key `uploaded_images` and type File. `write_only`: it is accepted but never returned; `images` is what comes back.

### `transaction.atomic()`
```python
with transaction.atomic():                     # = using var tx = BeginTransaction(); ... Commit()
    product = Product.objects.create(**data)
    for image in uploaded_images:
        ProductImage.objects.create(product=product, image=image)
```
An exception inside the block rolls back **all** rows. It does **not** delete files already written: storage is not part of the database transaction.

### The service creates the object, so tell DRF
```python
def perform_create(self, serializer):
    serializer.instance = catalog_services.create_product(serializer.validated_data)
```
The 201 response is built from `serializer.instance`. Without the assignment → `KeyError: 'images'`.

DRF also clears the prefetch cache after `perform_update`, so the response shows the new images.

### A nested action URL
```python
@action(detail=True, methods=['delete'], url_path=r'images/(?P<image_id>\d+)')
def delete_image(self, request, pk=None, image_id=None):
    product = self.get_object()
    image = get_object_or_404(product.images, id=image_id)    # look up THROUGH the product
```
Looking the image up through `product.images` means another product's image id is a 404, not a deletion.

### Testing a failure in the middle
`monkeypatch.setattr(ProductImage, 'save', fail)` makes the second insert raise, which proves the rollback. Break-it check: without `atomic()` the test fails, because the product row stays.

---

## Step 5: Search, filter, ordering

| Param | Tool | SQL |
| --- | --- | --- |
| `?search=phone` | `filters.SearchFilter` + `search_fields = ['name']` | `name ILIKE '%phone%'` |
| `?category=3&brand=2` | `ProductFilter.Meta.fields` | `category_id = 3`; unknown id → 400 |
| `?min_price=100&max_price=900` | `NumberFilter(field_name='price', lookup_expr='gte' / 'lte')` | `price >= 100 AND price <= 900` |
| `?ordering=-price` | `filters.OrderingFilter` + `ordering_fields` | `ORDER BY price DESC`; the list is a whitelist, other fields are ignored |

- A `FilterSet` is a `[FromQuery]` filter DTO that also applies itself to the queryset.
- Filters only **narrow** the view's queryset (`visible()`): a search never finds a hidden product.
- **A filter test needs a row the filter removes.** The first price-range test passed without `max_price`; adding D = 1000 made it a real test.

---

## Step 6: Pagination

```python
class StandardPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100
```
- Set per view with `pagination_class`. A global `DEFAULT_PAGINATION_CLASS` would also change the category and brand lists.
- The response becomes `{count, next, previous, results}` (= `PagedResult<T> { TotalCount, Items }`), so every list test now reads `response.data['results']`.
- `count` is a separate `COUNT(*)` query, so each list costs +1 query.
- `?page=3&page_size=5` = `OFFSET 10 LIMIT 5`. `next` / `previous` keep `page_size` and every filter param.
- A page past the end → 404. `page_size` above 100 is capped at 100.
- `bulk_create([...])` in a fixture inserts many rows in one query (`AddRange` + `SaveChanges`).

---

## Mistakes made along the way, and the lessons

| What happened | Lesson |
| --- | --- |
| `related_name='categories'` on `Product.category` | `related_name` names the reverse side: `category.products` |
| `Q(price=0.50)` in the constraint | Use a lookup (`price__gt=0`); and don't copy example values |
| Two test functions with the same name | Python keeps only the last one, silently: one test never runs |
| Positional args to `make_product('iPhone')` | A `**overrides` factory takes keywords only: `make_product(name='iPhone')` |
| `delete(x)` | Methods are called on the object: `x.delete()` |
| VS Code auto-import `from unicodedata import category` | Read every import the editor adds (auto-import completions are now off) |
| `final_price` as a class-level expression that added the discount | A computed value per object is a `@property` using `self`; check the formula with a test |
| `ProductQuerySet` nested inside the model, no `self`, `visibile` | QuerySets are module-level classes; methods need `self`; a typo is a different method |
| `objects = ...` inside a method | A local variable, not a class attribute: the manager never changed (same as Phase 1) |
| `assert not Product.objects.active()` | Assert the exact result: `list(Product.objects.visible()) == [brandless]` |
| The handler returned the literal `'...'` from the guide | Translate placeholders from examples |
| `final_price` declared but not in `fields` | DRF raises an `AssertionError` for a declared field that isn't listed |
| `lookup_expr='lse'` → `FieldError` | Lookups are exact names: `gte`, `lte`, `icontains` |
| Pagination copied the example (5 / `'per_page'` / 10) → 4 failures | The tests encode the spec (20 / `page_size` / 100); read the failing assert |
| Postman PATCH without a trailing slash | Django's `APPEND_SLASH` can't redirect a PATCH/POST; always end URLs with `/` |
| A test with 8-space indents and unused variables | PEP 8: 4 spaces; delete what the test doesn't use |

## Commands

```bash
python manage.py makemigrations catalog
python manage.py migrate
python manage.py makemigrations --check
pip install django-filter==26.2
pytest -q
pytest -q catalog/tests/test_product_pagination.py
```

## Coming later (things to remember)

- **The Django admin bypasses the services.** Deleting a product or brand in `/admin/` leaves its files. Fix with `delete_model` / `delete_queryset` overrides, or accept it.
- **A rolled-back `create_product` leaves its files.** Files are written before the rollback. Fix with `transaction.on_commit(...)` cleanup, or a periodic orphan sweep (Phase 5.5).
- **401 instead of 403** for anonymous admin requests once JWT is the first auth class (Phase 3). The permission tests will need updating.
- **`IsAdminRole` checks `role`, not `is_superuser`.** A `createsuperuser` account has role Customer until it's changed (Postman Basic Auth used an admin-role user).
- **Admin list filters:** the admin product list has no search/filter yet (`status` would be useful). Same `filter_backends`, plus `status` in the FilterSet.
- **Stock and price at checkout:** `quantity` and `final_price` become important in Phase 4 (cart limits) and Phase 5 (`OrderItem` copies the price).
- **`rate`** arrives with Reviews (Phase 6).
- **Questions for the team:** django-filter or hand-written filters? Page-number or cursor pagination? Default page size?
