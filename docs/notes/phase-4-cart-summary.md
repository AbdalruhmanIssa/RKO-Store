# Phase 4 summary: Cart (per-user lines, stock rule, DB-computed totals, clear)

Finished 2026-12-08. 90 new tests (344 in total): 89 in `cart/tests/` and 1 in catalog. This ticks every Phase 4 box in `PLAN.md`, so **Phase 4 is done**.

Phase 4 is the first phase where the **database does the work**. The rules live in constraints, the increment happens in SQL with `F()`, and the prices and totals are computed by `annotate` / `aggregate`. The second theme is **scoping by user**: one `get_queryset()` decides what a customer can list, change and delete.

## Commits

| Commit | Step |
| --- | --- |
| `b0d4031` | 1: `CartItem` model, unique (user, product), count ≥ 1 (migration `0001_initial`) |
| `4db79f5` | 2: `GET /api/cart/` with line totals and the cart total; `final_price` rounds half up; read-only admin |
| `0616a3e` | 3: `POST /api/cart/` with the `add_to_cart` service (`F()` + stock rule) |
| `dbd49ef` | 4 + 5: `PATCH` / `DELETE /api/cart/<id>/` and `DELETE /api/cart/clear/` |

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Key | Django's `id` + `UniqueConstraint(user, product)`, not AY Shop's composite key | The admin and DRF routers expect one `pk` |
| Over the stock (add or change) | **400** `out_of_stock`, nothing changes | The client never gets a silently different result |
| Count 0 | **400** (count ≥ 1); `DELETE` is the one way to remove a line | One way to remove; a PATCH that deletes is surprising |
| Hidden product (inactive product, category or brand) | Can't be added (400, same as an unknown id). An existing line stays in the DB but is left out of GET and the total, and comes back if re-activated | No coupling: catalog never touches cart |
| Line price | `final_price` (discount applied), computed in the DB | Same price as the product page; Phase 5 copies it into `OrderItem` |
| Rounding | `ROUND_HALF_UP` in `Product.final_price`, `Round()` in the DB | Python's default (banker's rounding) gives 5.005 → 5.00, Postgres gives 5.01 |
| Who | `IsCustomer` only: anonymous 401, admin 403 | Same as AY Shop's `[Authorize(Roles = "Customer")]`; IsCustomer's first user |
| Change count | `PATCH {count}` **sets** the count; POST **adds** to it | PATCH is idempotent: a retry or a double-click can't add twice |
| Another user's line | **404**, not 403 | Doesn't confirm the id exists |
| Stock reservation | None; another user's cart doesn't use up your stock | Stock is only taken at checkout (Phase 5) |
| Price on the line | Never stored | GET always shows the current price |
| Admin | View + delete only (`has_add_permission` / `has_change_permission` → False) | The admin form skips `services.py`, so it could add a sold-out product |
| `clear` | Deletes **all** the user's lines, hidden ones included | The customer can't see hidden lines, so can't remove them one by one |
| Response of POST / PATCH | The line, with `unit_price` and `line_total` (201 / 200) | The client can update one row |
| Response of GET | `{items, total}`, not paginated | A cart is small |
| Service errors | DRF's `ValidationError({'count': [...]}, code='out_of_stock')` | Becomes a 400 wherever it's raised; ask the team if they keep services free of DRF |

## The finished endpoints

| Request | Result |
| --- | --- |
| `GET /api/cart/` | 200 `{"items": [{id, product, product_name, count, unit_price, line_total}], "total": "0.00"}`; only your visible lines; 2 queries however many lines |
| `POST /api/cart/` `{product, count=1}` | 201 with the line; adds to the count if already there; over stock → 400 `count` (`out_of_stock`); hidden or unknown product → 400 `product` (`does_not_exist`); count < 1 → 400 |
| `PATCH /api/cart/<id>/` `{count}` | 200 with the line; sets the count; over stock or < 1 or missing → 400; `product` in the body is ignored |
| `DELETE /api/cart/<id>/` | 204 |
| `DELETE /api/cart/clear/` | 204, even for an empty cart |
| Another user's line, a hidden product's line, an unknown id | 404 |
| `PUT /api/cart/<id>/`, `GET /api/cart/<id>/`, GET/POST/PATCH on `clear/` | 405 |
| Any cart URL | anonymous **401**, admin **403** |

## Where everything lives

```text
config/urls.py            path('api/', include('cart.urls'))
conftest.py               + category, make_product (from catalog/tests/conftest.py, now deleted)
                          + customer_client (from accounts/tests/test_me_api.py)
catalog/models.py         Product.final_price rounds ROUND_HALF_UP
cart/
    models.py             CartItemQuerySet: visible(), with_totals(), total()
                          CartItem(user, product, count) + UniqueConstraint + CheckConstraint
    migrations/           0001_initial
    admin.py              CartItemAdmin: view + delete only
    serializers.py        CartItemSerializer (one line, output), CartSerializer ({items, total}, output)
                          AddToCartSerializer (POST input), ChangeCountSerializer (PATCH input)
    services.py           add_to_cart, change_count, clear_cart
    views.py              CartViewSet: list, create, partial_update, destroy, clear
    urls.py               router: 'cart' (basename 'cart')
    tests/
        test_models.py         11: unique pair, count >= 1 (DB + validator), cascades, ordering
        test_querysets.py       5: unit_price, half-cent rounding, total, empty total, visible
        test_cart_list_api.py  10: 401/403, JSON shape, discount, total, two users, hidden lines, 2 queries
        test_services.py       17: add_to_cart (F() in SQL, stock) + change_count (sets, update_fields)
        test_cart_add_api.py   14: 201, twice = count 2, stock, bad count, bad / hidden product
        test_cart_line_api.py  19: PATCH / DELETE, 404 for others' and hidden lines, 405s
        test_cart_clear_api.py 13: clear_cart service + endpoint, hidden lines, other users, 405s
```

---

## Step 1: The model

- **Surrogate `id` + `UniqueConstraint`** = EF's `HasIndex(c => new { c.UserId, c.ProductId }).IsUnique()`. `unique_together` is the old way.
- **`settings.AUTH_USER_MODEL`** in a ForeignKey; `get_user_model()` everywhere else.
- **"count ≥ 1" lives in two independent layers:**
  - `CheckConstraint(condition=Q(count__gte=1))` is the database rule (EF's `HasCheckConstraint`). It's needed because `PositiveIntegerField` allows 0.
  - `MinValueValidator(1)` is the Python rule (= `[Range(1, int.MaxValue)]`). It runs in `full_clean()`, the admin and `ModelSerializer`, never in `.create()`.
- **`IntegrityError`** = the database refused (EF's `DbUpdateException`). **`ValidationError`** = Python refused, before any SQL.
- **`on_delete` is run by Django in Python.** Changing it takes effect with no database change.
- **The test database is built from migration files, not from `models.py`.** Delete a constraint without `makemigrations` and the tests still pass. `makemigrations --check --dry-run` catches that drift.
- `Meta.ordering = ['id']`: without `ORDER BY`, Postgres guarantees no order. The test updates a row, which moves it to the end of the table, to prove it.

## Step 2: Listing the cart

- **`get_queryset()` instead of `queryset =`.** The attribute is built once, with no request. `get_queryset()` runs per request and can use `self.request.user`.
- **QuerySet methods = `IQueryable` extension methods.** `visible()`, `with_totals()` and `total()` are reusable reads; Phase 5's checkout uses them again. Writes and rules go in `services.py`. Some teams call these reads "selectors".
- **`product__in=Product.objects.visible()`** becomes a subquery that reuses the catalog's rule instead of copying it.
- **`annotate`** adds a computed column per row:
  ```python
  unit_price=Round(F('product__price') * (100 - F('product__discount')) / 100, 2),
  line_total=F('unit_price') * F('count'),
  ```
  - No `output_field` was needed: Django works out that decimal × integer is a decimal.
  - A later keyword can use an earlier one in the same `annotate()`.
  - Rounding happens **per unit, then × count**: 5.01 × 2 = 10.02, not 5.005 × 2 = 10.01.
- **`aggregate(total=Sum('line_total'))`** returns a dict. `SUM` over zero rows is `NULL` → `None`, hence `or Decimal('0.00')`.
- **Overriding `list()`** to return `{items, total}`. `CartSerializer(...)` takes the **dict**, and its `items = CartItemSerializer(many=True)` handles each line.
  - A raw `Decimal` in a `Response` would be rendered as a float. Going through a `DecimalField` gives `"25.50"`.
- **`select_related('product')`** because `product_name` follows the foreign key; `django_assert_num_queries(2)` guards it.
- **Rounding bug found on the way:** `Decimal.quantize()` defaults to banker's rounding (5.005 → 5.00), while Postgres `ROUND()` goes half up (5.01). `final_price` now passes `rounding=ROUND_HALF_UP`, so the product page and the cart agree.

## Step 3: Adding to the cart

- **The input serializer does the "can this be added" checks with no code:**
  - `PrimaryKeyRelatedField(queryset=Product.objects.visible())` gives a hidden product the same 400 as an unknown id, and `validated_data['product']` is the `Product` object.
  - `IntegerField(min_value=1, default=1)`.
- **`services.add_to_cart(request.user, **serializer.validated_data)`.** `**` unpacks the dict into `product=..., count=...`, so the parameter names must match.
- **`F('count') + count`** becomes `UPDATE ... SET count = count + 2`. A Python read-add-save can lose an add when two requests run at once. EF Core: `ExecuteUpdateAsync(s => s.SetProperty(c => c.Count, c => c.Count + 2))`.
- **`.update()` returns the number of rows changed.** 0 means "no line yet", so create it. `.update()` doesn't refresh Python objects, so read the line again.
- **`values_list('count', flat=True).first() or 0`** = `.Select(c => (int?)c.Count).FirstOrDefault() ?? 0`.
- **`raise ValidationError({'count': [msg]}, code='out_of_stock')`** in the service becomes a 400 under `count`. Tests check `.code` / `get_codes()`, not the wording.
- **The view reads the line back through `get_queryset()`** so the response has `unit_price` and `line_total`.
- **Testing the SQL itself:** `CaptureQueriesContext(connection)` lists the queries a block ran. The test looks for `"count" = ("cart_cartitem"."count" +`.

## Step 4: Changing and removing a line

- **Set, not add: no `F()`.** The new value doesn't depend on the old one, so the last write wins, which is what "set" means.
- **`save(update_fields=['count'])`** writes one column (EF: `Property(c => c.Count).IsModified = true`).
- **`get_object()` = `get_queryset()` + `.get(pk=...)` + 404.** Another user's line and a hidden product's line are 404 with no extra code: no IDOR.
- **A hand-written `partial_update()`** instead of `UpdateModelMixin`. The response must show the totals for the **new** count, and leaving out `update()` makes PUT a 405 for free.
- **`DestroyModelMixin`** with no service: removing a line has no business rule (same reasoning as `/me/`).

## Step 5: Clearing the cart

- **`@action(detail=False, methods=['delete'])`** gives `DELETE /api/cart/clear/`, url name `cart-clear` (= `[HttpDelete("clear")]`).
  - `detail=False` means a URL on the collection, with no `<pk>`.
  - The router puts these routes before `/api/cart/<pk>/`, so `clear` is never taken as an id.
- **`clear_cart(user)` uses `request.user`, not `get_queryset()`,** so lines of hidden products go too.
- **Queryset `.delete()`** is one `DELETE ... WHERE` (EF's `ExecuteDeleteAsync`), and it returns `(total, {model: count})`.

---

## Mistakes made along the way, and the lessons

| What happened | Lesson |
| --- | --- |
| Step 1: none, the model was right the first time | Translating the example and then running Ctrl+F for its words works |
| Admin could add a sold-out product | The admin runs model validation only, never `services.py`: business rules need the service, or the admin made read-only |
| `CartItemSerializer({'items': ..., 'total': ...})` → `KeyError ... field 'product' ... dict` | A serializer describes one shape: the dict goes to `CartSerializer`; `CartItemSerializer` is for one line |
| `serializer_class = CartSerializer` | `serializer_class` describes **one object** of the viewset (`get_serializer()` uses it); the whole cart is built by hand in `list()` |
| Comments left over from the example: `book_id`, `with_fees`, `seats = seats + %s` | Ctrl+F the example's **method names** too, and read the comments you paste |
| Error message "Only 10 count; you already have in cart 8." | Messages are user-facing text: read them out loud |
| A queryset named `cart_item` | Name by what it holds: `lines` (zero or one rows), `item` (one object) |
| Docker Desktop wasn't running → "connection timeout expired" | Start Docker Desktop and check `docker ps` before blaming the code |

The pattern to watch is still **example leftovers**, but this time only in comments and names; the code itself was translated correctly every time.

## Commands

```bash
python manage.py makemigrations cart
python manage.py migrate
python manage.py makemigrations --check --dry-run    # "No changes detected" = models match migrations
pytest -q cart
pytest -q
```

## Coming later (things to remember)

- **Phase 5 checkout reuses the cart's pieces:**
  - `CartItem.objects.filter(user=user).visible().with_totals()` and `.total()`.
  - `unit_price` is copied into `OrderItem.price`.
  - The cart is cleared in the **same** `transaction.atomic()` block.
- **The real stock guard is checkout.** The cart's check isn't atomic: two parallel adds can both pass it, and stock can drop after an add (someone else buys). Checkout must lock the product rows (`select_for_update()`), check again, and lower `quantity`.
- **Two parallel *first* adds** of one product hit the unique constraint, so the second one is a 500 (`IntegrityError`). Acceptable for now. A fix would be to catch it and retry the update.
- **Lines over stock are not flagged in GET.** A later `in_stock` flag (`count <= product.quantity`, an annotation) could warn the customer before checkout.
- **Hidden lines at checkout:** decide in Phase 5 whether they're skipped (like GET) or make checkout fail.
- **Swagger (Phase 8):** `get_queryset()` reads `request.user`. drf-spectacular calls views without a real user, so it needs a guard (`if getattr(self, 'swagger_fake_view', False): return CartItem.objects.none()`).
- **Bonus if time is left:** `@action(detail=True) increment` / `decrement`, as RPC-style alternatives to PATCH.
- **Small tidy-up:** `cart/models.py` line 13 still says `Step 2 (yours): add visible(), with_totals() and total() here.`
- **Questions for the team:** do services raise DRF's `ValidationError` or their own exceptions? Do reusable reads go on QuerySets or in `selectors.py`? 404 or 403 for another user's object?
