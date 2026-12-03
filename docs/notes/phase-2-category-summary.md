# Phase 2 summary: Category (model, customer API, admin API)

Finished 2026-12-02, in 3 steps. 26 tests. This ticks the first Phase 2 box in `PLAN.md`.

## Commits

| Commit | Step |
| --- | --- |
| `5a78507` | 1: `Category` model, `.active()` queryset, Django admin |
| `0327fc5` | 2: read-only Category API for customers |
| `bda8711` | 3a: `toggle_status` service, `IsAdminRole` permission, admin test fixtures |
| `3994671` | 3b: admin Category API with toggle-status |

## The finished endpoints

| Request | Who | Result |
| --- | --- | --- |
| `GET /api/categories/` | Anyone | Active categories only, `{id, name}`, sorted by name |
| `GET /api/categories/<id>/` | Anyone | 200 if active, **404 if inactive** (AY Shop returned it) |
| `POST /api/categories/` | Anyone | 405, read-only |
| `GET /api/admin/categories/` | Admin / SuperAdmin | All categories, with `status` and timestamps |
| `POST`, `PATCH`, `DELETE /api/admin/categories/...` | Admin / SuperAdmin | 201 / 200 / 204; duplicate name → 400; `status` in the body is ignored |
| `PATCH /api/admin/categories/<id>/toggle-status/` | Admin / SuperAdmin | 200, status flipped, updated category returned |
| Any admin URL | Anonymous or customer | 403 |

## Where everything lives

```text
config/settings.py        REST_FRAMEWORK = {'TEST_REQUEST_DEFAULT_FORMAT': 'json'}
config/urls.py            path('api/', include('catalog.urls'))
conftest.py               fixtures: api_client, customer_user, admin_role_user, admin_api_client
common/
    models.py             BaseQuerySet.active() + objects = BaseQuerySet.as_manager()
    services.py           toggle_status(obj)
    permissions.py        IsAdminRole
    tests/test_services.py
catalog/
    models.py             Category(BaseModel): name unique, Meta ordering + verbose_name_plural
    migrations/0001_initial.py
    admin.py              CategoryAdmin (list_display, list_filter, search_fields)
    serializers.py        CategorySerializer {id, name}
                          AdminCategorySerializer {+ status, created_at, updated_at}, status read-only
    views.py              CategoryViewSet (ReadOnly, .active(), AllowAny)
                          AdminCategoryViewSet (ModelViewSet, .all(), IsAdminRole, @action toggle_status)
    urls.py               DefaultRouter: 'categories' + 'admin/categories'
    tests/test_models.py, test_api.py, test_admin_api.py
```

## How a request travels

```
GET /api/categories/5/
  config/urls.py      'api/'  → include('catalog.urls')
  catalog/urls.py     router: 'categories/<pk>/' + GET → CategoryViewSet.retrieve
  permissions         AllowAny → OK
  get_object()        looks for pk=5 inside queryset = Category.objects.active()  → found, or 404
  serializer          CategorySerializer → {"id": 5, "name": "Phones"}
```

For the admin API, the permission step is `IsAdminRole`, and it runs **before** the action. That's why an anonymous request for a missing id gets 403, not 404.

---

## Step 1: The model

### Decisions
- **`name` is `unique=True`** (AY Shop didn't have this). Duplicate categories split products and confuse customers. Only a database constraint can't be bypassed: two simultaneous "check then insert" requests can both pass a check in code. DRF turns the constraint into a clean 400 automatically.
- **`max_length=100`**. EF used `nvarchar(max)`, but Django's `CharField` requires a length.
- **There's no `products` field on `Category`.** In Django, one-to-many is declared on the "many" side: `Product.category = ForeignKey(..., related_name="products")` will give you `category.products.all()`.

### `Meta`
Model-level settings, roughly EF's `IEntityTypeConfiguration<T>` moved inside the entity. Django has no separate configuration file.
- `ordering = ['name']` adds `ORDER BY name` to **every** query (the API, the shell and the admin), not only the admin.
- `verbose_name_plural` is only a label for the admin.
- Some `Meta` options produce SQL (`db_table`, `constraints`, `indexes`), and some only change Django's behaviour (`ordering`, `verbose_name`). The migration file records all of them.

Optional fields are set **on the field**, not in `Meta`: `blank=True` (validation) and `null=True` (database column). For text fields, use only `blank=True`.

### What `sqlmigrate` showed
`sqlmigrate catalog 0001` prints the SQL without running it (like `dotnet ef migrations script`).
- **No `DEFAULT 'active'`** in the SQL. Defaults, `auto_now` and `auto_now_add` are applied by Python, not by Postgres.
- **No `CHECK` constraint for `choices`.** Choices are only enforced by validation (serializers, forms). `.update()` and raw SQL can store any value.
- **An extra `_like` index**, which Postgres needs for `name__startswith` / `LIKE 'x%'` queries.
- **`BEGIN; … COMMIT;`**: Postgres runs schema changes in a transaction.

### `BaseQuerySet.active()` and `objects`

```python
class BaseQuerySet(models.QuerySet):
    def active(self):
        return self.filter(status=self.model.Status.ACTIVE)

class BaseModel(models.Model):
    ...
    objects = BaseQuerySet.as_manager()
```

| Piece | What it is | .NET |
| --- | --- | --- |
| Manager (`Category.objects`) | The entry point to the table | `DbSet<Category>` |
| QuerySet | A lazy query; no SQL runs until it's used | `IQueryable<T>` |
| `active()` | A reusable filter that becomes `WHERE status = 'active'` | An `IQueryable<T>` extension method `WhereActive()` |
| `as_manager()` | Builds a Manager that has your QuerySet's methods | (no equivalent) |
| `self.model` | The concrete model being queried (Category, Brand…) | `typeof(T)` |

- It **only reads**. The **default status** comes from the field's `default=`, not from the QuerySet.
- Django has **no built-in `.active()`**. It doesn't know what "active" means in your project.
- **It doesn't filter in the default manager** (the EF `HasQueryFilter` approach). The admin must still see inactive rows to re-activate them.
- A **model** is one row ("is *this* active?"), and a **QuerySet** is many rows ("which ones are active?"). That's why `active()` is a QuerySet method and not a model method.
- Inheritance (`Category(BaseModel)`) gives the **fields**. The `objects = ...` line only adds `.active()`.

### The Django admin
`@admin.register(Category)` + `ModelAdmin` with `list_display`, `list_filter` and `search_fields`. It goes in **`catalog/admin.py`**. It first ended up in `accounts/admin.py`: it worked (Django autodiscovers every app's `admin.py`), but it broke the domain boundary.

---

## Step 2: The customer read-only API

| Piece | Role | .NET |
| --- | --- | --- |
| `CategorySerializer(ModelSerializer)` with `fields = ['id', 'name']` | Model ↔ JSON | `CategoryResponse` DTO + Mapster |
| `CategoryViewSet(ReadOnlyModelViewSet)` | `list` + `retrieve` (inherited) | A controller with `GetAll` + `Get(id)` |
| `queryset = Category.objects.active()` | Applies to list **and** detail | `GetAll(true)`, but also for `Get(id)` |
| `permission_classes = [AllowAny]` | Anonymous browsing, written explicitly | `[AllowAnonymous]` |
| `DefaultRouter` + `register('categories', ..., basename='category')` | Generates the URLs and the names `category-list` / `category-detail` | `[Route]` + `[HttpGet]` conventions |
| `path('api/', include('catalog.urls'))` | Mounts the app's URLs under a prefix | `app.MapControllers()` |
| `reverse('category-detail', args=[id])` | Builds a URL from its name | `Url.Action` / `nameof` |
| `APIClient` + a `conftest.py` fixture | A fake HTTP client in tests | `WebApplicationFactory` + `HttpClient` |

- **Never `fields = '__all__'`.** That's like returning the EF entity from a controller: every future column leaks into the API.
- The **404 is automatic**: `get_object()` searches inside the `queryset`, and an inactive category isn't in `.active()`.
- A class-level `queryset` **isn't cached**. DRF calls `.all()` on every request.
- **Decision:** customers can browse **without logging in** (AY Shop required the Customer role).
- **The ids started at 5:** rolled-back inserts still use up Postgres sequence values. Never assume ids are continuous.

---

## Step 3: The admin API

### Shared pieces in `common`
- **`toggle_status(obj)`**: flips Active↔Inactive and saves with `update_fields=['status', 'updated_at']`. **`auto_now` fields are only saved if they're in `update_fields`.** It's in a service because it's a business rule (reused by Brand and Product, testable without HTTP), and it's in `common` because it works on any `BaseModel`. It's AY Shop's `GenericService.ToggleStatus`.
- **`IsAdminRole(BasePermission)`**: `is_authenticated` **and** role is Admin or SuperAdmin. It's a custom class because roles are your own `role` field. DRF's built-in `IsAdminUser` checks `is_staff`, which is something else. It replaces `[Authorize(Roles = "Admin,SuperAdmin")]`, and is closer to a **custom authorization policy**.

### The admin viewset
- `AdminCategoryViewSet(ModelViewSet)`: `queryset = Category.objects.all()` (admins see inactive rows), `AdminCategorySerializer`, `permission_classes = [IsAdminRole]`.
- `AdminCategorySerializer` has **`read_only_fields = ['status', ...]`**. Status is shown in responses but ignored in requests, so **toggle-status is the only way to change it**. That keeps future rules (an audit log, cascading to products) in one place. `created_at`, `updated_at` and `id` would be read-only automatically anyway.
- **`@action(detail=True, methods=['patch'], url_path='toggle-status')` on a method named `toggle_status`.** The router builds the URL **name** from the method name (`admin-category-toggle-status`). `url_path` only sets the URL.
- The view stays thin: `get_object()` → `services.toggle_status(...)` → `Response(...)`.

### Testing the admin API
- `force_authenticate(user=...)` acts as a user with no login.
- `admin_api_client` is a fixture built from two other fixtures (`api_client` + `admin_role_user`).
- `@pytest.mark.parametrize("role", [ADMIN, SUPERADMIN])` is xUnit's `[Theory]` + `[InlineData]`.
- Don't use pytest-django's `admin_user` / `admin_client`: their superuser has `role = customer`.
- Fixtures that create database rows need the `db` fixture.

### Trying it by hand
- Set your superuser's **Role** to Admin in `/admin/`, or you'll get 403.
- Postman: **Basic Auth** works until JWT (Phase 3). Use it only on localhost.
- Anonymous → **403** "Authentication credentials were not provided." It becomes **401** once JWT is the first authentication class, and `test_anonymous_cannot_list_admin_categories` will need updating then.

---

## Mistakes made along the way, and the lessons

| What happened | Lesson |
| --- | --- |
| `@pytest.mark.django_db` on one test, another test got "Database access not allowed" | A decorator applies to the **one** function right below it |
| `Category(name='X', Category.Status.ACTIVE)` → `SyntaxError` | Once you use `name=value`, every argument after it must be a keyword. Always use keywords with models (positional arguments fill `id` first) |
| A "default is Active" test that passed `status=ACTIVE` | A test must not set up the thing it checks |
| An `active()` test that asserted on its own setup data | Assert on **what the code under test returns**. To check, break the code on purpose and confirm the test goes red |
| A service test that flipped the status by hand | A test must **call your function** |
| QuerySet nested inside the model; `BaseModelManager(models.Model)` | Nested classes can't see each other by name. **Anything that inherits `models.Model` is a table**; `makemigrations --check` caught it |
| Router inside a `def`, then inside a `class` | Indentation decides what something belongs to. Django only reads `urlpatterns` |
| `toggle` / `toggleStatus` method names | Python uses snake_case for functions and methods. The router's URL names depend on it |
| `request.user.is_authenticated and role == A or role == B` | `and` binds tighter than `or` (like `&&` / `||`). Use `role in (A, B)` or parentheses |
| `from rest_framework import BasePermission` | Classes live in modules: `rest_framework.permissions` |
| `for item in response.data: assert ...` | On an empty list, the loop checks nothing and passes. Assert the length first, or index `[0]` |
| Edits that "were fixed" but weren't on disk | Save the file (or turn on Auto Save) before running tests |

## Python and pytest details learned

- `assert x` → `raise AssertionError` if `x` is falsy. pytest rewrites it to show the values. **Never use `assert` for validation in app code**, because `python -O` removes asserts.
- `==` compares values (`.Equals`), and `is` checks identity (`ReferenceEquals`). Only use `is` with `None` / `True` / `False`.
- `[c['name'] for c in data]` is a list comprehension, `.Select(c => c.Name).ToList()`.
- `('status',)`: the trailing comma makes a tuple. `('status')` is just a string.
- `pytest.raises(IntegrityError)` is `Assert.Throws<...>`. After an `IntegrityError`, Postgres aborts the transaction, so make it the last thing in the test.
- `refresh_from_db()` reloads from Postgres, proving the change was saved (EF's `Entry(x).Reload()`).
- `conftest.py` fixtures are found automatically and injected by parameter name.

## Commands

```bash
python manage.py makemigrations catalog
python manage.py sqlmigrate catalog 0001     # show the SQL without running it
python manage.py migrate
python manage.py makemigrations --check      # "No changes detected" = models and migrations match
python manage.py shell                       # models are auto-imported
pytest -q
```

## Coming later (things to remember)

- **Pagination:** when products get pagination, a paginated list returns `{count, results}` instead of a plain list. Turn it on per viewset, or update the category tests at that point.
- **`Product.category` `on_delete`:** AY Shop cascaded (deleting a category deleted its products). Decide in the Product step.
- **Case-insensitive unique name** ("Phones" vs "phones"): optional `UniqueConstraint(Lower('name'), ...)`.
- **401 instead of 403** for anonymous requests once JWT arrives (Phase 3).
- **Questions for the team:** services for every write, or only those with rules? A `selectors.py` for reads? Type hints required? Groups or a role field?
