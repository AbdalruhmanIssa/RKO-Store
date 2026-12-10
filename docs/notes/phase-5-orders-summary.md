# Phase 5 summary: Orders (cash checkout, status rules, customer and admin endpoints)

Finished 2026-12-09 in one commit. 131 new tests (483 in total at that point), all in `orders/tests/`. Every Phase 5 box in `PLAN.md` is ticked except **Visa / Stripe**, which was dropped: payment is cash on delivery.

Phase 5 is about **all-or-nothing**. Checkout writes to four tables (order, order items, product stock, cart). Either every write happens or none does. The second theme is **concurrency**: two customers buying the last item, two admins canceling the same order. Row locks (`select_for_update`) settle both.

Most of the Phase 5 code was written by Claude at the user's request (checkout and payment weren't the learning goal). The parts worth studying are below. The email at checkout moved to a Celery task in Phase 5.5 (`d981a85`).

## Commits

| Commit | Step |
| --- | --- |
| `cb1d248` | 1–5: `Order` + `OrderItem` models and status rules, `checkout`, `change_order_status` / `cancel_order`, customer endpoints, admin endpoints, read-only Django admin (migration `0001_initial`) |
| `d981a85` | (Phase 5.5) the confirmation email moved into a Celery task, queued with `transaction.on_commit` |

## The .NET picture

| AY Shop / EF Core | RKO Store / Django |
| --- | --- |
| `CheckOutService` + `OrderService` | `orders/services.py`: `checkout`, `change_order_status`, `cancel_order` |
| `await using var tx = await db.Database.BeginTransactionAsync()` … `CommitAsync()` | `with transaction.atomic():`: an exception inside rolls everything back |
| `WITH (UPDLOCK, ROWLOCK)` / `FromSql("... FOR UPDATE")` | `Product.objects.select_for_update().filter(...)` |
| `db.OrderItems.AddRange(items); SaveChanges()` | `OrderItem.objects.bulk_create([...])`: one INSERT |
| `ExecuteUpdate(s => s.SetProperty(p => p.Quantity, p => p.Quantity - n))` | `.update(quantity=F('quantity') - n)` |
| `DeleteBehavior.Restrict` | `on_delete=models.PROTECT` |
| A state machine (`switch` on status, or the Stateless library) | `Order.TRANSITIONS` dict + `order.can_change_to(new_status)` |
| `[Authorize(Roles = "Customer")]` / `"Admin"` | `IsCustomer` / `IsAdminRole` |
| `OrderStatusEnum` stored as an int | `TextChoices`, stored as lowercase text (`'pending'`) |

## Decisions

| Question | Decision | Why |
| --- | --- | --- |
| Which cart lines are ordered | Only the **visible** ones (same lines and total as `GET /api/cart/`) | The customer pays for what they saw. Hidden lines stay in the cart |
| Nothing visible in the cart | 400 `empty_cart` | Same as a really empty cart |
| Address | Copied from the profile's `city` + `street`; blank → 400 `address_required` | A snapshot: moving house later doesn't change old orders |
| Over the stock at checkout | 400 `out_of_stock`, **every** short line listed, nothing saved | The customer fixes the whole cart in one go |
| Prices | `OrderItem.price` = `final_price` at checkout, `product_name` copied too | Later price or name changes never rewrite an order |
| `Order.total` | Stored (the cart's total at checkout) | What the customer agreed to pay; lists and reports read it without joining |
| `line_total` | A `@property` (`price * count`), not stored | Price and count never change after checkout, so it can't drift |
| Status moves | `pending → approved → shipped → delivered`; canceled from pending or approved only; canceled and delivered are final; anything else → 400 `invalid_transition` | Same flow as AY Shop, but enforced in one place |
| Cancel | Puts the stock back (`F()`, under the order's row lock) | Canceling twice at the same moment can't return the stock twice |
| Customer cancel | Own order, **Pending only**, `POST /api/orders/<id>/cancel/` | Once approved, the shop is working on it |
| Shipped | Sets `shipped_date`; saves `tracking_number` if the admin sends one | The only status with extra data; ignored for other moves |
| Payment method | `cash` only (`PaymentMethod` has one choice) | Stripe dropped. A second method = one line + a migration |
| `Order.user`, `OrderItem.product` | `PROTECT` | Orders are financial records. Block a user (`is_active=False`) or deactivate a product instead |
| Another user's order | 404 (`get_queryset` per user) | Doesn't confirm the id exists, like the cart |
| Editing orders | No PUT/PATCH/DELETE on orders (405); Django admin is read-only | Every change goes through the services and their rules |
| Lists | Paginated, items nested, newest first (`-id`) | `prefetch_related('items')`: 3 queries however many orders |
| Admin filter | `?status=shipped` (django-filter); unknown value → 400 | It's a choices field |

## The finished endpoints

| Request | Who | Result |
| --- | --- | --- |
| `POST /api/orders/` (no body) | customer | 201 with the order; 400 `empty_cart`, `address_required` or `out_of_stock` |
| `GET /api/orders/` | customer | 200, my orders, newest first, paginated, items nested |
| `GET /api/orders/<id>/` | customer | 200; another user's → 404 |
| `POST /api/orders/<id>/cancel/` | customer | 200 with the canceled order; not Pending → 400 `invalid_transition` |
| `GET /api/admin/orders/?status=` | admin | 200, every order, with `user` and `user_email` |
| `GET /api/admin/orders/<id>/` | admin | 200 |
| `PATCH /api/admin/orders/<id>/status/` `{status, tracking_number?}` | admin | 200; a move the rules refuse → 400 `invalid_transition`; missing or unknown status → 400 |
| `PUT` / `PATCH` / `DELETE` on an order | anyone | 405 |
| Any order URL | wrong role | anonymous **401**; admin on customer URLs or customer on admin URLs **403** |

## Where everything lives

```text
config/urls.py            path('api/', include('orders.urls'))
conftest.py               make_order(lines=[(product, count)], **overrides)  (moved here for the reports tests)
common/exceptions.py      ProtectedError → 400 "Cannot delete: N related record(s) still use it."
orders/
    models.py             Order: Status, PaymentMethod, TRANSITIONS, can_change_to()
                          OrderItem: copied product_name + price, count, line_total property
    migrations/           0001_initial
    admin.py              read-only OrderAdmin + OrderItemInline (no add / change / delete)
    services.py           checkout(user), change_order_status(order, status, tracking_number),
                          cancel_order(order), _move() (the shared locked status change)
    serializers.py        OrderItemSerializer, OrderSerializer, AdminOrderSerializer (+ user, user_email),
                          ChangeStatusSerializer (input)
    views.py              OrderViewSet: list, retrieve, create (= checkout), cancel
                          AdminOrderViewSet: list (?status=), retrieve, change_status (url_path 'status')
    urls.py               router: 'orders' (basename 'order'), 'admin/orders' (basename 'admin-order')
    tests/
        conftest.py               shopper (customer with an address), other_user
        test_models.py           23: choices, defaults, constraints, PROTECT / CASCADE, read-only admin
        test_transitions.py      26: every move, allowed or not (no database)
        test_checkout_service.py 19 at first (24 after Phase 5.5's email tests): order from cart, prices copied, stock, cart cleared,
                                    hidden lines, refusals, rollback midway, row locks, the race
        test_status_services.py  18: happy flow, Shipped data, refused moves, fresh status, row lock,
                                    stock back once, customer cancel
        test_order_api.py        24: 401/403, checkout 201/400, my list and detail, 404, 405, cancel
        test_admin_order_api.py  21: 401/403, list all, ?status filter, 3 queries, status changes, 404
```

---

## Step 1: The models and the status rules

- **Plain `models.Model`, not `BaseModel`.** `BaseModel.status` is active/inactive, and an order has its own `status`. Two fields can't share a name.
- **`TRANSITIONS`** is a dict of status → set of allowed next statuses. `can_change_to()` is a pure method: no database, no user. That's why `test_transitions.py` runs 26 cases without a database.
- **An empty set is `set()`.** `{}` is an empty **dict**.
- **Constraints in the database:** `total >= 0`, `count >= 1`, `price >= 0`, one line per (order, product). A 100% discount gives a free product, so the rule is `>= 0`, not `> 0`.
- **The Django admin is read-only.** Its forms don't call `services.py`. An admin editing the status there would skip `shipped_date` and the stock return.

## Step 2: Checkout

Everything inside `with transaction.atomic():`:

1. Read the ids of the visible cart lines. None → `empty_cart`.
2. **Lock the product rows** with `select_for_update()`, ordered by `pk`. A second checkout of the same product waits here until the first finishes, then reads the stock it left. Always locking in the same order means two checkouts can't each hold one row and wait for the other (a deadlock).
3. Read the lines **after** locking, so prices can't change underneath.
4. Check the stock against the **locked** rows and collect every problem.
5. Create the order, `bulk_create` the items, lower the stock with `F()`, and delete only the ordered lines.

Why the cart's own stock check isn't enough: it isn't atomic, and stock can drop after a line is added. **Checkout is the real guard.**

The tests prove it:
- **`test_a_failure_midway_rolls_everything_back`** breaks the last step on purpose. The order, the stock and the cart are all unchanged.
- **`test_two_customers_racing_for_the_last_item`** uses two threads and real transactions (`transaction=True`). Exactly one wins, and the other gets a clean 400. It was checked to **fail** without the lock.

## Step 3: The customer endpoints

- **`create()` is checkout.** It takes no body, because everything comes from the cart and the profile. `@extend_schema(request=None)` stops Swagger from showing `OrderSerializer` as a body to send.
- **`get_queryset()` filters by `request.user`,** so `get_object()` gives 404 for another user's order. The `swagger_fake_view` guard returns `none()` when the docs generator calls it without a user.
- **Only list and retrieve mixins,** so PUT/PATCH/DELETE are 405 without any code.

## Step 4: Status changes and cancel

- **`change_order_status` and `cancel_order` share `_move()`:**
  - It locks the order row, reads it **fresh**, checks `can_change_to()`, then saves with `update_fields`.
  - Reading fresh matters: the object the view passed in may be stale. Without the lock and the fresh read, two admins canceling at once would return the stock twice. `test_canceling_twice_does_not_return_the_stock_twice` covers it.
- **`cancel_order` adds `only_from=PENDING`:** the customer's rule. The Phase 5.5 Beat job reuses it, so its race with an admin approving at the same moment is handled by the same lock.
- **Stock goes back in `product_id` order,** the same lock order as checkout.

## Step 5: The admin endpoints

- **`AdminOrderViewSet`** uses `select_related('user')` and `prefetch_related('items')`: 3 queries for a page, however many orders.
- **`filterset_fields = ['status']`:** django-filter validates the value against the choices (`?status=lost` → 400).
- **The action is named `change_status`, not `status`.** A method named `status` would hide DRF's `status` module inside the class. `url_path='status'` gives it the short URL anyway.
- **`ChangeStatusSerializer`** is input only. `ChoiceField` turns an unknown status into a 400 before the service runs.

---

## Compared with AY Shop

| AY Shop did | RKO Store does | Why |
| --- | --- | --- |
| Cash checkout never cleared the cart or lowered stock (only Visa did) | Cash checkout does both, in the same transaction | It was a bug; don't copy it |
| No lock on stock | `select_for_update()` in a fixed order | Two customers could both buy the last item |
| Status changes anywhere in the service | One `TRANSITIONS` table + `_move()` | One place to read and test the rules |
| Status stored as an int enum | Lowercase text | Readable in SQL, in JSON and in the admin |

## Commands

```powershell
python manage.py makemigrations orders
python manage.py migrate
python manage.py makemigrations --check --dry-run
pytest -q orders
pytest -q
```

## Coming later (things to remember)

- **Phase 6 Reviews** builds on orders: "bought and delivered" is `OrderItem.objects.filter(order__user=user, order__status=Order.Status.DELIVERED, product=product).exists()`.
- **Phase 7 User management:** `Order.user` is `PROTECT`, so a user with orders can't be deleted. Blocking (`is_active=False`) is the way, which Phase 7 adds anyway.
- **Audit log bonus:** order status changes are the first thing to record, from `_move()`.
- **Status emails:** a "your order has shipped" email would be a Celery task queued with `on_commit` from `_move()`, the same pattern as the confirmation email.
- **A second payment method** would add one `PaymentMethod` choice, plus a migration and a payment step.
- **Small tidy-up:** in `orders/services.py`, the comment above `cancel_order` says the Beat job uses `change_order_status(order, CANCELED)`. It calls `cancel_order` (Pending only, and the race test depends on that). Fix the comment.
- **Questions for the team:**
  - Do services raise DRF's `ValidationError`, or their own exceptions that the view translates?
  - How do they test concurrency: threads with `transaction=True`, like here, or something else?
