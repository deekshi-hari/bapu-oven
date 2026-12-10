# Bakery Management System: Backend

This is the REST API for the bakery's billing, wholesale credit, inventory, production costing and reports.

**Stack:** Python 3.12 · Django 5.2 LTS · Django REST Framework · SimpleJWT · SQLite

> **Status: Feature 1 (authentication, roles, audit log), Feature 2 (products and customers), Feature 3 (billing), Feature 4 (customer account: address, map location, purchase history) and the first reports (the dashboard's figures) are built.**
> Done so far: the project skeleton, settings, a custom user model with roles, JWT login, one error format, and API docs.
> The business features (products, invoices, stock, recipes, reports) come next. See the phases in [`../BACKEND_PLAN.md`](../BACKEND_PLAN.md).

---

## Folder layout

```
backend/
├── manage.py
├── requirements.txt          # runtime packages (pinned)
├── requirements-dev.txt      # + pytest, coverage, ruff
├── pyproject.toml            # pytest, coverage and ruff settings
├── .env.example              # copy to .env
├── config/
│   ├── settings/
│   │   ├── base.py           # shared settings (DB, DRF, JWT, logging, ...)
│   │   ├── dev.py            # local development (default for manage.py)
│   │   ├── prod.py           # shop server (default for wsgi.py)
│   │   └── test.py           # pytest
│   ├── urls.py
│   ├── wsgi.py / asgi.py
├── apps/
│   ├── core/                 # shared base model, error handler, pagination, health check
│   ├── accounts/             # User (with role), RolePermission, permission catalogue, JWT login/logout
│   ├── catalog/              # Unit, Category, Product (+ fixed-weight packs), prices, CSV import/export
│   ├── parties/              # Customer (walk-in + wholesale, address + map location), one-day credit (warnings only)
│   ├── sales/                # Billing: carts, bills (CB/WS), credit notes (CN), outstanding, customer history
│   ├── reports/              # Read-only report figures (today's dashboard, sales per day); no models
│   └── audit/                # AuditLog (append-only), audit-logs API, read-only admin
├── docs/                     # api_intro.md (Swagger intro) + openapi.yaml (generated schema)
├── tests/                    # pytest suite, same layout as the code: tests/apps/<app>/test_<module>.py
├── data/                     # SQLite database lives here (git-ignored)
└── logs/                     # log files in production (git-ignored)
```

The plan adds these apps later: `parties`, `catalog`, `inventory`, `production`, `sales`, `expenses`, `reports` and `documents`. Each one keeps its business rules in `services.py` (see §2 of the plan).

---

## Quick start (development)

Linux / macOS:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env              # then edit if needed
python manage.py migrate
python manage.py createsuperuser  # this user gets the OWNER role
python manage.py runserver
```

Windows (PowerShell):

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Then open:

| URL | What |
|---|---|
| http://127.0.0.1:8000/api/docs/ | Swagger UI: interactive API docs (*Try it out* + *Authorize*) |
| http://127.0.0.1:8000/api/redoc/ | ReDoc: the same docs, easier to read end to end |
| http://127.0.0.1:8000/api/schema/ | OpenAPI schema (for generating the frontend client) |
| http://127.0.0.1:8000/admin/ | Django admin (Owners only, read-only: staff, permission switches, audit log) |
| http://127.0.0.1:8000/api/v1/health/ | Health check |

To reach the app from another device in the shop (tablet, second PC), run `python manage.py runserver 0.0.0.0:8000` and add the PC's LAN IP to `DJANGO_ALLOWED_HOSTS` in `.env`.

---

## API available now

All endpoints are under `/api/v1/`. Apart from `health/`, `auth/login/` and `auth/token/refresh/`, every request needs a valid access token in the header `Authorization: Bearer <access>`.

| Method | Endpoint | Who | Description |
|---|---|---|---|
| GET | `health/` | public | App and database status (never rate-limited) |
| POST | `auth/login/` | public | `{username, password}` → `{access, refresh, user}`. `user` includes `role`, `permissions` and `must_change_password`. Errors: `INVALID_CREDENTIALS`, `ACCOUNT_LOCKED`. |
| POST | `auth/token/refresh/` | public | `{refresh}` → new `{access, refresh}`. Each refresh token works once. Refused for deactivated or locked accounts and for tokens issued before a password change. |
| POST | `auth/logout/` | logged in | `{refresh}` → 205; the refresh token is blacklisted |
| GET / PATCH | `auth/profile/` | logged in | Your own profile. Name, email and phone can be edited; role and username cannot. |
| POST | `auth/change-password/` | logged in | `{old_password, new_password}` → new `{access, refresh}`. **All your other sessions end**: every refresh token is blacklisted and older access tokens are refused. |
| POST | `auth/signup/` | **Owner** | Create a staff account: `{username, password, role?, first_name?, last_name?, email?, phone?}` → 201. The role defaults to `EMPLOYEE`, and the password is temporary. |
| POST | `auth/forgot-password/` | **Owner** | `{username, new_password}` → 204. Sets a temporary password for a staff member who forgot theirs; all their sessions end and their login lock is cleared. |

**Owner screens** (all need an Owner; see `apps/accounts/filters.py` and `apps/audit/filters.py` for every filter):

| Method | Endpoint | Description |
|---|---|---|
| GET | `auth/permissions/` | The permission catalogue, grouped (any logged-in user) |
| GET | `users/` | Staff list. Filters: `role`, `role__in=CASHIER,EMPLOYEE`, `is_active`, `is_locked`, `must_change_password`, `joined_from`, `joined_to`; `search=`; `ordering=` |
| GET / PATCH | `users/{id}/` | One account / edit name, email, phone, role (no PUT, no DELETE) |
| POST | `users/{id}/deactivate/` · `activate/` · `unlock/` | Deactivate needs `{reason}` and ends their sessions |
| GET / PATCH | `roles/` · `roles/{role}/` | Roles and permission switches: `{"permissions": {"costs.view": true, "reports.profit": null}}` |
| POST | `roles/{role}/reset/` | Back to the role's default permissions |
| GET | `audit-logs/` · `audit-logs/{id}/` | Newest first. Filters: `action`, `action_prefix=user.`, `status`, `actor`, `actor_username`, `target_type=accounts.user`, `target_id`, `request_id`, `date_from`, `date_to` (shop-local dates); `search=` |

### Products and customers (Feature 2)

All under `/api/v1/`. `catalog.view` = every role; `catalog.manage` and `customers.manage` = Owner and Manager; `customers.view` = Owner, Manager and Cashier. Nothing is deleted: DELETE and PUT answer 405, so deactivate instead. Every change is written to the audit log.

| # | Method | Endpoint | Purpose | Service functions used |
|---|---|---|---|---|
| 1 | GET | `catalog/units/` | List units (PCS, KG ...) with product counts; 5 per page | `catalog.services.units_with_counts` |
| 2 | POST | `catalog/units/` | Create a unit (e.g. BOX) | `create_unit` |
| 3 | GET | `catalog/units/{id}/` | One unit | `units_with_counts` |
| 4 | PATCH | `catalog/units/{id}/` | Edit name/symbol/decimal rules (locked once used) | `update_unit` |
| 5 | POST | `catalog/units/{id}/deactivate/` | Deactivate (refused while active products use it) | `set_unit_active` |
| 6 | POST | `catalog/units/{id}/activate/` | Activate | `set_unit_active` |
| 7 | GET | `catalog/categories/` | List categories in tab order with product counts; 10 per page | `categories_with_counts` |
| 8 | POST | `catalog/categories/` | Create a category | `create_category` |
| 9 | GET | `catalog/categories/{id}/` | One category | `categories_with_counts` |
| 10 | PATCH | `catalog/categories/{id}/` | Rename / change sort order | `update_category` |
| 11 | POST | `catalog/categories/{id}/deactivate/` | Deactivate (refused while it has active products) | `set_category_active` |
| 12 | POST | `catalog/categories/{id}/activate/` | Activate | `set_category_active` |
| 13 | POST | `catalog/categories/reorder/` | Set the tab order (every id, in order) | `reorder_categories` |
| 14 | GET | `catalog/products/` | List products with both prices; filters, search, ordering; 15 per page | (queryset + `ProductFilter`) |
| 15 | POST | `catalog/products/` | Create a product or fixed-weight pack; automatic code; `warnings` | `create_product` |
| 16 | GET | `catalog/products/{id}/` | One product with its packs / weighed product | (queryset) |
| 17 | PATCH | `catalog/products/{id}/` | Edit a product (price changes audited separately) | `update_product` |
| 18 | POST | `catalog/products/{id}/deactivate/` | Deactivate (warns if its packs are still on sale) | `set_product_active` |
| 19 | POST | `catalog/products/{id}/activate/` | Activate | `set_product_active` |
| 20 | GET | `catalog/products/screen/?channel=retail\|wholesale` | Billing-screen data: products by category with the channel's price | `screen_products` |
| 21 | POST | `catalog/products/bulk-price-update/` | Bulk % / ₹ price change with rounding; dry run by default | `bulk_update_prices` |
| 22 | GET | `catalog/products/export/` | Products as CSV (list filters apply; wholesale rate card) | `catalog.csv_io.export_products` |
| 23 | GET | `catalog/products/import-template/` | CSV template with example rows | `catalog.csv_io.import_template` |
| 24 | POST | `catalog/products/import/` | CSV import, dry run by default, all-or-nothing | `catalog.csv_io.import_products` → `create_product`, `update_product`, `set_product_active`, `create_category` |
| 25 | GET | `customers/` | List wholesale customers with address, `latitude`, `longitude`, `map_url` and credit status (`?include_walk_in=true`) | `parties.services.credit_status`, `map_url` (per row) |
| 26 | POST | `customers/` | Create a wholesale customer: name, phone, **address** and **map location** (`latitude` + `longitude` or `map_link`) required; automatic code; `warnings` | `create_customer` → `parse_location`, `location_warnings` |
| 27 | GET | `customers/{id}/` | One customer with location, `map_url` and full credit status | `credit_status`, `map_url` |
| 28 | PATCH | `customers/{id}/` | Edit name, contact, phones, address, map location, notes (address and location can't be cleared) | `update_customer` → `parse_location` |
| 29 | POST | `customers/{id}/deactivate/` | Deactivate (refused with dues; never the walk-in) | `set_customer_active` |
| 30 | POST | `customers/{id}/activate/` | Activate | `set_customer_active` |
| 31 | GET | `customers/{id}/credit/` | Credit status: limit, outstanding, overdue, status word | `credit_status` (→ `get_credit_figures`) |
| 32 | PATCH | `customers/{id}/credit/` | Change credit limit / hold (reason required) | `update_credit_settings` |
| 33 | GET | `customers/walk-in/` | The built-in walk-in customer (C0000) | `get_walk_in_customer` |
| 34 | GET | `customers/export/` | Wholesale customers as CSV (with `latitude`, `longitude`) | `parties.csv_io.export_customers` |
| 35 | GET | `customers/import-template/` | CSV template (one row with coordinates, one with a `map_link`) | `parties.csv_io.import_template` |
| 36 | POST | `customers/import/` | CSV import, dry run by default, all-or-nothing; new customers need address + `latitude`/`longitude` (or `map_link`) | `parties.csv_io.import_customers` → `create_customer`, `update_customer`, `update_credit_settings` |

**Used by Billing later** (no endpoint of their own):
- `catalog.services.resolve_price(customer, product)`: walk-in pays retail, wholesale pays wholesale.
- `channel_for(customer)`.
- `parties.services.check_credit(customer, unpaid_amount)`: warnings only, **never blocks**.
- `due_date_for(bill_date)`: the next day.
- `get_credit_figures(customer)`.

### Billing (Feature 3)

All under `/api/v1/sales/`:
- **Bill numbers:** `CB` (counter) / `WS` (wholesale) / `CN` (credit note) + 2-digit financial year + 7 digits, e.g. `CB260000001`. Gap-free; they restart every 1 April.
- **Amounts:** 2 decimals, never rounded to the rupee.
- **Locked bills:** a finalized bill never changes (service, model and database triggers).
- **Payment:** cash **or** UPI for the full amount, or credit (due the next day).
- **Credit:** it never blocks; warnings are acknowledged by the cashier.
- **Discounts:** above 2 % need the Owner or a Manager.

| # | Method | Endpoint | Purpose | Service functions used |
|---|---|---|---|---|
| 1 | GET | `carts/` | Open and held carts (held bills at any counter) | `carts.visible_carts`, `carts.cart_view` |
| 2 | POST | `carts/` | Start a cart (walk-in by default) | `carts.create_cart` |
| 3 | GET | `carts/{id}/` | The cart with live prices, totals, discount %, credit warnings | `carts.cart_view` → `pricing.price_cart`, `parties.check_credit` |
| 4 | PATCH | `carts/{id}/` | Change customer (re-prices), bill discount, label, note, hold/resume | `carts.update_cart` |
| 5 | POST | `carts/{id}/items/` | Add a product (merges with an existing line) | `carts.add_item` |
| 6 | PATCH | `carts/{id}/items/{item_id}/` | Change quantity / line discount | `carts.update_item` |
| 7 | DELETE | `carts/{id}/items/{item_id}/` | Remove a line | `carts.remove_item` |
| 8 | POST | `carts/{id}/clear/` | Remove every line | `carts.clear_cart` |
| 9 | POST | `carts/{id}/discard/` | Throw the cart away (no number used) | `carts.discard_cart` |
| 10 | POST | `carts/{id}/checkout/` | Make the bill: number, copies, payment, credit warnings, outstanding | `checkout.checkout` → `numbering.next_document_number`, `pricing.price_cart`, `parties.check_credit`, `parties.due_date_for` |
| 11 | GET | `invoices/` | Bills (filters: dates, customer, channel, payment, status, overdue, number) | `invoices.visible_invoices` |
| 12 | GET | `invoices/{id}/` | One bill with lines and its credit note | `invoices.visible_invoices` |
| 13 | POST | `invoices/{id}/mark-paid/` | Credit → paid in full by cash or UPI | `invoices.mark_paid` |
| 14 | POST | `invoices/mark-paid/` | Mark several bills of one customer paid | `invoices.mark_paid_bulk` |
| 15 | POST | `invoices/{id}/undo-paid/` | Paid → credit (correction, reason required) | `invoices.undo_paid` |
| 16 | POST | `invoices/{id}/cancel/` | Cancel the whole bill with a credit note (paid: full refund) | `invoices.cancel_invoice` → `numbering.next_document_number` |
| 17 | GET | `credit-notes/` | Credit notes (filters: dates, customer, refund mode) | `invoices.visible_credit_notes` |
| 18 | GET | `credit-notes/{id}/` | One credit note with its lines | `invoices.visible_credit_notes` |
| 19 | GET | `outstanding/` | Who owes money, overdue, oldest due date, totals | `outstanding.outstanding_summary` |
| 20 | GET | `outstanding/{customer_id}/` | One customer's unpaid bills (to mark them paid) | `outstanding.customer_outstanding` |
| 21 | GET | `sequences/` | CB / WS / CN: last and next number this financial year | `numbering.sequence_overview` |
| 22 | GET | `sequences/documents/` | The numbers used: bills and credit notes in one list (filters: series, dates, search), with a count and first/last number per series | `numbering.document_register`, `numbering.register_summary` |

(Service modules are in `apps/sales/services/`.)

**Who can do what** (defaults):

| Action | Owner | Manager | Cashier | Employee |
|---|:-:|:-:|:-:|:-:|
| Counter (walk-in) and wholesale billing | ✅ | ✅ | ✅ | ❌ |
| Mark paid / undo paid | ✅ | ✅ | ✅ | ❌ |
| Discounts above 2 % | ✅ | ✅ | ❌ | ❌ |
| Cancel bills | ✅ | ✅ | ❌ | ❌ |
| See all bills | ✅ | ✅ | today's, unpaid, and payment changed today | ❌ |
| Customer account and purchase history (Feature 4) | ✅ | ✅ | ❌ | ❌ |

**Check the cached balances** (e.g. nightly): `python manage.py check_outstanding` (add `--fix` to correct).

**Django admin** (`/admin/`): Owners only, and **read-only**. It shows staff accounts, permission switches and the audit log. The only actions are unlock / deactivate / activate, and they go through the same rules and audit log as the API.

There is **no public sign-up and no email reset**. The Owner creates every account (the first Owner with `python manage.py createsuperuser`) and resets forgotten passwords.

**Temporary passwords:** after `signup` or `forgot-password`, the person can log in but gets 403 `PASSWORD_CHANGE_REQUIRED` everywhere except `profile`, `change-password` and `logout` until they choose their own password.

### Customer account (Feature 4)

Every **wholesale customer** now needs a text **address** and a **map location** (the walk-in customer has neither):
- Send `latitude` + `longitude` (e.g. the phone's "use my current location"; rounded to 6 decimals), **or** `map_link`: a Google Maps link from the browser's address bar (`@lat,lng`, `?q=lat,lng`, `!3d…!4d…`) or the "12.975526, 77.606934" text shown when you long-press a place in Google Maps.
- Short share links (`maps.app.goo.gl/…`) don't contain the coordinates: 400 `MAP_LINK_NO_COORDINATES`. Out of range or 0, 0: 400 `INVALID_LOCATION`. Outside India: saved with the warning `LOCATION_OUTSIDE_INDIA`.
- Every customer reply has `map_url` (`https://www.google.com/maps/search/?api=1&query=lat,lng`), which opens the Google Maps app on a phone or the website on the PC.
- The database also refuses a wholesale customer without an address or location.

Two new read-only endpoints, under `/api/v1/`. Both need `customers.view` **and** `sales.view_history`, so by default only the **Owner and Manager** can use them (Cashier and Employee get 403). The walk-in customer answers 409 `WALK_IN_CUSTOMER`.

| # | Method | Endpoint | Purpose | Service functions used |
|---|---|---|---|---|
| 1 | GET | `customers/{id}/account/` | The customer (with address, location, `map_url`), what they owe **now** (outstanding, overdue, unpaid bills, oldest due date, credit status), totals for the period, and **every product bought** with total quantity, bills, amount, average price, first and last date. `?date_from=`, `?date_to=`, `?ordering=-amount\|-quantity\|name\|-last_bought` | `history.customer_account` → `purchase_period`, `account_outstanding` (→ `outstanding.credit_figures_for`, `unpaid_invoices`, `parties.credit_status`), `period_totals`, `items_purchased` |
| 2 | GET | `customers/{id}/purchases/` | **Day by day**, newest first: each day's bills (cancelled ones marked, with the credit note number) and items, with day totals. `?date_from=`, `?date_to=`, `?date=` (one day), `?page=`, `?page_size=` (days; 31 by default, max 366) | `history.purchase_history` → `purchase_period`, `period_totals`, `purchase_days`; then `day_details` for the page |

(Service module: `apps/sales/services/history.py`.) What counts as a purchase:
- the customer's **finalized** bills, by bill date; cancelled bills are left out of quantities and amounts;
- quantities per product in its own unit (pcs or kg, 3 decimals); fixed-weight packs are their own rows and never added into kg;
- amounts are the lines' net amounts after line and bill discounts, 2 decimals, never rounded;
- outstanding money is always as of today, whatever the dates;
- `date_from` after `date_to`, or an unreadable date: 400 `INVALID_DATE_RANGE`.

### Reports (first part: the dashboard)

Read-only, under `/api/v1/reports/`. No new tables and no new permission codes; the figures are worked out from the bills and credit notes.

| # | Method | Endpoint | Purpose | Service functions used |
|---|---|---|---|---|
| 1 | GET | `reports/today/` | Today's figures for the Home page: sales (counter / wholesale; paid by cash / UPI / still on credit), money **received** today (including earlier credit bills paid today = `collected`), refunds from today's credit notes, `drawer` = received − refunds per mode, and sales per hour. Needs `reports.today` (Owner, Manager, Cashier) | `reports.services.today_summary` |
| 2 | GET | `reports/sales-by-day/?date_from=&date_to=` | Sales per day with empty days as 0.00 (default: the last 7 days; at most 366 days). Needs `reports.sales` (Owner, Manager) | `reports.services.sales_by_day` (dates checked by `sales.services.history.purchase_period`) |

Cancelled bills are left out of sales. Their money still counts as received (it came in), and the refund counts separately (it went out).

### Rate limits

| What | Limit | Setting in `.env` |
|---|---|---|
| `auth/login/` | 5 per minute per IP address | `LOGIN_THROTTLE_RATE` |
| Wrong passwords on one account | lock for 15 minutes after 10 in a row (any IP); the Owner can reset to unlock | `LOGIN_MAX_FAILED_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES` |
| `change-password`, `forgot-password` | 10 per hour per user | `PASSWORD_THROTTLE_RATE` |
| Anything else, logged out | 60 per minute per IP | `ANON_THROTTLE_RATE` |
| Anything else, logged in | 600 per minute per user | `USER_THROTTLE_RATE` |

Over the limit, the reply is 429 `THROTTLED`, with `details.retry_after` (seconds) and a `Retry-After` header. IP addresses come from the connection itself. The `X-Forwarded-For` header is ignored unless `NUM_PROXIES` is set (only do that behind your own reverse proxy), so it can't be faked to get round the login limit. The counters are kept in memory, which is right for the single-process shop server. If you ever run several worker processes, switch `CACHES` to a shared cache.

### Example

```bash
# Log in
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"username": "owner", "password": "your-password"}'

# Use the access token
curl -s http://127.0.0.1:8000/api/v1/auth/profile/ -H "Authorization: Bearer <access>"
```

**Token lifetimes:** the access token lasts 30 minutes and the refresh token 12 hours (one shift). Both can be changed in `.env`. Deactivating a user in the admin locks them out straight away.

### Roles

`OWNER`, `MANAGER`, `CASHIER` and `EMPLOYEE` (**the default for new users**). The role is included in the login response and inside the JWT. Only Owners get `is_staff` (Django admin access), and users are never deleted, only deactivated.

Each role has a set of **permission codes** (e.g. `sales.cancel_invoice`, `costs.view`), defined in `apps/accounts/permissions_catalog.py`. The Owner can switch any of them on or off for the other roles, except the four admin codes, which stay Owner-only. These switches are stored in the `RolePermission` table.

**Protecting endpoints** (`apps/accounts/permissions.py`):

```python
from apps.accounts.permissions import (
    ANY_ACTIVE_USER,
    ActionPermissionMixin,
    HasPermission,
    PermissionFieldsMixin,
)

# Every view by default: logged in, active, and no pending password change
# (IsActiveUser). A user with a temporary password gets 403 PASSWORD_CHANGE_REQUIRED
# everywhere except auth/profile/, auth/change-password/ and auth/logout/.

permission_classes = [HasPermission.for_codes("sales.cancel_invoice")]  # one view


class UserViewSet(ActionPermissionMixin, viewsets.ModelViewSet):  # per action
    required_permissions = {"list": "users.manage", "retrieve": "users.manage"}
    # an action missing from this table raises ImproperlyConfigured (deny by default)


class ProductSerializer(PermissionFieldsMixin, serializers.ModelSerializer):
    permission_fields = {"costs.view": ["avg_unit_cost"]}  # hidden from users without it
```

A denied request returns 403 `PERMISSION_DENIED` with `details.required`, and is written to the audit log. Business rules live in `apps/accounts/services.py`; serializers call those services when they save.

### Error format

Every error uses the same shape, whether it is a validation error, an auth problem, a 404, throttling, or a business rule:

```json
{ "error": { "code": "VALIDATION_ERROR", "message": "Some fields are invalid.", "details": { "username": ["This field is required."] } } }
```

Business rules in service code raise `apps.core.exceptions.DomainError`. It returns HTTP 409 by default:

```python
from apps.core.exceptions import DomainError

raise DomainError("This invoice is finalized and cannot be edited.", code="INVOICE_LOCKED")
```

### Conventions
- Money is sent and received as **strings** (`"1250.50"`) so no precision is lost. Use `Decimal` in code and never `float`.
- Dates use ISO format (`2025-04-01`). Times are in the `Asia/Kolkata` time zone.
- Lists are paginated: `?page=2&page_size=100` (maximum page size 200). Lists also accept `?search=` and `?ordering=`, and filtering uses `django-filter`.

---

## API documentation (Swagger)

- **Swagger UI** at `/api/docs/`. To call protected endpoints:
  1. Open `POST /auth/login/` → *Execute* → copy `access`.
  2. Click **Authorize** → paste the token.
  Swagger remembers the token across reloads.
- **ReDoc** at `/api/redoc/`; raw schema at `/api/schema/`.
- **`docs/openapi.yaml`**: the same schema as a file, for Postman/Insomnia or generating a frontend client.
  A test fails if it falls behind the code. Regenerate it after changing the API:
  ```bash
  python manage.py spectacular --file docs/openapi.yaml --validate --fail-on-warn
  ```
- The docs work **offline**: the Swagger UI/ReDoc files come from `drf-spectacular-sidecar`, not a CDN.
  They are turned off in production unless `API_DOCS_ENABLED=True`.

Where the documentation lives:

| File | What |
|---|---|
| `docs/api_intro.md` | The introduction at the top of the page (how to log in, roles, errors, rate limits) |
| `apps/accounts/api_docs.py`, `apps/audit/views.py`, `apps/core/views.py` | Per-endpoint summary, description, examples and specific errors |
| `apps/core/openapi.py` | The `ErrorResponse` format, plus a hook that adds the errors every endpoint can return (400/401/403/404/429) |
| `config/settings/base.py` → `SPECTACULAR_SETTINGS` | Title, tags, Swagger UI options |

## Tests and linting

```bash
pytest                      # run the test suite
coverage run -m pytest && coverage report
ruff check .                # lint
ruff format .               # auto-format
```

The tests use `config.settings.test`, which runs on an in-memory database with fast password hashing. **Note:** if `DJANGO_SETTINGS_MODULE` is set in your shell, it overrides the test setting. Run `unset DJANGO_SETTINGS_MODULE` first.

---

## Configuration (`.env`)

| Variable | Default | Notes |
|---|---|---|
| `DJANGO_SECRET_KEY` | dev-only key in dev | **Required in production.** |
| `DJANGO_DEBUG` | `True` in dev, always `False` in prod | |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,0.0.0.0` in dev | Required in prod. Include the shop PC's LAN IP. |
| `DJANGO_TIME_ZONE` | `Asia/Kolkata` | |
| `SQLITE_PATH` | `backend/data/bakery.sqlite3` | |
| `MEDIA_ROOT` | `backend/media` | Uploaded files (logo, supplier bill photos) |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_HOURS` | `30` / `12` | |
| `LOGIN_THROTTLE_RATE`, `PASSWORD_THROTTLE_RATE`, `ANON_THROTTLE_RATE`, `USER_THROTTLE_RATE` | `5/min`, `10/hour`, `60/min`, `600/min` | See Rate limits |
| `LOGIN_MAX_FAILED_ATTEMPTS`, `LOGIN_LOCKOUT_MINUTES` | `10`, `15` | Account lockout |
| `NUM_PROXIES` | `0` | Reverse proxies in front of the app |
| `CORS_ALLOWED_ORIGINS` | `localhost:5173`, `localhost:3000` in dev | Only needed if the frontend runs on another port or host |
| `API_DOCS_ENABLED` | `True` (dev), `False` (prod) | |
| `CSRF_TRUSTED_ORIGINS`, `USE_HTTPS` | empty / `False` | Production only. `USE_HTTPS=True` turns on secure cookies, HSTS and the redirect to HTTPS. |
| `LOG_LEVEL` | `INFO` | |

---

## Database notes (SQLite)

SQLite is set up for a few people working at the same time (see `config/settings/base.py`):

- `transaction_mode = IMMEDIATE`: each write takes the lock at the start of its transaction. Invoice numbers and stock updates therefore can't collide, and you won't get "database is locked" halfway through saving a bill.
- WAL journal mode: reports keep working while someone is billing.
- The database file is **the business's financial record**. Back it up every day; a backup command is planned for Phase 6. Never edit it by hand, and never delete `data/`.

---

## Production (shop PC): short version

Full deployment steps come in Phase 6 of the plan. In short:

```bash
export DJANGO_SETTINGS_MODULE=config.settings.prod   # wsgi.py already uses it
# .env: DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, DJANGO_DEBUG=False
python manage.py migrate
python manage.py collectstatic --noinput
python manage.py check --deploy
```

Then run the app with a production server: `pip install waitress` and `waitress-serve --port=8000 config.wsgi:application` on Windows, or gunicorn on Linux.

`check --deploy` shows HTTPS warnings (HSTS, SSL redirect, secure cookies) while `USE_HTTPS=False`. That is expected when the app is only used over plain HTTP on the shop's local network. Set `USE_HTTPS=True` once it is served over HTTPS.

---

## Next steps

Next come the rest of Phase 0 and then Phase 1 from the plan: `BusinessProfile`, financial-year and money helpers, `AuditLog`, and then the master data (categories, products, price lists, customers, suppliers).
