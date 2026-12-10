# Bakery Management System: Backend Plan

**Stack:** Python 3.12 · Django 5.2 LTS · Django REST Framework · djangorestframework-simplejwt · SQLite (for now)

**Status:** Plan only. Nothing has been built yet.

---

## 0. What this system must do (scope)

| Area | What it covers |
|---|---|
| **Billing** | Counter (walk-in) and wholesale invoices. Each financial year has its own invoice numbers with no gaps. Finalized invoices cannot be edited. A4 tax invoice PDF and 80 mm thermal receipt. |
| **Customers and credit** | Wholesale customers with their own price lists, a credit limit, part payments, the amount still owed, a ledger, and how old each debt is ("ageing"). Opening balances are copied over from the notebook. |
| **Inventory** | Raw materials, suppliers, purchases, and a stock ledger. Buying adds stock, production uses it up, and wastage and adjustments are recorded. Each material has a weighted average cost. |
| **Production and costing** | Every product has a recipe with versions. Each production batch uses up materials, and the system works out the real cost of one unit of each product. |
| **Reports** | Sales, profit and quantity by day, week, month, year and financial year. Top sellers, profit per product, who owes money, low stock, daily money collected, and a simple profit and loss. |
| **Users** | Login with JWT, roles (Owner, Manager, Cashier, Employee), and an audit trail of important actions. |

### Not in version 1 (planned for later)
- Credit notes and partial returns. In v1, a wrong invoice is **cancelled** and a new one is made.
- Money the bakery owes suppliers (we only record whether a purchase was paid).
- Sub-recipes, where one product is an ingredient of another (for example cream used in several cakes).
- More than one shop, online orders, GST e-invoicing (IRN), and printing straight to the receipt printer with ESC/POS commands.
- Tracking expiry dates of individual batches.

---

## 1. Assumptions to confirm before building

These are my guesses. Each one changes the data model, so please confirm or correct them first.

1. **Country and tax:** I've assumed **India**: GST, financial year **1 April to 31 March**, prices in ₹. The tax rate and HSN code are set per product, and the tax is split into CGST+SGST (same state) or IGST (another state). The financial year start month is a setting.
2. **GST registration:** Is the bakery a regular GST registrant? Under the *composition scheme* you must issue a **"Bill of Supply"** with no tax shown, not a "Tax Invoice". This is a setting that changes the title and tax section of the bill.
3. **Prices include tax?** I've assumed counter prices **include tax** (the price on the shelf is the price paid) and wholesale price lists **leave tax out**. This can be set for each price list.
4. **Invoice series:** Counter and wholesale have separate numbering series by default. They might look like `CS/25-26/00001` and `WS/25-26/00001`, or use a single series if you prefer. GST allows at most 16 characters.
5. **Rounding:** The invoice total is rounded to the nearest ₹1, and a "Round off" line appears on the bill.
6. **Selling out of stock:** A counter sale is **never blocked** because the system thinks stock is 0, because people forget to enter production. Stock is allowed to go negative and is flagged in reports. Materials work the same way.
7. **Products sold by weight:** Some items are sold by the kg (cakes, cookies). Quantities allow 3 decimal places.
8. **Bought-in items:** Some items are bought and resold without being made (soft drinks, for example). They are marked "not manufactured", and their cost comes from purchases.
9. **Where it runs:** One PC in the shop (Windows or Linux), used by 1–5 people on the shop's local network. SQLite is fine for this (see §10).

**Answers received so far** (these replace the guesses above where they differ):
- **Not GST-registered (yet).** No GST, HSN codes, tax rates or tax invoices for now, which settles assumptions 2 and 3. Bills are plain bills with no tax lines, so the Billing feature must be re-planned on that basis (the A4 "Tax Invoice" in §11 becomes an A4 bill). The data model leaves room to add GST later if the bakery registers.
- **Units:** pieces and kg only for now. Egg puff, chicken puff and veg puff are sold by the piece. **Tea cake** is weighed for every sale (per kg). **Plum cake** is sold both ways: weighed per kg, **and** as fixed packs of 250 g, 500 g and 1 kg with their own prices. No boxes yet (assumption 7).
- **Wholesale prices differ** from retail prices, and there is **one wholesale rate for all wholesale customers**. No customer-specific price lists.
- **Credit is for one day:** each credit bill must be paid the next day. The shop is **open every day**, so "next day" is simply the next calendar day.
- **Credit never blocks billing.** Overdue bills, going over the credit limit, a customer on hold: in **every** case the system only **warns**, and the cashier decides.
- **Old notebook dues stay in the notebook.** No opening balances are entered in the system; outstanding amounts and credit limits count only bills made in the system. This changes the earlier sketch: the `OPENING_BALANCE` documents and notebook import in §5.6, §6.4 and §6.6 are dropped.
- **Credit limits and credit hold:** Owner and Manager may change them.
- **Walk-in:** one anonymous walk-in customer only.
- **Cashiers may see wholesale prices.**
- **Products have no codes or short names**, and there is **no barcode scanner**. The product list is on paper, but CSV import is wanted.
- **Size:** about **100 products** and **30–35 wholesale customers**.
- **Billing (Feature 3):**
  - **Bill numbers:** bill type + 2-digit year + 7-digit number, e.g. `CB260000001` (counter bill) and `WS260000001` (wholesale). This replaces assumption 4.
  - **Amounts:** always 2 decimals and **never rounded** to the rupee. This replaces assumption 5.
  - **Discounts:** a cashier may give at most **2 %**.
  - **Who does what:**
    - cashiers may bill wholesale customers too;
    - Owner, Manager and Cashier may mark a bill paid.
  - **Payment:** cash **or** UPI for the full amount; no part payments, and no payment system yet.
  - **Cancelling:** a paid bill may be cancelled, and then the full amount is given back. No partial returns.
  - **Numbering:** bill numbers **reset every financial year** (1 April), and credit notes use the **same pattern** (`CN260000001`).
  - **Undo paid:** Owner, Manager **and Cashier** may undo a "paid" mark.
- **Customer account (Feature 4):**
  - Every wholesale customer must have **both** a **text address** and a **map location**.
  - **Only Owner and Manager** see a customer's full purchase history and amounts.
  - Plum-cake **packs stay their own rows**, never mixed with plum cake's kg.
  - A printable customer statement is **not needed now**; it will be done with printing as a whole, later.

---

## 2. High-level architecture

```
Frontend (later; web UI / POS screen)
        │  JSON over HTTPS, JWT Bearer token
        ▼
Django + DRF  (/api/v1/...)
  ├─ views/serializers   → input checks, permissions, shaping the response (no business rules here)
  ├─ services.py         → ALL business rules (finalize invoice, record payment,
  │                        post purchase, complete batch, ...), each one inside transaction.atomic()
  ├─ selectors.py        → read-only queries for reports
  ├─ models.py           → data + database constraints + guards against editing locked records
  └─ documents/          → PDF output (A4 invoice, 80mm receipt)
        │
        ▼
SQLite (WAL mode, IMMEDIATE transactions)  → daily backups
```

**Main rules**
- **The server calculates all totals.** The client sends only product, quantity and (if allowed) a discount or price override. The server looks up prices, tax, totals and cost.
- **Money is always `Decimal`, never `float`.** This applies to models, calculations and JSON (DRF sends decimals as strings).
- **Finished documents are snapshots.** An invoice line stores the product name, HSN, price, tax rate and *unit cost at the time of sale*. Customer name, address and GSTIN are copied onto the invoice. Reprinting an invoice from 2 years ago gives exactly the same result, even if the product or customer has changed since.
- **Nothing that has money or stock history is deleted.** Masters (products, customers, materials) are marked `is_active=False` instead. Foreign keys use `on_delete=PROTECT`.
- **Stock is tracked in a ledger.** Every stock change is a movement row. `current_stock` on the item is a cached total, updated in the same transaction as the movement.

---

## 3. Project layout

```
bakery/
├── manage.py
├── pyproject.toml / requirements.txt
├── .env.example
├── config/
│   ├── settings/ base.py, dev.py, prod.py
│   ├── urls.py
│   └── wsgi.py
├── apps/
│   ├── core/         # BusinessProfile, financial-year helpers, money helpers, shared base models
│   ├── accounts/     # User, roles, permission catalogue, JWT endpoints (see Feature1)
│   ├── audit/        # AuditLog, request context, audit API (see Feature1)
│   ├── parties/      # Customer, Supplier
│   ├── catalog/      # Category, Product, PriceList, PriceListItem, TaxRate
│   ├── inventory/    # RawMaterial, Purchase, PurchaseLine, MaterialMovement, StockAdjustment
│   ├── production/   # Recipe, RecipeItem, ProductionBatch, BatchConsumption, ProductMovement
│   ├── sales/        # Invoice, InvoiceLine, DocumentSeries, InvoiceSequence, Payment, PaymentAllocation
│   ├── expenses/     # ExpenseCategory, Expense (for P&L)
│   ├── reports/      # no models; selectors + report endpoints
│   └── documents/    # PDF renderers + fonts + templates
├── scripts/          # backup, restore, import-from-spreadsheet
└── tests/
```

### Dependencies
| Package | Why |
|---|---|
| `Django~=5.2` | LTS release, supported until April 2028. Needs **≥5.1** for the SQLite `transaction_mode` / `init_command` options used in §10. |
| `djangorestframework` | The API |
| `djangorestframework-simplejwt` (+ `token_blacklist` app) | JWT login, refresh-token rotation, logout |
| `django-filter` | Filters on list endpoints (date range, customer, status) |
| `drf-spectacular` | OpenAPI schema + Swagger UI, so the frontend can be built against it |
| `django-cors-headers` | If the frontend is served from another origin |
| `reportlab` | PDF output. Pure Python, so no system libraries are needed (this matters on a Windows shop PC). Easy to make receipts of any length. |
| `num2words` | "Rupees One Thousand Two Hundred Only" (`lang="en_IN"`) |
| `django-environ` | Settings and secrets from `.env` |
| `whitenoise` | Serves static files (admin, API docs) without nginx |
| `waitress` (Windows) / `gunicorn` (Linux) | Production server |
| Dev: `pytest-django`, `factory-boy`, `freezegun`, `ruff`, `coverage` | Tests and linting |

---

## 4. Shared conventions (`core`)

### 4.1 Money and quantity fields
| Kind | Field | Example |
|---|---|---|
| Money (totals, prices) | `DecimalField(max_digits=12, decimal_places=2)` | 1250.50 |
| Unit cost (cost per gram can be tiny) | `DecimalField(max_digits=14, decimal_places=6)` | 0.045200 |
| Quantities | `DecimalField(max_digits=14, decimal_places=3)` | 2.500 kg, 12.000 pcs |
| Tax rate % | `DecimalField(max_digits=5, decimal_places=2)` | 5.00, 18.00 |

- `core/money.py` provides `q2(x)` (round to 2 places, `ROUND_HALF_UP`), `round_to_rupee(x)`, and `split_gst(tax) -> (cgst, sgst)`, which gives `cgst = q2(tax/2)` and `sgst = tax - cgst` so the two halves always add up exactly.
- **SQLite warning:** SQLite has no real decimal type and can sum numbers as floats. Django fixes the precision when reading. Invoice totals are worked out **in Python** and saved on the invoice. SQL `SUM()` is used only for reports, and the result is rounded again.

### 4.2 Base model
`TimeStampedModel`: `created_at`, `updated_at`, `created_by` (FK User, nullable).

### 4.3 Financial year
- The `BusinessProfile.fy_start_month` setting defaults to 4 (April).
- `fy_for(date) -> FY(start=date(2025,4,1), end=date(2026,3,31), label="25-26")`.
- Every numbered document takes its financial year from its **document date**, not from `created_at`.

### 4.4 Time
`TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True`. Business dates (invoice date, purchase date, batch date) are stored as `DateField` in local time. Reports group by these local dates.

### 4.5 BusinessProfile (single row)
Fields: legal name, trade name, address, state + state code, phone, email, GSTIN, FSSAI licence number (in India it must appear on bills), `gst_scheme` (REGULAR / COMPOSITION / UNREGISTERED), `fy_start_month`, invoice footer text and terms, bank or UPI details for wholesale invoices, logo, `allow_negative_stock` (default True), `default_rounding` (RUPEE).

### 4.6 AuditLog
Full design: **Feature1 → F1.4**. Summary: `AuditLog(user, action, model, object_id, object_repr, changes JSON, ip, timestamp)`. Written by services for key actions: finalize or cancel invoice, record or void payment, price list change, stock adjustment, complete batch, user or role change, and backdated invoices. Nobody can edit it, and it is read-only in the admin.

---

## 5. Data model by app

> PK = id (auto). Every model also has the `TimeStampedModel` fields. "snap" means a value copied at finalize time.

### 5.1 `accounts`
- **User**: custom user model (`AbstractUser`), created **from day one** because it is very hard to switch later. Fields: `phone`, `role` (OWNER / MANAGER / CASHIER / EMPLOYEE), `is_active`. Full design: **Feature1**.
- Permissions are checked with DRF permission classes based on role (see §7).

### 5.2 `parties`
- **Customer**
  - `type`: WALK_IN / WHOLESALE
  - `name`, `contact_person`, `phone`, `email`, `billing_address`, `state`, `state_code`, `gstin` (optional, format checked)
  - `price_list` (FK PriceList, nullable → falls back to the default retail price)
  - `credit_limit` (Decimal, 0 = no credit allowed), `payment_terms_days` (for example 15)
  - `opening_balance`, `opening_balance_date`: the amount owed from the notebook on go-live day
  - `is_active`, `notes`
  - One built-in **"Walk-in Customer"** record is used for counter bills. A counter bill can also carry a name or phone typed in on the spot without creating a customer.
  - Cached: `outstanding_balance`, updated by the invoice and payment services. There is also a `recompute_outstanding()` check to confirm it.
- **Supplier**: `name`, `phone`, `gstin`, `address`, `notes`, `is_active`.

### 5.3 `catalog`
- **Category**: `name`, `sort_order` (Breads, Cakes, Cookies, Snacks...).
- **Product**
  - `code` (short SKU, unique), `name`, `category`, `barcode` (optional)
  - `sale_unit`: PCS / KG / DOZEN / BOX (quantity decimals allowed for KG)
  - `hsn_code`, `tax_rate` (%), `retail_price` (counter price)
  - `is_manufactured` (True → has a recipe and production; False → bought and resold)
  - `track_stock` (default True)
  - Cached: `current_stock`, `avg_unit_cost` (weighted average from batches or purchases)
  - `is_active`
- **PriceList**: `name` ("Hotel rates", "Bakery partners"), `prices_include_tax` (bool), `is_active`.
- **PriceListItem**: `price_list`, `product`, `price`. Each product appears once per price list (`unique(price_list, product)`).

**How a price is found** (in `catalog/services.py: resolve_price(product, customer)`):
1. The customer's price list has this product → use it.
2. Otherwise use `product.retail_price`, which includes tax.
3. A manual price override on the line is allowed only if the role has the `sales.override_price` permission, and it is written to the audit log.

### 5.4 `inventory`
Units are kept simple. Each material has a **base unit**, one of `G`, `ML` or `PCS`, and all stored quantities use that base unit. Grams keep yeast and salt amounts accurate. The API also accepts kg/L and converts (`1 kg = 1000 g`).

- **RawMaterial**
  - `name` (Maida, Sugar, Butter, Eggs, Cake box 1 kg...), `category` (ingredient / packaging)
  - `base_unit` (G / ML / PCS)
  - `purchase_unit_name` + `purchase_unit_factor` (for example "bag" = 50000 g, "tray" = 30 pcs), so a purchase can be entered as "2 bags"
  - `reorder_level` (base units): this is the "about to finish" threshold
  - Cached: `current_stock`, `avg_cost` (per base unit), `last_purchase_cost`
  - `is_active`
- **Purchase** (header)
  - `supplier`, `supplier_bill_no`, `bill_date`, `status` (DRAFT / POSTED / VOIDED)
  - `subtotal`, `tax_amount`, `other_charges` (transport), `total`
  - `payment_status` (PAID / UNPAID, informational only in v1), `notes`, `attachment` (photo of the supplier bill, optional)
- **PurchaseLine**: `purchase`, `material`, `qty_entered`, `unit_entered` (kg / g / bag ...), `qty_base` (converted), `rate`, `tax_rate`, `line_total`, `unit_cost_base` (landed cost per base unit, with other charges shared across lines by value).
- **MaterialMovement** (the stock ledger)
  - `material`, `date`, `qty` (**signed**, in base units), `unit_cost`, `value`
  - `reason`: OPENING / PURCHASE / PURCHASE_VOID / PRODUCTION / ADJUSTMENT / WASTAGE
  - `ref_type` + `ref_id` (or nullable FKs: `purchase_line`, `batch`, `adjustment`)
  - `balance_after` (running stock, useful for checking)
- **StockAdjustment**: `date`, `reason` (COUNT_CORRECTION / WASTAGE / SPOILAGE / OTHER), `notes`, lines with `material` + signed `qty`. Used after a physical stock count ("we actually have 12 kg sugar, system says 15"). Manager or Owner only.

**Weighted average cost** (updated when a purchase is posted):
```
if current_stock <= 0:  new_avg = incoming_unit_cost
else:                   new_avg = (stock*avg + in_qty*in_cost) / (stock + in_qty)
```
Voiding a purchase posts the reverse movement at the same unit cost and recalculates the average, with a guard so it never goes negative. Posted purchases cannot be edited. To fix one, void it and re-enter it.

### 5.5 `production`
- **Recipe** (versioned)
  - `product`, `version` (1, 2, 3...), `yield_qty` (for example 1 recipe batch = 24 pcs, or 3.5 kg), `is_active` (only one active version per product), `notes`
  - **Locked once any batch uses it.** Changing the recipe creates a new version, so old batch costs stay correct.
  - Packaging (boxes, butter paper) can be added as a "material" in the recipe so it is counted in the cost.
- **RecipeItem**: `recipe`, `material`, `qty` (base units per 1 recipe yield).
- **ProductionBatch**
  - `batch_no` (auto, for example `PB-25-26-00012`), `date`, `product`, `recipe` (version used)
  - `multiplier` (how many times the recipe was made, for example 2.5)
  - `expected_output` (= yield × multiplier), `actual_output` (good units), `rejected_qty`
  - `overhead_cost` (optional: gas, electricity, labour per batch; a per-product default can fill this in)
  - `status`: DRAFT / COMPLETED / VOIDED
  - Cached on completion: `material_cost`, `total_cost`, `unit_cost = total_cost / actual_output`
- **BatchConsumption**: `batch`, `material`, `planned_qty` (from recipe × multiplier), `actual_qty` (can be edited before completion because real life differs), `unit_cost` (material avg cost at completion), `value`.
- **ProductMovement** (ledger for finished goods)
  - `product`, `date`, `qty` (signed), `unit_cost`, `reason`: OPENING / PRODUCTION / SALE / SALE_CANCEL / PURCHASE (bought-in items) / WASTAGE / ADJUSTMENT
  - Links to the batch, invoice line or adjustment.
  - Daily **unsold or expired goods wastage** is recorded here, so the cost of throwing away bread shows up in P&L.

**What happens when a batch is completed** (`complete_batch`, atomic):
1. Lock the batch (must be DRAFT) and check that `actual_output > 0`.
2. For each consumption line, take the material's current `avg_cost`, write a negative MaterialMovement, and update `current_stock`.
3. `material_cost = Σ(actual_qty × unit_cost)`, `total_cost = material_cost + overhead_cost`, `unit_cost = total_cost / actual_output`.
4. Write a positive ProductMovement (`actual_output` at `unit_cost`). Update the product's `current_stock` and its weighted `avg_unit_cost`.
5. Write to the audit log. The batch is now read-only. A mistake is fixed by **void**, which reverses all the movements.

**Standard (expected) cost:** `GET /products/{id}/cost-breakdown/` works out what the active recipe costs at *today's* material prices, ingredient by ingredient. It compares that with the retail price and each price list to show margin and margin %. This answers "which products make money?" **even before any production batches are recorded**.

**Which cost a sale uses** (saved on each invoice line when the invoice is finalized):
1. `product.avg_unit_cost`, if there is production or purchase history.
2. Otherwise the standard recipe cost at current material prices.
3. Otherwise 0, with `cost_is_estimated=True` / `cost_missing=True` flags so reports can show that the profit figure is not reliable.

### 5.6 `sales`
- **DocumentSeries**: `code` (CS, WS), `name`, `prefix`, `channel` (COUNTER / WHOLESALE), `is_active`.
- **InvoiceSequence**: `series`, `fy_start_year`, `last_number`. One row per series per financial year (`unique(series, fy_start_year)`).
- **Invoice**
  - `channel` (COUNTER / WHOLESALE), `series`, `status` (DRAFT / FINALIZED / CANCELLED)
  - `number` (for example `WS/25-26/00042`, null while DRAFT), `seq_no`, `fy_start_year`
  - `invoice_date`, `due_date` (date + customer terms)
  - `customer` (FK) plus **snap** fields: `bill_to_name`, `bill_to_address`, `bill_to_gstin`, `bill_to_phone`, `place_of_supply_state`
  - `is_interstate` (decides IGST vs CGST+SGST)
  - `prices_include_tax` (copied from the price list)
  - Totals (**snap**): `subtotal` (before discount), `discount_total`, `taxable_total`, `cgst_total`, `sgst_total`, `igst_total`, `tax_total`, `round_off`, `grand_total`
  - Payment: `amount_paid` (cached total of allocations), `balance_due`, `payment_status` (UNPAID / PARTIAL / PAID)
  - Wholesale **snap**: `previous_balance`, the customer's outstanding amount just before this invoice. The printed bill shows *Previous balance + This bill − Paid now = Total due*.
  - Cost **snap**: `cost_total`, `gross_profit`
  - `client_ref` (UUID, unique, nullable) so a retried request cannot create the same bill twice
  - `finalized_at`, `finalized_by`, `cancelled_at`, `cancelled_by`, `cancel_reason`
  - `notes`, `print_count`
- **InvoiceLine**
  - `invoice`, `product`, `line_no`
  - **snap**: `product_name`, `product_code`, `hsn_code`, `unit`, `tax_rate`
  - `qty`, `unit_price` (as entered, with or without tax depending on the invoice), `price_overridden` (bool)
  - `discount_pct` / `discount_amount`
  - Calculated: `taxable_value`, `cgst`, `sgst`, `igst`, `tax_amount`, `line_total`
  - Cost **snap**: `unit_cost`, `cost_total`, `cost_is_estimated`
- **Payment**
  - `customer` (nullable for walk-in), `date`, `amount`, `mode` (CASH / UPI / CARD / BANK / CHEQUE), `reference` (UPI txn id, cheque no)
  - `status` (ACTIVE / VOIDED), `void_reason`, `received_by`
  - `unallocated_amount` (any amount not applied to invoices becomes an advance)
- **PaymentAllocation**: `payment`, `invoice`, `amount`. Rules: the total of allocations cannot exceed the payment, and the total allocated to an invoice cannot exceed its `grand_total`.

**Opening balances from the notebook:** each wholesale customer's old balance becomes an **`OPENING_BALANCE` document**. It is a row in `Invoice` with `doc_type=OPENING_BALANCE`, no lines, no tax, no stock effect, not counted in sales reports, and numbered in its own `OB` series. Because it is stored like any invoice, payments, ageing and the customer ledger treat it the same way with no special cases. (`Invoice.doc_type`: TAX_INVOICE / OPENING_BALANCE.)

### 5.7 `expenses`
- **ExpenseCategory**: Rent, Salaries, Electricity, Gas, Repairs, Transport, Other.
- **Expense**: `date`, `category`, `amount`, `mode`, `paid_to`, `notes`, `attachment`.
- Used only for the net-profit line in P&L. Material purchases are **not** expenses here. Their cost reaches P&L through the cost of goods sold (COGS), so they aren't counted twice.

---

## 6. Core business flows (services)

All of these live in `services.py`, run inside `transaction.atomic()`, and lock the rows they change with `select_for_update()`. That is a no-op on SQLite but matters on Postgres later; SQLite safety comes from IMMEDIATE transactions, see §10.

### 6.1 Invoice life cycle
```
DRAFT ──finalize──► FINALIZED ──cancel (Manager/Owner, reason required)──► CANCELLED
  │
  └─ delete (allowed only while DRAFT)
```

**`create_invoice(data)`**: creates a DRAFT. The server finds prices, calculates every line and the totals, and returns the full calculation so the UI can show it live. A draft can be edited freely.

**`finalize_invoice(invoice, payments=[...])`**:
1. Lock the invoice and check that it is DRAFT, has at least 1 line, and the date is inside an open financial year.
2. Recalculate every line and total from scratch. Never trust numbers saved earlier.
3. **Credit check (wholesale):** if `outstanding + grand_total − paid_now > credit_limit`, reject with `CREDIT_LIMIT_EXCEEDED`. An Owner or Manager can override with `override_credit=true`, which is audited.
4. **Date check:** `invoice_date` cannot be earlier than the date of the last finalized invoice in this series and financial year, so numbers and dates both go in order. It cannot be in the future.
5. **Number:** get or create `InvoiceSequence(series, fy)`, increase `last_number` by 1, and set `number = f"{prefix}/{fy.label}/{seq:05d}"`. The number is given **only at finalize**, so deleted drafts never leave gaps. A unique constraint on `(series, fy_start_year, seq_no)` is the backstop.
6. Copy the customer details, product details and unit costs onto the invoice (snapshot). Set `previous_balance`.
7. Stock: write a negative `ProductMovement` for each line (when `track_stock`).
8. Payments: create `Payment` + `PaymentAllocation` for any amount paid now. A counter bill can be split, for example ₹200 cash + ₹150 UPI.
9. Update `amount_paid`, `balance_due`, `payment_status`, and the customer's `outstanding_balance`.
10. Audit log, then return the invoice with links to its PDFs.

**Counter shortcut:** `POST /api/v1/sales/counter-bills/` does create + finalize + full payment in **one** request with a `client_ref`. For counter sales, `balance_due` must be 0 unless the user is a Manager. The cashier enters the items and the payment mode, and the bill is ready to print.

**`cancel_invoice(invoice, reason)`**: allowed for FINALIZED invoices only. The number is kept and never reused. Stock is put back with SALE_CANCEL movements. Payment allocations to this invoice are released: the money becomes an unallocated advance on the customer's account, or a refund is recorded for walk-in cash. The PDF prints a **CANCELLED** watermark.

### 6.2 Finalized invoices cannot be changed (enforced at four levels)
1. **API:** `PUT/PATCH/DELETE` on a non-DRAFT invoice or its lines → `409 INVOICE_LOCKED`. Only the actions `cancel`, `pdf` and `receipt` are allowed.
2. **Model:** `Invoice.save()` compares with the stored row. If the status is not DRAFT, only a fixed list of fields may change: payment fields, cancel fields and `print_count`. `InvoiceLine.save()` and `delete()` raise an error if the parent invoice is not DRAFT.
3. **QuerySet:** a custom manager blocks `.update()` and `.delete()` calls that would touch locked invoices.
4. **Database (hardening):** SQLite triggers, added in a migration, abort any `UPDATE`/`DELETE` on `sales_invoiceline` whose invoice is not DRAFT. Django admin shows these records as read-only.

### 6.3 Tax calculation (per line)
```
gross        = qty × unit_price
discount     = gross × discount_pct/100   (or a fixed amount)
net          = gross − discount
if prices_include_tax:
    taxable  = q2(net / (1 + rate/100));  tax = q2(net) − taxable
else:
    taxable  = q2(net);                    tax = q2(taxable × rate/100)
intra-state  → cgst, sgst = split_gst(tax);   inter-state → igst = tax
line_total   = taxable + tax
Invoice: totals = Σ lines; round_off = round_to_rupee(Σ line_total) − Σ line_total
```
If the bakery is on the COMPOSITION scheme or unregistered, tax = 0 and the document title becomes "Bill of Supply".

### 6.4 Wholesale credit and payments
- **`record_payment(customer, amount, mode, allocations=None)`**: if no allocations are given, the payment is applied to the **oldest unpaid document first** (opening balance included). Anything left over becomes an advance, which is applied automatically to the next invoice when it is finalized.
- **`void_payment(payment, reason)`**: Manager or Owner only. Allocations are reversed and invoice balances recalculated. Payments are never deleted.
- **Customer ledger:** `GET /customers/{id}/ledger/?from=&to=` gives the opening balance, then date-ordered rows (invoice = debit, payment = credit, cancelled invoice = reversal) with a running balance and the closing balance. A printable **statement PDF** of this is handy for collecting dues.
- **Ageing buckets** (by `due_date`): Not due · 0–30 · 31–60 · 61–90 · 90+ days overdue.

### 6.5 Purchases
`post_purchase(purchase)`: DRAFT → POSTED. Converts quantities to base units, shares `other_charges` across lines by value, writes MaterialMovements, and updates `current_stock`, `avg_cost` and `last_purchase_cost`. After posting it is locked. `void_purchase` reverses it.

Bought-in products (not manufactured) can appear on purchase lines as products instead of materials. They add to product stock and update the product's `avg_unit_cost`.

### 6.6 Go-live (copying over from the notebook)
A management command and an admin-only endpoint for a **one-time import**:
- Products, categories, prices, and materials from CSV/Excel templates that we provide.
- **Opening stock** for materials and products: OPENING movements at a cost that you enter.
- **Customer opening balances** → OPENING_BALANCE documents.
- Invoice numbering starts from 1 for the current financial year. If paper bills have already used numbers this year, the series can start from a configured number, for example 1 + the last paper number.

---

## 7. Roles and permissions

| Action | Owner | Manager | Cashier | Employee |
|---|:-:|:-:|:-:|:-:|
| Counter bill create/finalize/print | ✅ | ✅ | ✅ | ❌ |
| Wholesale invoice create/finalize | ✅ | ✅ | ⚙️ (setting) | ❌ |
| Cancel invoice, void payment | ✅ | ✅ | ❌ | ❌ |
| Override price / discount above limit / credit limit | ✅ | ✅ | ❌ | ❌ |
| Record customer payment | ✅ | ✅ | ✅ | ❌ |
| Products, price lists, customers (edit) | ✅ | ✅ | view | view products |
| Purchases, stock adjustments | ✅ | ✅ | ❌ | purchases ⚙️ |
| Recipes (edit) | ✅ | ✅ | ❌ | view |
| Production batches | ✅ | ✅ | ❌ | ✅ |
| **See costs, margins, profit** | ✅ | ⚙️ | ❌ | ❌ |
| Reports: sales & dues | ✅ | ✅ | today only | ❌ |
| Reports: profit & P&L, expenses | ✅ | ⚙️ | ❌ | ❌ |
| Users, business settings, audit log | ✅ | ❌ | ❌ | ❌ |

⚙️ = can be turned on by the Owner. The exact permission codes and defaults are in **Feature1 → F1.3**. Cost fields are **removed from API responses** for roles without the `costs.view` permission, using serializer field filtering.

Cashier discount limit: up to `max_discount_pct`, a setting that defaults to 5%. Above that needs a Manager.

---

## 8. Authentication (simplejwt)

- `POST /api/v1/auth/login/` (username + password) → access + refresh tokens. The response also includes the user's role and permissions.
- `POST /api/v1/auth/token/refresh/`: rotates refresh tokens (`ROTATE_REFRESH_TOKENS=True`, `BLACKLIST_AFTER_ROTATION=True`).
- `POST /api/v1/auth/logout/` blacklists the refresh token.
- `GET/PATCH /api/v1/auth/profile/`, `POST /api/v1/auth/change-password/` (blacklists all the user's refresh tokens; older access tokens are refused).
- `POST /api/v1/auth/signup/` and `POST /api/v1/auth/forgot-password/`: **Owner only**. The Owner creates staff accounts and sets temporary passwords. There is no public sign-up and no email/SMS reset.
- Lifetimes: access **30 min**, refresh **12 h** (one shift). Changeable in settings.
- Rate limits: login 5/min per IP; change/forgot password 10/hour per user; everything else 60/min per IP when logged out and 600/min per user when logged in. Clients are identified by their real connection IP (`NUM_PROXIES=0`), so a faked `X-Forwarded-For` header can't get round the login limit. Deactivating a user blocks them straight away, because the refresh step checks `is_active`.

---

## 9. API design

**Conventions:** prefix `/api/v1/`; JSON; page-number pagination (`?page=&page_size=`, max 200); filters through `django-filter`; search with `?search=`; ordering with `?ordering=`. Dates are `YYYY-MM-DD` and money is a string `"1250.50"`.

**Error format** (one custom exception handler for every error):
```json
{ "error": { "code": "CREDIT_LIMIT_EXCEEDED", "message": "Customer outstanding would be ₹52,300 (limit ₹50,000).", "details": {...} } }
```
Domain codes: `INVOICE_LOCKED`, `CREDIT_LIMIT_EXCEEDED`, `INVALID_DATE_ORDER`, `FY_CLOSED`, `RECIPE_LOCKED`, `INSUFFICIENT_STOCK` (only if negative stock is turned off), `DUPLICATE_REQUEST`, `PERMISSION_DENIED`.

### Endpoints
```
auth/        token/  token/refresh/  logout/  me/  change-password/
users/       CRUD (Owner)
settings/business/            GET, PATCH (single record)

parties/customers/            CRUD, ?type=WHOLESALE&has_dues=true
parties/customers/{id}/ledger/          GET  (+ ?format=pdf statement)
parties/customers/{id}/open-invoices/   GET
parties/suppliers/            CRUD

catalog/categories/           CRUD
catalog/products/             CRUD, ?category=&is_active=&search=
catalog/products/{id}/cost-breakdown/   GET (standard cost + margins)
catalog/products/{id}/price-for/?customer=   GET (price lookup for POS)
catalog/price-lists/          CRUD
catalog/price-lists/{id}/items/         GET, bulk PUT

inventory/materials/          CRUD, ?low_stock=true
inventory/materials/{id}/movements/     GET (stock ledger)
inventory/purchases/          CRUD (draft)   + /{id}/post/  /{id}/void/
inventory/adjustments/        create, list   (posted immediately)

production/recipes/           CRUD (new version on edit if locked) + /{id}/activate/
production/batches/           CRUD (draft)   + /{id}/complete/  /{id}/void/
production/product-wastage/   create, list   (daily unsold/expired goods)

sales/series/                 list, (Owner: create/edit)
sales/invoices/               list, create (draft), retrieve, update/delete (draft only)
sales/invoices/{id}/finalize/  POST
sales/invoices/{id}/cancel/    POST {reason}
sales/invoices/{id}/pdf/       GET  → A4 PDF
sales/invoices/{id}/receipt/   GET  → 80mm PDF
sales/invoices/preview/        POST → calculate totals without saving (live POS totals)
sales/counter-bills/           POST → create+finalize+pay in one call
sales/payments/               list, create (with optional allocations), retrieve
sales/payments/{id}/void/      POST {reason}

expenses/categories/  expenses/   CRUD

reports/dashboard/
reports/sales/?from=&to=&group_by=day|week|month|year|fy&channel=
reports/products/?from=&to=&sort=qty|revenue|profit&limit=10   (top sellers & profitability)
reports/receivables/?as_of=             (who owes, ageing)
reports/low-stock/
reports/stock-valuation/
reports/daily-collection/?date=         (cash/UPI/card totals for till tally)
reports/pnl/?from=&to=
reports/gst-summary/?from=&to=          (HSN-wise and rate-wise totals for filing)
reports/wastage/?from=&to=
(all report endpoints: ?format=csv for export)

audit-log/                    list (Owner)
```

---

## 10. SQLite setup (safe for daily use)

```python
DATABASES = {
  "default": {
    "ENGINE": "django.db.backends.sqlite3",
    "NAME": BASE_DIR / "data" / "bakery.sqlite3",
    "OPTIONS": {
      "transaction_mode": "IMMEDIATE",   # Django ≥5.1: take the write lock at the start of a transaction → no "database is locked" mid-transaction, safe invoice numbering
      "timeout": 20,                      # wait up to 20s for the lock
      "init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA foreign_keys=ON;",
    },
  }
}
```
- Because only one write happens at a time, the number counter and stock totals cannot clash. The unique constraints are the second line of defence.
- Keep the code free of SQLite-only features (apart from the optional triggers, which are in their own migration). That way, moving to PostgreSQL later only means changing settings and running `dumpdata`/`loaddata` or a migration script.
- **When to move to Postgres:** more than one shop, access over the internet by many users, or if "database is locked" timeouts ever show up.

### Backups (critical, because this is the business's financial record)
- Management command `backup_db`: uses SQLite's online backup API, so it is safe while the app is running. Output is `backups/bakery-YYYYMMDD-HHMM.sqlite3.gz`. Keeps the last 30 daily and 12 monthly copies.
- Runs automatically each night (cron or Windows Task Scheduler). Also copies to a second place: USB drive, Google Drive folder, or similar.
- `restore_db` command plus a written **restore test** to do once a month.

---

## 11. PDFs (`documents` app, ReportLab)

**Font:** embed **Noto Sans / DejaVu Sans** (TTF in the repository). The built-in Helvetica has no **₹** symbol.

### A4 tax invoice
- Header: logo, trade and legal name, address, GSTIN, FSSAI number, phone. Title: "TAX INVOICE" (or "BILL OF SUPPLY").
- Invoice number, date, due date, place of supply. Bill-to block with GSTIN.
- Line table: #, item, HSN, qty, unit, rate, discount, taxable value, GST %, tax, amount. Splits across pages, with the header row repeated.
- Tax summary by HSN and rate (CGST/SGST or IGST).
- Totals: subtotal, discount, taxable, CGST, SGST, round off, **Grand Total**, amount in words.
- **Wholesale box:** Previous balance · This invoice · Paid now · **Total outstanding**.
- Payment details (bank / UPI; a UPI QR code is optional), terms, "Authorised signatory", and "Computer generated invoice".
- Watermarks: **DRAFT** (preview) and **CANCELLED**.

### 80 mm thermal receipt
- Page width 80 mm with about 72 mm printable and 3 mm side margins. **The page height is worked out from the content**, because ReportLab measures text blocks before drawing, so no paper is wasted.
- Short shop header, GSTIN/FSSAI, bill number, date and time, cashier.
- Items: name (wrapped), then `qty x rate = amount`. Totals, a short tax line, round off, **TOTAL**, payment modes, change returned, "Thank you".
- The frontend opens the PDF and uses the browser's print dialog to print to the thermal printer. Direct ESC/POS printing can come later.

Finished invoices are created **fresh from their snapshot on every request**. They never change, so this is reliable, and caching can be added later if needed. `print_count` goes up each time and the audit log records it.

---

## 12. Reports: how the numbers are worked out

All reports count only **FINALIZED, doc_type=TAX_INVOICE** invoices, based on `invoice_date`. CANCELLED invoices are left out.

| Metric | Definition |
|---|---|
| Revenue (net sales) | Σ `taxable_value` (after discounts, **before GST**). GST is not income. |
| Gross sales | Σ `line_total` (incl. GST), shown for reference |
| COGS | Σ `InvoiceLine.cost_total` (the cost saved at the time of sale) |
| Gross profit / margin % | Revenue − COGS ; GP / Revenue |
| Wastage cost | Σ value of WASTAGE movements (products + materials) |
| Net profit (P&L) | Gross profit − wastage − expenses |
| Qty sold | Σ `qty` per product (shown in its own unit) |

- **Grouping:** `TruncDate` / `TruncWeek` (ISO, Monday start) / `TruncMonth` / `TruncYear`, plus financial-year grouping done in Python. Periods with no sales are filled in with 0 so charts have no gaps.
- **Dashboard:** sales today and yesterday, week-to-date, month-to-date, financial-year-to-date; gross profit month-to-date; top 5 products this week; total owed by customers + the 5 biggest debtors; count of low-stock items; count of unpaid overdue invoices.
- **Top sellers:** by quantity, revenue or gross profit, with a `?category=` filter.
- **Product profitability:** for each product, qty, revenue, COGS, GP, margin %, and whether the cost was estimated.
- **Receivables:** each wholesale customer's outstanding amount, ageing buckets, last payment date, and credit limit used %.
- **Low stock:** materials where `current_stock ≤ reorder_level`, plus **estimated days left** = stock ÷ average daily use over the last 30 days. The second figure catches materials that will soon run out even though they are above the reorder level.
- **Daily collection:** money received by payment mode for a date (counter + wholesale), for counting the cash drawer at closing.
- **Performance:** indexes on `Invoice(status, invoice_date)`, `InvoiceLine(product)`, `Invoice(customer, status)`, and `MaterialMovement(material, date)`. SQLite handles several years of bakery data easily.

---

## 13. Testing plan (must-have tests before go-live)

1. **Numbering:** numbers run 1, 2, 3 with no gaps; a deleted draft uses no number; a new financial year restarts at 1 (tested with `freezegun` across 31 Mar → 1 Apr); 20 invoices finalized at the same time in threads get unique numbers with no gaps.
2. **Locked invoices:** every route that could change a finalized invoice fails: API PUT/PATCH/DELETE, `model.save()`, `line.delete()`, `QuerySet.update()`, and a direct SQL update on lines (trigger).
3. **Tax and rounding:** with and without tax included, 0/5/12/18%, CGST+SGST always adds up to the tax, the round-off rule, a line-level discount, and comparison with hand-calculated sample bills from the shop.
4. **Credit:** opening balance → invoice → part payment → FIFO allocation → advance carried to the next invoice → cancel → ledger balances match `outstanding_balance` every time.
5. **Stock and costing:** purchase → weighted average; batch → consumption, unit cost; sale → stock goes down and the cost is saved on the line; void and cancel reverse everything exactly; stock ledger total = `current_stock`.
6. **Permissions:** each role against each endpoint (a table-driven test); cost fields are hidden from the Cashier.
7. **Reports:** a fixed set of seed data → known totals for day/week/month/FY, top sellers, ageing.
8. **PDFs:** they build without errors for 1 line, 60 lines (multi-page) and long names; the ₹ symbol is present; the receipt height grows with the number of lines.
9. **Idempotency:** the same `client_ref` sent twice → one invoice.

Target: at least 90% test coverage on `services.py` files, plus a `check_integrity` management command that compares cached totals with the ledgers and can run every night.

---

## 14. Deployment (shop PC)

- A `prod.py` settings file: `DEBUG=False`, `SECRET_KEY` and `ALLOWED_HOSTS` from `.env`, secure cookies, `SECURE_*` headers when served over HTTPS.
- **Windows:** `waitress-serve config.wsgi:application` run as a Windows service (NSSM). **Linux:** gunicorn + systemd, and optionally Caddy for local HTTPS.
- Static files through WhiteNoise. The frontend build can be served by Django too, giving one app on one port.
- Logging goes to rotating files (`logs/app.log`), and errors are also sent by email to the owner (optional).
- A UPS for the shop PC is recommended, because an SQLite file can be damaged by a sudden power cut (WAL + `synchronous=NORMAL` lowers this risk).
- Day-one checklist: business profile filled in · users created · products, prices and recipes imported · opening stock entered · customer opening balances entered · test bill printed on both printers · backup task checked · first real bill.

---

## 15. Build phases (each one ends with something usable)

| Phase | Deliverable | Done when |
|---|---|---|
| **0. Foundation** | Project skeleton, settings split, custom User + roles, JWT auth, BusinessProfile, FY helpers, money helpers, error handler, AuditLog, OpenAPI docs, test setup | Login works; `/api/docs/` lists the endpoints; CI runs tests + ruff |
| **1. Masters** | Categories, products, price lists, customers, suppliers, CSV import | The shop's real product list and customers are loaded |
| **2. Billing** ⭐ | Invoices, series and numbering, finalize/cancel, locking, tax calculation, counter-bill endpoint, payments and allocation, opening balances, customer ledger, A4 + 80mm PDFs | **Can go live for billing here.** Handwritten bills stop. |
| **3. Inventory** | Materials, purchases, stock ledger, weighted average cost, adjustments, low-stock | Purchases entered daily; stock matches a physical count |
| **4. Production & costing** | Recipes (versioned), standard cost breakdown, production batches, product stock, saving the cost on invoice lines, product wastage | The real cost per unit of each product is known |
| **5. Reports** | Dashboard, sales by period, top sellers, profitability, receivables/ageing, daily collection, stock valuation, expenses + P&L, GST summary, CSV export | The owner can answer "what made money this month?" |
| **6. Hardening** | DB triggers, integrity check command, backups + restore test, production deployment, load test on the shop PC | A week of real use with no data problems |

**Why billing comes before inventory:** handwritten bills and the credit notebook are the biggest daily burden, so those are removed first. Sales made before Phase 4 are marked `cost_is_estimated`/`cost_missing`, so profit reports stay honest about that period.

---

## 16. Questions for you (please answer before Phase 0)

1. Country and tax setup: India GST, regular or composition scheme? GSTIN and FSSAI numbers to print?
2. Should counter and wholesale invoices use **separate** numbering series, or one shared series? Have any bill numbers already been used this financial year?
3. Do counter prices include GST? Do wholesale prices include or exclude GST?
4. Do any wholesale customers come from **another state** (IGST)?
5. Which products are sold by weight, and which are bought in and resold?
6. How do you want to handle day-end unsold items: throw away (wastage), sell at a discount next day, or sell to staff?
7. Should we include labour, gas and electricity in product cost (a per-batch overhead), or only ingredients and packaging?
8. How many people will use it at once, and on which device: shop PC, tablet, or phone? Windows or Linux on the shop PC?
9. Thermal printer model, so we can confirm the 72 mm printable width.
10. Do you buy raw materials on credit from suppliers, and do you want to track what you owe them? (Not in v1 yet; easy to add next.)

---

## Feature1: Authentication and Authorization

**Goal:** every person in the shop logs in with their own account. Each account has a role (**Owner, Manager, Cashier, Employee**), and the role decides what that person can see and do. Every important action is written to an **audit log** that cannot be changed, so we always know who did what, and when.

**Status:** plan only. It builds on the boilerplate already in `backend/`, which has the custom `User` with a `role` field, JWT login/refresh/logout, `me`, `change-password`, login throttling, and one error format. The table below shows what changes.

| Already in the boilerplate | What Feature1 adds or changes |
|---|---|
| Roles OWNER / MANAGER / CASHIER / PRODUCTION, default CASHIER | **PRODUCTION is renamed to EMPLOYEE** (migration); **new users default to EMPLOYEE** |
| Permission checks by role name only (`HasRole`) | A **permission catalogue** (action codes such as `sales.cancel_invoice`), default permissions for each role, and Owner-controlled switches |
| Login throttled per IP | + Lock the account after repeated failures, + "must change password" on first login |
| `me`, `change-password`, `logout` | + Return the list of *effective permissions*; + audit entries |
| n/a | **User management API** for the Owner: create, edit, change role, deactivate, reset password, unlock |
| n/a | **Role & permission API** for the Owner: view and adjust switches |
| n/a | **`audit` app**: a log that can only be added to, request context, and a read API for the Owner |

### F1.1 Scope

**Included**
1. JWT login, refresh, logout, my profile, change password (improving the existing endpoints).
2. Four roles with clear defaults. The Owner can switch the optional permissions (⚙️ in §7) on or off for each role.
3. The Owner manages staff accounts through the API. Accounts are **never deleted**, only deactivated.
4. Account safety: lock after failed logins, forced password change after a reset, all sessions ended on deactivate or reset, and the last Owner can never be removed.
5. An audit log for every auth and user-management event, plus a simple `audit.log_event()` function that later features will use (invoices, payments, stock...).

**Not included (later, if needed)**
- Permissions for a single user. Permissions are set per role; to give someone more rights, change their role.
- PIN or quick-switch login at the counter, 2FA, password reset by email or SMS (the Owner resets passwords).
- Limits that depend on the role, such as the cashier's maximum discount %. These come with the Billing feature and reuse the same role-settings approach.

### F1.2 Roles

| Role (DB value) | Who | In short |
|---|---|---|
| `OWNER` | Bakery owner(s). There can be more than one. | Everything. The only role that manages users, roles, business settings and the audit log. Its permissions can't be reduced. |
| `MANAGER` | Trusted senior staff / family member | Runs the shop day to day: billing, cancelling, overrides, masters, purchases, recipes, production, sales reports. Cost and profit access is a ⚙️ switch. |
| `CASHIER` | Counter staff | Counter billing, recording customer payments, viewing products and customers, today's sales summary. |
| `EMPLOYEE` | Kitchen / production / store staff | Records production batches and wastage, and views recipes, products and stock. No access to sales or money. |

**Rules**
- New users default to `EMPLOYEE`, the role with the least access to money and sales. The Owner gives a higher role on purpose. `createsuperuser` makes an `OWNER`.
- A user **cannot change their own role** and **cannot deactivate themselves**.
- There must **always be at least one active Owner**. Demoting or deactivating the last one is rejected with `LAST_OWNER`.
- Only Owners can create or edit other Owners. Managers do not manage users.
- `is_staff` (access to the Django admin) is kept in step with the role automatically: **only Owners** can open `/admin/`, which is kept as an emergency tool. `is_superuser` is only for the account made by `createsuperuser`. The admin is **read-only**, and what it shows is decided by our permission codes (`users.manage`, `roles.manage`, `audit.view`), so Owners created through `auth/signup/` see the same as the superuser. Its only actions are unlock, deactivate and activate, and they go through the services, so the rules and audit log still apply.

### F1.3 Permission catalogue

**Why not Django's built-in Groups/Permissions?** Those are about database tables (add/change/delete/view a model). Our rules are **business actions**: "cancel an invoice", "see cost prices", "give more than the allowed discount". So permissions are listed **in code** as a fixed catalogue. Each role gets its defaults in code, and the Owner can switch the optional ones in the database.

**`apps/accounts/permissions_catalog.py`** (no database table, just code):
```python
PERMISSIONS = {
    # code: (label, group, locked_to_owner)
    "users.manage":  ("Manage staff accounts", "Administration", True),
    ...
}
DEFAULT_ROLE_PERMISSIONS = {"MANAGER": {...}, "CASHIER": {...}, "EMPLOYEE": {...}}   # OWNER = all
```

**Effective permissions of a user** = `DEFAULT_ROLE_PERMISSIONS[role]`, with any `RolePermission` rows for that role (added or removed by the Owner) applied on top. Owner = every permission, always. Permissions marked locked can never be given to other roles.

The catalogue is defined **once, now**, for the whole system. Feature1 only *enforces* the Administration codes. The other codes are enforced as each feature is built, and the frontend can already use the list to show or hide menus.

Legend: ✅ on by default · ❌ off by default · ⚙️ off by default, and one of the switches the Owner will most likely want to decide on (the ⚙️ items from §7) · 🔒 Owner only, can never be given to other roles. The Owner can switch **any** permission that isn't 🔒 on or off for Manager, Cashier and Employee.

| Code | Meaning | Owner | Manager | Cashier | Employee |
|---|---|:-:|:-:|:-:|:-:|
| **Administration** ||||||
| `users.manage` | Create/edit/deactivate users, reset passwords | ✅ | 🔒 | 🔒 | 🔒 |
| `roles.manage` | Change role permission switches | ✅ | 🔒 | 🔒 | 🔒 |
| `audit.view` | Read the audit log | ✅ | 🔒 | 🔒 | 🔒 |
| `settings.manage` | Business profile, invoice series, tax settings | ✅ | 🔒 | 🔒 | 🔒 |
| **Sales** ||||||
| `sales.counter_bill` | Create/finalize/print counter bills | ✅ | ✅ | ✅ | ❌ |
| `sales.wholesale_invoice` | Create/finalize wholesale invoices | ✅ | ✅ | ⚙️ | ❌ |
| `sales.view_history` | See invoices from before today (all users can see today's) | ✅ | ✅ | ❌ | ❌ |
| `sales.cancel_invoice` | Cancel a finalized invoice | ✅ | ✅ | ❌ | ❌ |
| `sales.override_price` | Change the price on a line | ✅ | ✅ | ❌ | ❌ |
| `sales.discount_above_limit` | Give more than the role's discount limit | ✅ | ✅ | ❌ | ❌ |
| `sales.override_credit_limit` | Finalize even if the customer is over their credit limit | ✅ | ✅ | ❌ | ❌ |
| `payments.record` | Record customer payments | ✅ | ✅ | ✅ | ❌ |
| `payments.void` | Void a payment | ✅ | ✅ | ❌ | ❌ |
| **Master data** ||||||
| `catalog.view` | View products, categories, prices | ✅ | ✅ | ✅ | ✅ |
| `catalog.manage` | Edit products, categories, price lists | ✅ | ✅ | ❌ | ❌ |
| `customers.view` | View customers and their dues | ✅ | ✅ | ✅ | ❌ |
| `customers.manage` | Create/edit customers, credit limits, opening balances | ✅ | ✅ | ❌ | ❌ |
| `suppliers.manage` | Create/edit suppliers | ✅ | ✅ | ❌ | ❌ |
| **Inventory & production** ||||||
| `inventory.view` | View materials, stock, movements | ✅ | ✅ | ❌ | ✅ |
| `inventory.purchase` | Enter and post purchases | ✅ | ✅ | ❌ | ⚙️ |
| `inventory.adjust` | Stock count corrections and material wastage | ✅ | ✅ | ❌ | ❌ |
| `recipes.view` | View recipes (quantities only, no costs) | ✅ | ✅ | ❌ | ✅ |
| `recipes.manage` | Create/edit recipes | ✅ | ✅ | ❌ | ❌ |
| `production.record` | Record production batches and product wastage | ✅ | ✅ | ❌ | ✅ |
| **Money insight** ||||||
| `costs.view` | See cost prices, margins, batch costs (fields are hidden otherwise) | ✅ | ⚙️ | ❌ | ❌ |
| `reports.today` | Today's sales summary and daily cash collection | ✅ | ✅ | ✅ | ❌ |
| `reports.sales` | Sales, top sellers, receivables and stock reports for any period | ✅ | ✅ | ❌ | ❌ |
| `reports.profit` | Profit, P&L, product profitability | ✅ | ⚙️ | ❌ | ❌ |
| `expenses.manage` | Record and view shop expenses | ✅ | ⚙️ | ❌ | ❌ |

### F1.4 Data models

#### `accounts.User` (already exists; fields are added)
| Field | Type | Notes |
|---|---|---|
| *(from `AbstractUser`)* | | `username` (unique, used to log in), `first_name`, `last_name`, `email` (optional), `password`, `is_active`, `is_staff`, `is_superuser`, `last_login`, `date_joined` |
| `role` | Char(20), choices `OWNER/MANAGER/CASHIER/EMPLOYEE`, default `EMPLOYEE`, indexed | **Changed:** `PRODUCTION` → `EMPLOYEE`; default `CASHIER` → `EMPLOYEE` (existing users keep their role) |
| `phone` | Char(20), blank | exists |
| `must_change_password` | Bool, default `False` | **New.** Set when the Owner creates the user or resets their password. While it is True, only `profile`, `change-password` and `logout` work. |
| `failed_login_attempts` | PositiveSmallInt, default 0 | **New.** Reset to 0 after a successful login |
| `locked_until` | DateTime, null | **New.** Set after `LOGIN_MAX_FAILED_ATTEMPTS` (10) failures in a row, for `LOGIN_LOCKOUT_MINUTES` (15) |
| `password_changed_at` | DateTime, null | **New.** Shown to the Owner, for information |

Methods: `has_role(*roles)` (exists), `get_permissions() -> frozenset[str]` (remembered for the length of the request), `has_permission_code(code) -> bool`, `is_locked` (property). `save()` keeps `is_staff = (role == OWNER)` in step. Users are never deleted: `delete()` raises an error, and the API has no DELETE.

#### `accounts.RolePermission` (new): the Owner's switches
| Field | Type | Notes |
|---|---|---|
| `role` | Char(20), choices MANAGER/CASHIER/EMPLOYEE | Owner can't be chosen |
| `permission` | Char(64) | must be a code in `PERMISSIONS` that is not locked (checked in `clean()` and the serializer) |
| `allowed` | Bool | True = give it even if the default is off; False = take it away even if the default is on |
| `updated_by` | FK User, PROTECT | |
| `updated_at` | DateTime auto | |

Constraint: `unique(role, permission)`. A row exists only where the Owner has changed something from the default. "Reset to defaults" deletes the rows for that role.

#### `audit.AuditLog` (new app `apps/audit`)
| Field | Type | Notes |
|---|---|---|
| `id` | BigAuto | |
| `timestamp` | DateTime, default now, indexed | |
| `actor` | FK User, null, PROTECT | null for failed logins with an unknown username, and for system jobs |
| `actor_username`, `actor_role` | Char | **copied at the time**, so the entry still reads correctly after a rename or role change |
| `action` | Char(64), indexed | dotted code, e.g. `auth.login`, `user.role_changed`, later `invoice.finalized` (constants in `apps/audit/actions.py`; no DB choices, so new actions need no migration) |
| `status` | Char(10): `SUCCESS` / `FAILURE` | e.g. failed login, rejected last-Owner demotion |
| `target_type` | FK ContentType, null | what the action was on (a user, later an invoice, ...) |
| `target_id` | Char(64), blank | |
| `target_repr` | Char(200) | e.g. `"ravi (Cashier)"`, later `"WS/25-26/00042"` |
| `changes` | JSON, default `{}` | `{"role": ["CASHIER", "MANAGER"], "phone": ["", "98..."]}` (old, new) |
| `metadata` | JSON, default `{}` | extra context: `reason`, `attempted_username`, `locked_until`... |
| `ip_address` | GenericIPAddress, null | |
| `user_agent` | Char(255), blank | cut to 255 characters |
| `request_id` | UUID, null, indexed | links all entries from one API call; also sent back as the `X-Request-ID` header |

Indexes: `(action, timestamp)`, `(target_type, target_id)`, `(actor, timestamp)`.

**The log can only be added to (4 safeguards):**
1. `save()` raises an error if the row already exists; `delete()` raises an error.
2. A custom QuerySet blocks `.update()` and `.delete()`.
3. The admin is read-only (no add/change/delete) and is for Owners only.
4. SQLite triggers (`BEFORE UPDATE` / `BEFORE DELETE` → `RAISE(ABORT, 'audit log is append-only')`), added in their own migration that only runs when `connection.vendor == "sqlite"`.

**Never logged:** passwords, password hashes, JWTs. The `diff()` helper always drops `password`, and any field whose name contains `token` or `secret`.

### F1.5 Services (business rules live here, not in views)

**`apps/accounts/services.py`** (each one `transaction.atomic`; each writes its audit entry **in the same transaction**, so if the action fails, no entry is left behind):

| Function | Does | Audit action |
|---|---|---|
| `authenticate_user(username, password, request)` | Checks the lock, then runs Django `authenticate`. On failure it increases `failed_login_attempts` and may set `locked_until`. On success it resets the counters and sets `last_login`. | `auth.login` (SUCCESS/FAILURE), `auth.account_locked` |
| `create_user(actor, data)` | Only Owners can create Owners. Sets a temporary password and `must_change_password=True`. | `user.created` |
| `update_user(actor, user, data)` | Profile fields + role. Applies the rules: no changing your own role, last Owner protection, only an Owner can touch Owners. | `user.updated`, `user.role_changed` (separate entry with old/new role) |
| `deactivate_user(actor, user, reason)` | `is_active=False`, **blacklists all the user's refresh tokens**, last Owner protection, no deactivating yourself | `user.deactivated` |
| `activate_user(actor, user)` | `is_active=True` | `user.activated` |
| `reset_password(actor, user, new_password)` | Sets a temporary password, `must_change_password=True`, ends all sessions | `user.password_reset` |
| `change_own_password(user, old, new)` | Checks the old password and validates the new one; clears `must_change_password`; sets `password_changed_at`; old tokens stop working (`CHECK_REVOKE_TOKEN`, already on); returns a new token pair | `auth.password_changed` |
| `unlock_user(actor, user)` | Clears `locked_until` and the failure count | `user.unlocked` |
| `set_role_permissions(actor, role, {code: bool or None})` | Adds, updates or deletes `RolePermission` rows (`None` = back to default); rejects locked codes and the Owner role | `role.permissions_changed` (changes = old/new effective set) |
| `revoke_all_sessions(user)` | Blacklists every `OutstandingToken` of the user | (part of the calling action) |
| `get_effective_permissions(user)` | defaults ± switches, Owner = all | n/a |

**`apps/audit/services.py`**
- `log_event(action, *, actor=None, target=None, changes=None, metadata=None, status="SUCCESS")`: the **single entry point** for all features. It reads the IP, user agent and request id from the request context, so services don't need the `request` object.
- `diff(before: dict, after: dict, fields) -> dict`: builds `changes`, with sensitive fields removed.

**`apps/audit/middleware.py` → `AuditContextMiddleware`**: for each request it stores `ip_address` (`REMOTE_ADDR`; `X-Forwarded-For` only if `AUDIT_TRUST_X_FORWARDED_FOR=True`, i.e. behind our own proxy), `user_agent` and a new `request_id` in a `contextvars.ContextVar`, and adds the `X-Request-ID` response header. JWT authentication happens later, inside DRF, so the actor is passed to `log_event` directly.

### F1.6 Permission classes (DRF): `apps/accounts/permissions.py`

| Class | Use |
|---|---|
| `IsActiveUser` | **Becomes the project default** (`DEFAULT_PERMISSION_CLASSES`). Authenticated + active + `must_change_password` is False. Otherwise it returns 403 `PASSWORD_CHANGE_REQUIRED`. |
| `IsAuthenticatedAllowPasswordChange` | Only for `profile`, `change-password` and `logout`, so a user who must change their password can still do that. |
| `HasPermission.for_codes("users.manage", ...)` | Builds a class that requires **all** the listed codes; a denial returns 403 `PERMISSION_DENIED` with `details.required`. |
| `ActionPermissionMixin` | For ViewSets: `required_permissions = {"list": "users.manage", "create": "users.manage", ...}`, so each action is mapped to a code in one place. |
| `HasRole` / `IsOwner` / `IsOwnerOrManager` | Already exist. Kept for rare cases where the role itself matters; **permission codes are preferred**. |

For fields: `PermissionFieldsMixin` (a serializer mixin), e.g. `permission_fields = {"costs.view": ["unit_cost", "margin"]}`. It removes those fields from the output for users without the permission. Feature1 builds and tests it; sales, catalog and reports use it later.

### F1.7 Serializers

**`apps/accounts/serializers.py`**
| Serializer | Fields / behaviour |
|---|---|
| `LoginSerializer` (extends simplejwt `TokenObtainPairSerializer`) | in: `username`, `password`. Calls `authenticate_user` (lock + audit). out: `access`, `refresh`, `user` (= `MeSerializer`). Extra token claims: `role`, `must_change_password` (for display only; the server always checks the database). One error for a wrong user, wrong password or inactive account: `INVALID_CREDENTIALS`, so it doesn't reveal which usernames exist. Locked: `ACCOUNT_LOCKED` with `details.locked_until`. |
| `LogoutSerializer` | in: `refresh` (exists) |
| `MeSerializer` | `id`, `username`, `first_name`, `last_name`, `full_name`, `email`, `phone`, `role`, `role_label`, `must_change_password`, `permissions` (sorted list of effective codes), `last_login`. Editable by the user: `first_name`, `last_name`, `email`, `phone` only. |
| `ChangePasswordSerializer` | in: `old_password`, `new_password` (Django password validators; must differ from the old one). out: `access`, `refresh` |
| `UserListSerializer` | `id`, `username`, `full_name`, `role`, `role_label`, `phone`, `is_active`, `is_locked`, `must_change_password`, `last_login`, `date_joined` |
| `UserDetailSerializer` | list fields + `first_name`, `last_name`, `email`, `locked_until`, `failed_login_attempts`, `password_changed_at`, `permissions` |
| `UserCreateSerializer` | in: `username` (unique, case-insensitive check, letters/digits/`._-`), `first_name`, `last_name`, `phone`, `email`, `role` (optional, defaults to `EMPLOYEE`), `password` (temporary; validated). Calls `create_user`. |
| `UserUpdateSerializer` | in (partial): `first_name`, `last_name`, `phone`, `email`, `role`. `username` and `password` cannot be changed here. Calls `update_user`. |
| `ResetPasswordSerializer` | in: `new_password`. Calls `reset_password` (for a known account). |
| `ForgotPasswordSerializer` | in: `username` (ignoring case), `new_password`. Calls `reset_password`. Used by `auth/forgot-password/`. |
| `RefreshSerializer` | simplejwt refresh + refuses locked users and tokens issued before the last password change |
| `DeactivateSerializer` | in: `reason` (required, 3–200 chars) |
| `PermissionSerializer` | `code`, `label`, `group`, `locked` (from the catalogue) |
| `RoleSerializer` | `role`, `label`, `editable` (False for Owner), `permissions` (effective codes), `defaults` (codes), `overrides` (`{code: bool}`), `user_count` |
| `RolePermissionsUpdateSerializer` | in: `{"permissions": {"costs.view": true, "reports.profit": null}}`. Checks that codes exist and are not locked. Calls `set_role_permissions`. |

**`apps/audit/serializers.py`**
| Serializer | Fields |
|---|---|
| `AuditLogSerializer` (read-only) | `id`, `timestamp`, `actor` (id), `actor_username`, `actor_role`, `action`, `status`, `target_type` (`"accounts.user"`), `target_id`, `target_repr`, `changes`, `metadata`, `ip_address`, `user_agent`, `request_id` |

### F1.8 Views

| View | Base | Permission |
|---|---|---|
| `LoginView` (`auth/login/`) | simplejwt `TokenObtainPairView` | public, throttle scope `login` (5/min per IP) |
| `RefreshView` (`auth/token/refresh/`) | simplejwt `TokenRefreshView`; also rejects locked users and tokens from before a password change | public (needs a valid refresh token), anonymous limit |
| `LogoutView` | `GenericAPIView` (exists) + audit | `IsAuthenticatedAllowPasswordChange` |
| `ProfileView` (`auth/profile/`) | `RetrieveUpdateAPIView`, uses `MeSerializer` | `IsAuthenticatedAllowPasswordChange` |
| `ChangePasswordView` | `GenericAPIView`, uses the service; blacklists all refresh tokens | `IsAuthenticatedAllowPasswordChange`, throttle scope `password` (10/hour per user) |
| `SignupView` (`auth/signup/`) | `CreateAPIView`, `UserCreateSerializer` | `users.manage` (Owner only) |
| `ForgotPasswordView` (`auth/forgot-password/`) | `GenericAPIView`, `ForgotPasswordSerializer` (by username) | `users.manage` (Owner only), throttle scope `password` |
| `UserViewSet` | list/retrieve/partial_update (**no create, no destroy**: accounts are created with `auth/signup/`; DELETE → 405) + actions `deactivate`, `activate`, `unlock` (passwords are reset with `auth/forgot-password/`). Filters (`accounts/filters.py`): `role`, `role__in`, `is_active`, `is_locked`, `must_change_password`, `joined_from`/`joined_to`; search: username/name/phone/email; ordering: username, first_name, role, last_login, date_joined | `users.manage` |
| `PermissionCatalogView` | `APIView` (GET), groups the catalogue | any logged-in user (it's just the list of codes) |
| `RoleViewSet` | `ViewSet`: `list`, `retrieve`, `partial_update` (switches), action `reset` | `roles.manage` |
| `AuditLogViewSet` | `ReadOnlyModelViewSet`. Filters (`audit/filters.py`): `action`, `action_prefix` (e.g. `user.`), `status`, `actor`, `actor_username`, `target_type` (`accounts.user`), `target_id`, `request_id`, `date_from`/`date_to` (shop-local dates); search on `actor_username`/`action`/`target_repr`; newest first; `?format=csv` export (later) | `audit.view` |

### F1.9 Endpoints

All under `/api/v1/`.

| Method | Path | Who | Request → Response |
|---|---|---|---|
| POST | `auth/login/` | public | `{username, password}` → `200 {access, refresh, user: Me}` · `401 INVALID_CREDENTIALS` · `403 ACCOUNT_LOCKED` · `429 THROTTLED` |
| POST | `auth/token/refresh/` | public | `{refresh}` → `200 {access, refresh}` · `401 TOKEN_NOT_VALID` |
| POST | `auth/logout/` | logged in | `{refresh}` → `205` |
| GET | `auth/profile/` | logged in | → `Me` (includes `permissions`) |
| PATCH | `auth/profile/` | logged in | `{first_name?, last_name?, email?, phone?}` → `Me` |
| POST | `auth/change-password/` | logged in | `{old_password, new_password}` → `{access, refresh}` (all older sessions ended) · `429 THROTTLED` |
| POST | `auth/signup/` | `users.manage` | `UserCreate` → `201 UserDetail` (temporary password; role defaults to EMPLOYEE) |
| POST | `auth/forgot-password/` | `users.manage` | `{username, new_password}` → `204` (user must change it at next login; all their sessions ended) · `429 THROTTLED` |
| GET | `auth/permissions/` | logged in | → catalogue grouped: `[{group, permissions: [{code, label, locked}]}]` |
| GET | `users/` | `users.manage` | `?role=&role__in=&is_active=&is_locked=&must_change_password=&joined_from=&joined_to=&search=&ordering=` → paginated `UserList` |
| GET | `users/{id}/` | `users.manage` | → `UserDetail` |
| PATCH | `users/{id}/` | `users.manage` | `UserUpdate` → `UserDetail` · `409 LAST_OWNER` / `CANNOT_MODIFY_SELF` / `OWNER_ONLY` |
| PUT, DELETE | `users/{id}/` | n/a | `405`: use PATCH; deactivate instead of deleting |
| POST | `users/{id}/deactivate/` | `users.manage` | `{reason}` → `UserDetail` (sessions ended) |
| POST | `users/{id}/activate/` | `users.manage` | → `UserDetail` |
| POST | `users/{id}/unlock/` | `users.manage` | → `UserDetail` |
| GET | `roles/` | `roles.manage` | → `[Role]` |
| GET | `roles/{role}/` | `roles.manage` | → `Role` |
| PATCH | `roles/{role}/` | `roles.manage` | `{permissions: {code: true/false/null}}` → `Role` · `400` locked/unknown code · `409 OWNER_ROLE_LOCKED` |
| POST | `roles/{role}/reset/` | `roles.manage` | → `Role` (back to defaults) |
| GET | `audit-logs/` | `audit.view` | `?action=&action_prefix=&status=&actor=&actor_username=&target_type=&target_id=&request_id=&date_from=&date_to=&search=&ordering=` → paginated (`format=csv` later) |
| GET | `audit-logs/{id}/` | `audit.view` | → `AuditLog` |

**Example: login response**
```json
{
  "access": "eyJ...", "refresh": "eyJ...",
  "user": {
    "id": 4, "username": "ravi", "full_name": "Ravi Kumar", "email": "", "phone": "98xxxxxx10",
    "role": "CASHIER", "role_label": "Cashier", "must_change_password": true,
    "permissions": ["catalog.view", "customers.view", "payments.record", "reports.today", "sales.counter_bill"],
    "last_login": "2025-06-01T09:02:11+05:30"
  }
}
```

**New error codes:** `INVALID_CREDENTIALS` (401), `ACCOUNT_LOCKED` (403), `PASSWORD_CHANGE_REQUIRED` (403), `PERMISSION_DENIED` (403, `details.required`), `LAST_OWNER` (409), `CANNOT_MODIFY_SELF` (409), `OWNER_ONLY` (403: a non-Owner trying to create or edit an Owner account), `OWNER_ROLE_LOCKED` (409), `UNKNOWN_PERMISSION` / `PERMISSION_LOCKED` (400).

### F1.10 What gets audited in Feature1

| Action code | When | Notes |
|---|---|---|
| `auth.login` | every login attempt | FAILURE entries store `attempted_username` (up to 150 chars) |
| `auth.account_locked` | limit of failures reached | `metadata.locked_until` |
| `auth.logout` | logout | |
| `auth.password_changed` | user changes their own password | |
| `user.created` / `user.updated` / `user.role_changed` | Owner edits | `changes` = old/new values |
| `user.deactivated` / `user.activated` | | `metadata.reason` |
| `user.password_reset` / `user.unlocked` | | |
| `role.permissions_changed` | switches changed or reset | `changes` = `{"added": [...], "removed": [...]}` |
| `permission.denied` | a logged-in user tries an action they are not allowed to do | helps find role setup mistakes and misuse; limited to 1 per user+action+minute so it can't flood the log |

Token refreshes are **not** logged: they happen every 30 minutes for every user and would only be noise.

### F1.11 Files touched

```
backend/
├── config/settings/base.py        # + "apps.audit" app, + AuditContextMiddleware,
│                                  #   default permission → IsActiveUser, throttle scope "password",
│                                  #   LOGIN_MAX_FAILED_ATTEMPTS, LOGIN_LOCKOUT_MINUTES, AUDIT_TRUST_X_FORWARDED_FOR
├── config/urls.py                 # + users/, roles/, audit-logs/ routers
├── apps/accounts/
│   ├── models.py                  # Role EMPLOYEE (also the new default), new User fields, RolePermission
│   ├── permissions_catalog.py     # NEW: PERMISSIONS, DEFAULT_ROLE_PERMISSIONS
│   ├── services.py                # NEW: all account/role business rules
│   ├── permissions.py             # IsActiveUser, HasPermission, ActionPermissionMixin, PermissionFieldsMixin
│   ├── serializers.py, views.py, urls.py, filters.py, admin.py
│   └── migrations/0002_roles_employee_and_security_fields.py   # rename PRODUCTION→EMPLOYEE (data migration too), default → EMPLOYEE,
│                                                               # new fields, RolePermission
├── apps/audit/                    # NEW app
│   ├── models.py, actions.py, services.py, context.py, middleware.py
│   ├── serializers.py, views.py, filters.py, urls.py, admin.py
│   └── migrations/0001_initial.py, 0002_append_only_triggers.py
└── tests/accounts/…, tests/audit/…
```

### F1.12 Tests (must pass before Feature1 is "done")

1. **Login:** success, wrong password, unknown user and inactive user all get the same `INVALID_CREDENTIALS`; lock after 10 failures; a locked user is refused even with the right password; auto-unlock after 15 minutes (`freezegun`); Owner unlock; counter reset on success; each case leaves the right audit entry.
2. **Must change password:** after create/reset, every endpoint except `profile`/`change-password`/`logout` returns `PASSWORD_CHANGE_REQUIRED`; after changing it, everything works again.
3. **Sessions:** deactivate → access token refused straight away, refresh refused; reset-password → old tokens refused; logout → refresh blacklisted.
4. **Permission matrix:** a table-driven test covering every role × every Feature1 endpoint (allowed or 403); effective permissions match F1.3 for each role; Owner switches add and remove permissions; locked codes and the Owner role can't be switched; the change takes effect on the **next request** without logging in again.
5. **Owner safety:** can't demote or deactivate the last active Owner; can't change your own role or deactivate yourself; a Manager with a wrongly granted `users.manage` still can't edit Owners (`OWNER_ONLY`); `is_staff` follows the role.
6. **Audit log:** an entry for every action in F1.10 with the correct actor, target, changes, IP and request id; no passwords or tokens in any entry (scan all entries in the tests); `save()`/`delete()`/`QuerySet.update()` and raw SQL `UPDATE`/`DELETE` are all refused; a failed action inside a transaction leaves no entry; filters and CSV export work.
7. **Field hiding:** `PermissionFieldsMixin` removes fields for users without the permission (tested with a dummy serializer).
8. **Migration and defaults:** a user with the old `PRODUCTION` role becomes `EMPLOYEE`; a user created with no role (API, admin or `create_user`) is `EMPLOYEE`; `createsuperuser` is still `OWNER`.

### F1.13 Build order

1. Catalogue + `RolePermission` + User fields + migration 0002 (rename role) → tests 4, 8.
2. `audit` app: model, append-only safeguards, context middleware, `log_event` → test 6 (core parts).
3. Account services (`authenticate_user`, create/update/deactivate/reset/unlock, role permissions) with audit calls.
4. Permission classes and field mixin; switch the project default to `IsActiveUser`.
5. Serializers + views + URLs for `auth/`, `users/`, `roles/`, `audit-logs/`.
6. Full test matrix, OpenAPI check (no schema warnings), README update.

**Done when:** all F1.12 tests pass; the Owner can create a Cashier in Swagger; the Cashier logs in, is forced to change the temporary password, and can call only the endpoints their permissions allow; every one of those steps can be seen in `GET /audit-logs/`.

### F1.14 Questions for you on Feature1

1. Is **Employee** the right name for kitchen/production/store staff, or do you need two separate roles (e.g. *Production* and *Store*)?
2. Should a **Manager** be able to create and reset passwords for Cashier/Employee accounts, or only the Owner (current plan: only the Owner)?
3. Are the defaults in F1.3 right? In particular: Manager can't see costs/profit until the Owner turns it on, and the Cashier only sees today's invoices.
4. Are 10 failed attempts → 15-minute lock, and 12-hour sessions (one shift), right for your shop?

---

## PRODUCTS

**Feature 2: products, categories, units, retail and wholesale prices, the walk-in customer, wholesale customers and one-day credit.**

**Status: built.** Plan *revision 4*; all your answers are in (also recorded in §1). The code is in `backend/apps/catalog` and `backend/apps/parties`, with tests in `backend/tests/apps/`. It builds on Feature 1: login, roles, permission codes, audit log, error format, Swagger. It matches **Phase 1 (Masters)** in §15, without suppliers, which move to the inventory feature. Where this section differs from the short sketches in §5.2, §5.3 and §9, **this section wins**.

**Goal:** when this feature is finished, the shop's ~100 products with their retail and wholesale prices and the 30–35 wholesale customers are in the system. The billing feature can then ask two questions:
- *"What does this customer pay for this product?"*
- *"Is there anything about this customer's credit the cashier should be warned about?"*

### P.1 What your answers mean for the design

| You said | What the system does |
|---|---|
| Puffs by the piece; some items in pieces, some in kg; no boxes | Two units to start: **PCS** (whole numbers only) and **KG** (up to 3 decimals, i.e. to the gram). Price is **per piece** or **per kg**. Units are a small table, so "Box" can be added later without code |
| Tea cake weighed for every sale | One product "Tea Cake", unit KG, priced per kg; the cashier enters the weight (e.g. 0.350 kg) |
| Plum cake both weighed **and** 250 g / 500 g / 1 kg fixed rates | One weighed product "Plum Cake" (KG, per kg) **plus** three **pack products** "Plum Cake 250 g / 500 g / 1 kg" (PCS, each with its own price), each recording how many kg of Plum Cake it is, so stock and cost can be worked out later |
| **One wholesale rate for all customers** | Each product has just two prices: **retail** (walk-in) and **wholesale** (every wholesale customer). **No price lists**; nothing customer-specific to maintain |
| Not GST-registered; forget taxes | **No GST fields at all.** A price is simply what the customer pays |
| Cashier can see wholesale prices | No price is hidden by role |
| Each credit bill must be paid the next day | Every credit bill is **due the next calendar day** (shop open every day) |
| **Overdue, over the limit, anything: only warn, never block billing** | The credit check **never refuses a bill**. It returns **warnings** (overdue, over limit, on hold, cash customer); the cashier reads them, ticks "acknowledged" and carries on. Each acknowledgement is written to the audit log, so the Owner can see who gave credit despite a warning |
| Old notebook dues stay in the notebook | **No opening balances.** Outstanding amounts count only bills made in the system |
| Owner and Manager change credit limits and hold | `customers.manage` (Owner and Manager by default) |
| One anonymous walk-in customer | One built-in **"Walk-in Customer"** for every counter sale; every other customer is wholesale |
| No product codes or short names; no barcode scanner | Product **codes are given automatically** (`P0001` ...) and are read-only; **names must be unique**; no short-name or barcode fields |
| ~100 products, 30–35 wholesale customers | The counter and wholesale screens load all products in one call; lists fit on one or two pages |
| Product list on paper; CSV import is good | Products can be typed in on screen, or into Excel and imported. Export → edit → import works for yearly price changes |

### P.2 Scope

**Included**
1. **Units**: PCS and KG seeded; more can be added later.
2. **Categories** with a display order for the counter screen (e.g. Puffs, Cakes, Breads, Biscuits).
3. **Products**:
   - automatic code, unique name, category, unit;
   - **retail price** and **wholesale price**;
   - sold at the counter, wholesale or both;
   - optional **pack link** (pack of which weighed product, how many kg).
4. **Bulk price changes** ("+5% on all wholesale prices, rounded to ₹1") with a preview.
5. **Customers**:
   - the built-in **walk-in customer**;
   - **wholesale customers** with name, contact, phone, address, **credit limit** and **credit hold** (with reason).
6. **Credit rules**: next-day due date; a credit status; a credit check that billing calls, which **only ever returns warnings**.
7. **Screen data**: everything the counter screen (retail) or the wholesale billing screen needs, in one call: products grouped by category, with unit, pack information and the right price.
8. **CSV import and export** for products and wholesale customers. A row-by-row check comes first; then all rows are saved or none.
9. Audit log entries, permission checks, filters, Swagger docs, read-only admin and tests, following the Feature 1 patterns.

**Not included**
- GST of any kind.
- Customer-specific prices / price lists (one wholesale rate for all).
- Opening balances / notebook dues.
- Stock, cost price, recipes, margins: the Inventory and Production features add these. They'll use the pack link.
- Bills, payments, real outstanding and overdue amounts (**Billing** feature). Until then, credit status shows ₹0 outstanding.
- Suppliers (Inventory feature).
- Barcodes, short names, product photos, named walk-in customers, offers, discount schemes.

### P.3 Key decisions

| Topic | Decision | Why |
|---|---|---|
| Prices | Exactly two per product: `retail_price` (walk-in) and `wholesale_price` (all wholesale customers) | Your rule: one wholesale rate for everyone |
| Weighed sales | Quantity up to **3 decimals of a kg**; price **per kg**; billing works out the amount = weight × price, rounded to the paisa | Matches a shop scale. The screen can let the cashier type grams and send kg |
| Fixed-weight packs | **Separate PCS products** with their own prices, linked to the weighed product with a pack weight | Pack prices are fixed and not exactly weight × per-kg price. The link lets Inventory and Production treat a 500 g pack as 0.5 kg of plum cake |
| Product identity | **Unique name** (ignoring case) + automatic read-only code | You have no codes; names are what staff use |
| Missing price | A product sold wholesale **must** have a wholesale price; a product sold at the counter **must** have a retail price. Checked when the product is saved | With only two prices, a missing one is a data-entry mistake, caught early instead of at the counter |
| Credit | **Never blocks.** Limit, hold and due dates only produce **warnings**; acknowledging them is audited | Your rule: the cashier decides |
| Walk-in credit | The anonymous walk-in customer has no credit at all: a walk-in bill is always paid in full | There is nobody to collect from. This is the one thing the billing screen won't offer, so there is no "credit" button for walk-ins; it isn't a credit warning |
| Deleting | **Nothing is deleted**; things are deactivated | Bills will point at products and customers |
| Price history | In the **audit log** (`product.price_changed`, old → new) | Bills copy the price at billing time anyway |
| Money | `Decimal(12,2)`; quantities and pack weights `Decimal(14,3)` (§4.1) | No floating-point errors |

### P.4 Data models

Four models: **Unit**, **Category**, **Product** (app `catalog`) and **Customer** (app `parties`). Every model has `created_at`, `updated_at` and `created_by` (§4.2). "Unique*" means unique ignoring upper/lower case.

#### `catalog.Unit`
| Field | Type | Notes |
|---|---|---|
| `code` | Char(10), unique* | `PCS`, `KG` |
| `name` | Char(40) | "Pieces", "Kilogram" |
| `symbol` | Char(10) | Printed on bills: "pcs", "kg" |
| `allow_decimal` | Bool | PCS: False (whole pieces). KG: True |
| `decimal_places` | PositiveSmallInt (0–3) | KG: 3 |
| `is_active` | Bool | |

Seeded by a data migration with **PCS** and **KG**. Can't be deactivated while an active product uses it (`UNIT_IN_USE`). Decimal rules can't change once a product uses it (`UNIT_RULES_LOCKED`).

#### `catalog.Category`
| Field | Type | Notes |
|---|---|---|
| `name` | Char(80), unique* | Puffs, Cakes, Breads, Biscuits ... |
| `sort_order` | PositiveInt | Order of the category tabs on the screens |
| `is_active` | Bool | Can't be deactivated while it has active products (`CATEGORY_IN_USE`, with the count) |

One level only (no sub-categories).

#### `catalog.Product`
| Field | Type | Notes |
|---|---|---|
| `code` | Char(10), unique, **automatic, read-only** | `P0001`, `P0002` ... Shown for reference and used to match rows in CSV re-imports |
| `name` | Char(120), **unique*** | "Egg Puff", "Tea Cake", "Plum Cake", "Plum Cake 500 g". Printed on bills |
| `category` | FK Category, PROTECT | Must be active when set |
| `unit` | FK Unit, PROTECT | PCS or KG; must be active. Can't be changed once bills exist (enforced by Billing) |
| `retail_price` | Decimal(12,2), nullable | Walk-in price **per piece or per kg**. **Required** (≥ ₹0.01) if `sold_retail` |
| `wholesale_price` | Decimal(12,2), nullable | Wholesale price **per piece or per kg**, the same for every wholesale customer. **Required** (≥ ₹0.01) if `sold_wholesale` |
| `sold_retail` | Bool, default True | Sold at the counter to walk-in customers |
| `sold_wholesale` | Bool, default True | Sold to wholesale customers |
| `pack_of` | FK Product, nullable, PROTECT | Only for fixed-weight packs: the **weighed product** this pack is made of ("Plum Cake 500 g" → "Plum Cake") |
| `pack_weight` | Decimal(14,3), nullable | Weight of one pack in kg (0.250 / 0.500 / 1.000). Required when `pack_of` is set |
| `is_manufactured` | Bool, default True | Made in the bakery (recipe later) vs bought and resold |
| `track_stock` | Bool, default True | Used from the Inventory feature |
| `description` | Text, optional | Internal notes |
| `is_active` | Bool | |

**Rules**
- At least one of `sold_retail` / `sold_wholesale` must be on, and each one switched on needs its price (`PRICE_REQUIRED`).
- Prices have at most 2 decimals.
- **Pack rules** (`INVALID_PACK`):
  - a pack uses unit **PCS**;
  - its `pack_of` product uses unit **KG** and is not itself a pack;
  - `pack_weight` > 0 with at most 3 decimals;
  - not a pack of itself.

**Soft warnings** are returned in a `warnings` list and never block:
- `WHOLESALE_ABOVE_RETAIL`: the wholesale price is higher than the retail price;
- `PACKS_STILL_ACTIVE`: a weighed product was deactivated while its packs are still active.

#### `parties.Customer`
| Field | Type | Notes |
|---|---|---|
| `code` | Char(10), unique, automatic, read-only | `C0001` ... (the walk-in customer is `C0000`) |
| `is_walk_in` | Bool, read-only | True only for the one built-in walk-in customer (a database constraint allows just one) |
| `name` | Char(120), unique* among wholesale customers | Business or person name as printed on bills |
| `contact_person` | Char(80), optional | |
| `phone` | Char(15) | **Required** for wholesale customers. Stored as 10 digits (spaces, `+91` and a leading `0` removed) |
| `alt_phone` | Char(15), optional | Same normalisation |
| `address` | Text, optional | Delivery address / area |
| `credit_limit` | Decimal(12,2), default 0 | The unpaid amount the shop is comfortable with. **0 = normally pays cash.** Used only for warnings |
| `credit_hold` | Bool, default False | "Be careful with credit for this customer": shows a warning on every credit bill |
| `credit_hold_reason` | Char(200), optional | Required when the hold is switched on; shown to the cashier |
| `outstanding_balance` | Decimal(12,2), read-only, cached | Kept by the Billing feature; ₹0 until then |
| `notes` | Text, optional | |
| `is_active` | Bool | |

**The walk-in customer** is created by a data migration. Only its display name can be changed. It can't be deactivated, given a credit limit or hold, exported or imported over, and it's left out of the customer list unless asked for.

**Deactivating a wholesale customer** is allowed only when they owe nothing in the system (`CUSTOMER_HAS_DUES` otherwise; this matters once Billing exists). This is an admin action, not billing, so it doesn't break the "never block billing" rule.

**Duplicates:** a new customer whose phone number already exists gets a `POSSIBLE_DUPLICATE` warning listing the matches. It's not blocked, since a family can share a phone.

**Settings** (shop-wide; they move into BusinessProfile, §4.5, later):
- `CREDIT_DAYS = 1`: a credit bill is due this many days after its date;
- `CREDIT_NEAR_LIMIT_PCT = 80`.

### P.5 Credit rules (one-day credit, warnings only)

**Due date:** a credit bill's date + 1 calendar day. Monday's bill is due Tuesday; on **Wednesday**, if still unpaid, the customer is **overdue**. Billing sets the due date on every credit bill.

**Credit status** of a wholesale customer (shown in the API and on the billing screen):
- `credit_limit`
- `outstanding`: the total unpaid on system bills
- `overdue`: the unpaid amount past its due date, plus `oldest_overdue_date` and `overdue_bills`
- `available` = max(0, limit − outstanding)
- `utilisation_pct`
- `status`, the first that applies; **all are informational**:

| Status | When |
|---|---|
| `ON_HOLD` | Credit hold is on (reason shown) |
| `OVERDUE` | Something unpaid past its due date |
| `OVER_LIMIT` | Outstanding is above the limit |
| `NEAR_LIMIT` | Outstanding ≥ 80 % of the limit |
| `CASH_CUSTOMER` | Limit is 0 |
| `OK` | Anything else |

Until the Billing feature exists, outstanding and overdue are ₹0, so status is `ON_HOLD`, `CASH_CUSTOMER` or `OK`.

**Credit check before a credit bill** (service `check_credit(customer, new_unpaid_amount)`, called by Billing). It **never refuses**. It returns a list of **warnings**, each with a message for the cashier and its details:

| Warning | When | Cashier must acknowledge? |
|---|---|---|
| `CREDIT_ON_HOLD` | Hold is on; shows the reason | Yes |
| `CREDIT_OVERDUE` | Earlier bills unpaid past their due date; shows amount, oldest date, number of bills | Yes |
| `CREDIT_LIMIT_EXCEEDED` | Outstanding + this bill's unpaid amount > limit; shows outstanding, limit, available, this bill | Yes |
| `CREDIT_CASH_CUSTOMER` | Limit is 0 (normally pays cash) | Yes |
| `CREDIT_NEAR_LIMIT` | After this bill the customer would be at ≥ 80 % of the limit | No (information) |

**How Billing will use it:** the bill screen shows the warnings. To finalize a credit bill that has warnings needing acknowledgement, the request must say which warnings were acknowledged. Any role that can bill may acknowledge. The bill then goes through, and the audit log records `credit.warnings_acknowledged` with the bill, the warnings and who acknowledged them. The Owner can review these in the audit log or a later report.

**Effect on Feature 1:** the permission `sales.override_credit_limit` is no longer needed, since nothing is ever blocked. It will be removed from the permission catalogue when Billing is built (a one-line change plus a migration for any saved switches).

**Changing credit settings** (limit, hold) has its own endpoint, needs a **reason**, and is audited (`customer.credit_changed`, old → new). Setting a limit below the current outstanding amount is allowed, with the warning `LIMIT_BELOW_OUTSTANDING`.

### P.6 Price rules

**Which price a customer pays** (service `resolve_price(customer, product)`, used by Billing):

| Customer | Price | If not possible |
|---|---|---|
| Walk-in | `retail_price` | `NOT_SOLD_RETAIL` (product is wholesale-only) |
| Wholesale | `wholesale_price` | `NOT_SOLD_WHOLESALE` (product is counter-only) |

Inactive products can't be sold (`PRODUCT_INACTIVE`). These aren't credit rules: they only stop a product from being added to the wrong kind of bill, and the screens never offer such products anyway.

**Bulk price changes** (one transaction, one audit entry listing every change):
- change retail and/or wholesale prices by a % or a fixed ₹ amount;
- for all products, one category or chosen products;
- rounded to a step (₹0.50, ₹1, ₹5 or ₹10, half up);
- `dry_run=true` returns the old → new table without saving, so the Owner checks before applying.

### P.7 Services (business rules, following Feature 1's pattern)

All changes run inside `transaction.atomic()`, check the actor's permission themselves, and write their audit entry in the same transaction.

**`apps/catalog/services.py`**

| Function | Does | Audit action |
|---|---|---|
| `create_unit` / `update_unit` / `set_unit_active` | Unique code; decimal rules locked once used; can't deactivate while used | `unit.created` / `unit.updated` / `unit.deactivated` / `unit.activated` |
| `create_category` / `update_category` / `set_category_active` / `reorder_categories` | Unique name; can't deactivate with active products; reorder takes every id in the new order | `category.*`, `category.reordered` |
| `create_product` / `update_product` | P.4 rules incl. required prices and packs; next automatic code; warnings; a price change also writes its own entry | `product.created`, `product.updated`, `product.price_changed` |
| `set_product_active` | Deactivate/activate; warns about active packs | `product.deactivated` / `product.activated` |
| `bulk_update_prices` | P.6 bulk change; dry run or apply | `product.prices_bulk_changed` |
| `screen_products(channel)` | Data for the counter (`retail`) or wholesale (`wholesale`) screen | n/a (read only) |
| `resolve_price` | P.6 | n/a (used by Billing) |
| `import_products` | CSV (P.9) | `import.products` |

**`apps/parties/services.py`**

| Function | Does | Audit action |
|---|---|---|
| `create_customer` / `update_customer` | Phone normalisation, P.4 rules, next code, duplicate-phone warning | `customer.created` / `customer.updated` |
| `update_credit_settings` | Limit, hold + reason (P.5) | `customer.credit_changed` |
| `set_customer_active` | Refuses the walk-in customer and customers with dues | `customer.deactivated` / `customer.activated` |
| `credit_status` / `check_credit` | P.5 (warnings only) | n/a / used by Billing |
| `import_customers` | CSV (P.9) | `import.customers` |

### P.8 Permissions

No new codes; Feature 1's catalogue already has them, and its defaults match your answers:

| Code | Allows in this feature | Default roles |
|---|---|---|
| `catalog.view` | View units, categories, products (retail **and** wholesale prices); screen data | Owner, Manager, Cashier, Employee |
| `catalog.manage` | Create, edit, deactivate units, categories, products; bulk price changes; product import | Owner, Manager |
| `customers.view` | View customers and credit status | Owner, Manager, Cashier |
| `customers.manage` | Create, edit, deactivate customers; **credit limit and hold**; customer import | **Owner, Manager** |

### P.9 CSV import and export

- **Template:** `GET .../import-template/` gives a CSV with the right headers and example rows. Fill it in Excel and save as CSV, UTF-8. Example rows (prices are only examples):

  | name | category | unit | retail_price | wholesale_price | pack_of | pack_weight |
  |---|---|---|---|---|---|---|
  | Egg Puff | Puffs | PCS | 15.00 | 12.00 | | |
  | Tea Cake | Cakes | KG | 360.00 | 320.00 | | |
  | Plum Cake | Cakes | KG | 480.00 | 420.00 | | |
  | Plum Cake 500 g | Cakes | PCS | 250.00 | 220.00 | Plum Cake | 0.500 |

- **Dry run first:** `POST .../import/` with `dry_run=true` (the default) checks every row. It returns a summary and, for each row, "create", "update" or its errors. Nothing is saved.
  - Products are matched by `code` if filled (from an export), otherwise by **name**.
  - Customers are matched by `code`, otherwise by name.
- **Apply:** the same call with `dry_run=false` saves **all rows or none**.
- **Limits:** 2 MB and 5,000 rows per file; comma or semicolon separators; UTF-8 with or without BOM.
- **Product columns:** code (blank for new products), name, category (by name; created if missing, noted in the result), unit (`PCS`/`KG`), retail_price, wholesale_price, sold_retail, sold_wholesale, pack_of (product name), pack_weight (kg), is_manufactured, is_active. Packs can be in the same file as their weighed product.
- **Customer columns:** code (blank = new), name, contact_person, phone, alt_phone, address, credit_limit.
- **Export** uses the same columns and the list endpoint's filters. Export → edit prices in Excel → import is the yearly price-change workflow, and an export of wholesale products is the **wholesale rate card** to share with customers.

### P.10 APIs

All under `/api/v1/`, JWT required, same error format, pagination, `?search=` and `?ordering=` as Feature 1. DELETE answers **405**: deactivate instead. Every endpoint gets Swagger docs (summary, description, examples, specific errors).

#### Units
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 1 | GET | `catalog/units/` | `catalog.view` | List. Filters: `is_active`, `allow_decimal`; search code/name |
| 2 | POST | `catalog/units/` | `catalog.manage` | Create (e.g. BOX later) |
| 3 | GET | `catalog/units/{id}/` | `catalog.view` | One unit, with how many products use it |
| 4 | PATCH | `catalog/units/{id}/` | `catalog.manage` | Edit name/symbol; decimal rules locked once used |
| 5 | POST | `catalog/units/{id}/deactivate/` | `catalog.manage` | Deactivate (`UNIT_IN_USE` if active products use it) |
| 6 | POST | `catalog/units/{id}/activate/` | `catalog.manage` | Activate |

#### Categories
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 7 | GET | `catalog/categories/` | `catalog.view` | List in display order, with product counts. Filters: `is_active`; search name |
| 8 | POST | `catalog/categories/` | `catalog.manage` | Create |
| 9 | GET | `catalog/categories/{id}/` | `catalog.view` | One category |
| 10 | PATCH | `catalog/categories/{id}/` | `catalog.manage` | Rename / change order |
| 11 | POST | `catalog/categories/{id}/deactivate/` | `catalog.manage` | Deactivate (`CATEGORY_IN_USE` if it has active products) |
| 12 | POST | `catalog/categories/{id}/activate/` | `catalog.manage` | Activate |
| 13 | POST | `catalog/categories/reorder/` | `catalog.manage` | Set the tab order (every id, in order) |

#### Products
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 14 | GET | `catalog/products/` | `catalog.view` | List. Filters: `category`, `unit`, `is_active`, `sold_retail`, `sold_wholesale`, `is_manufactured`, `is_pack`, `pack_of`, `retail_price_min/max`, `wholesale_price_min/max`; search name/code; ordering name, code, category, retail_price, wholesale_price, updated_at |
| 15 | POST | `catalog/products/` | `catalog.manage` | Create (code automatic; reply includes `warnings`) |
| 16 | GET | `catalog/products/{id}/` | `catalog.view` | One product, with its packs (if weighed) or its weighed product (if a pack) |
| 17 | PATCH | `catalog/products/{id}/` | `catalog.manage` | Edit (price changes audited separately) |
| 18 | POST | `catalog/products/{id}/deactivate/` | `catalog.manage` | Deactivate (warning if active packs remain) |
| 19 | POST | `catalog/products/{id}/activate/` | `catalog.manage` | Activate |
| 20 | GET | `catalog/products/screen/?channel=retail\|wholesale` | `catalog.view` | Billing-screen data in one call (not paginated): active products for that channel, grouped by category in display order, with unit (PCS / KG and decimals), **the price for that channel**, and packs listed next to their weighed product |
| 21 | POST | `catalog/products/bulk-price-update/` | `catalog.manage` | Bulk retail/wholesale change by % or ₹ with rounding; `dry_run` |
| 22 | GET | `catalog/products/export/` | `catalog.view` | CSV export (same filters as #14; `?sold_wholesale=true` = wholesale rate card) |
| 23 | GET | `catalog/products/import-template/` | `catalog.manage` | CSV template with examples |
| 24 | POST | `catalog/products/import/` | `catalog.manage` | CSV import, `dry_run` by default |

#### Customers
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 25 | GET | `customers/` | `customers.view` | Wholesale customers (the walk-in only with `?include_walk_in=true`). Filters: `is_active`, `credit_status` (ON_HOLD / OVERDUE / OVER_LIMIT / NEAR_LIMIT / CASH_CUSTOMER / OK), `credit_hold`; search code/name/contact/phone; ordering name, code, outstanding_balance, credit_limit, created_at |
| 26 | POST | `customers/` | `customers.manage` | Create a wholesale customer (reply may include `POSSIBLE_DUPLICATE`) |
| 27 | GET | `customers/{id}/` | `customers.view` | One customer with credit status |
| 28 | PATCH | `customers/{id}/` | `customers.manage` | Edit name, contact, phone, address, notes (credit settings have their own endpoint) |
| 29 | POST | `customers/{id}/deactivate/` | `customers.manage` | Deactivate (`CUSTOMER_HAS_DUES` if money is owed; never the walk-in) |
| 30 | POST | `customers/{id}/activate/` | `customers.manage` | Activate |
| 31 | GET | `customers/{id}/credit/` | `customers.view` | Credit status (P.5) |
| 32 | PATCH | `customers/{id}/credit/` | `customers.manage` | Change limit and/or hold; `reason` required |
| 33 | GET | `customers/walk-in/` | `customers.view` | The built-in walk-in customer (for the counter screen) |
| 34 | GET | `customers/export/` | `customers.view` | CSV export (same filters as #25) |
| 35 | GET | `customers/import-template/` | `customers.manage` | CSV template |
| 36 | POST | `customers/import/` | `customers.manage` | CSV import, `dry_run` by default |

**36 endpoints in total:** 6 units, 7 categories, 11 products and 12 customers.

**Page sizes** (changed later, at your request): the product list shows **15** per page, categories **10**, units **5** (`apps/catalog/pagination.py`). `?page_size=` still chooses another size, up to 200; the frontend's drop-downs use that to fetch every category and unit at once. Other lists keep the project default of 50.

#### New error codes
`UNIT_IN_USE`, `UNIT_RULES_LOCKED`, `CATEGORY_IN_USE`, `DUPLICATE_NAME`, `INVALID_PHONE`, `PRICE_REQUIRED`, `INVALID_PACK`, `PRODUCT_INACTIVE`, `NOT_SOLD_RETAIL`, `NOT_SOLD_WHOLESALE`, `WALK_IN_CUSTOMER`, `CUSTOMER_HAS_DUES`, `IMPORT_INVALID` (row errors in details), `IMPORT_TOO_LARGE`.

**Warning codes** (a `warnings` list on successful replies; never block): `WHOLESALE_ABOVE_RETAIL`, `PACKS_STILL_ACTIVE`, `POSSIBLE_DUPLICATE`, `LIMIT_BELOW_OUTSTANDING`, and from the credit check `CREDIT_ON_HOLD`, `CREDIT_OVERDUE`, `CREDIT_LIMIT_EXCEEDED`, `CREDIT_CASH_CUSTOMER`, `CREDIT_NEAR_LIMIT`.

### P.11 Serializers, filters, admin (following Feature 1)

- **Serializers:** short list and full detail serializers for products and customers. Create/update serializers call the services. Read-only fields are documented on each, as in Feature 1: codes, `is_walk_in`, `outstanding_balance`, counts, credit status and pack children.
- **Filters:** `catalog/filters.py` and `parties/filters.py`, with the parameters in P.10 and help text for Swagger.
- **Admin:** read-only views of the four models for Owners (by `catalog.view` / `customers.view`), with no add, change or delete.
- **Swagger:** `catalog/api_docs.py` and `parties/api_docs.py`; the common-error hook covers 400/401/403/404/429; `docs/openapi.yaml` is regenerated.

### P.12 Audit actions added

`unit.created`, `unit.updated`, `unit.deactivated`, `unit.activated`, `category.created`, `category.updated`, `category.deactivated`, `category.activated`, `category.reordered`, `product.created`, `product.updated`, `product.price_changed`, `product.prices_bulk_changed`, `product.deactivated`, `product.activated`, `customer.created`, `customer.updated`, `customer.credit_changed`, `customer.deactivated`, `customer.activated`, `import.products`, `import.customers`. Billing will add `credit.warnings_acknowledged`.

### P.13 Tests (must pass before Feature 2 is "done")

1. **Units:** PCS and KG seeded; PCS refuses 1.5; KG accepts 0.350 and refuses 0.3505; can't deactivate or change decimals while in use.
2. **Categories:** unique names ignoring case; can't deactivate with active products; reorder.
3. **Products:**
   - automatic codes `P0001`, `P0002` ..., read-only;
   - names unique ignoring case;
   - retail price required when sold retail, wholesale price required when sold wholesale;
   - inactive category or unit refused;
   - warnings;
   - a price change writes `product.price_changed` with old and new.
4. **Packs:**
   - "Plum Cake 500 g" (PCS, 0.500) linked to "Plum Cake" (KG) is accepted;
   - refused: a pack of a PCS product, a pack of a pack, a KG pack, a missing or zero weight, or a pack of itself;
   - deactivating Plum Cake warns about active packs.
5. **Prices and screens:**
   - walk-in → retail price; wholesale customer → wholesale price;
   - a wholesale-only product refused for walk-in and vice versa; inactive product refused;
   - Tea Cake priced per kg; a plum-cake pack per piece;
   - the retail and wholesale screen data show the right products, prices and grouping.
6. **Bulk changes:** % and ₹; retail, wholesale or both; every rounding step; dry run saves nothing; apply writes one audit entry with every change.
7. **Customers:**
   - phone normalisation and required phone;
   - automatic codes;
   - duplicate-phone warning;
   - the walk-in can't be deactivated or given credit settings, and is hidden from the list by default.
8. **Credit (warnings only):**
   - every status in P.5, using fake outstanding and overdue values so Billing can rely on them;
   - `check_credit` **never raises**;
   - it returns exactly the expected warnings: at the limit no warning, one paisa over `CREDIT_LIMIT_EXCEEDED`; hold, overdue and cash customer each produce their warning; near-limit is information only;
   - changes need a reason and are audited.
9. **Import/export:**
   - dry run reports row errors and saves nothing;
   - apply is all-or-nothing;
   - matching by code then name;
   - packs and their weighed product in the same file;
   - size and row limits;
   - BOM and semicolon files;
   - export → import round trip gives no changes.
10. **Permissions:** a table-driven test covering every role × all 36 endpoints (allowed or 403); DELETE answers 405.
11. **Swagger:** schema valid with no warnings, every new operation documented, `docs/openapi.yaml` up to date.

### P.14 Build order

1. `catalog`: Unit (+ PCS/KG seed), Category, Product incl. packs → services → serializers → filters → views/URLs → admin → docs → tests.
2. Screen data, price resolution, bulk price changes.
3. `parties`: Customer (+ walk-in seed) → services incl. credit status and warnings-only credit check → API → tests.
4. CSV import/export for products and customers.
5. Permission-matrix test, Swagger and README update, curl happy-flow run (like Feature 1).

**Done when:**
- the puffs (per piece), Tea Cake (per kg), Plum Cake (per kg) and its 250 g / 500 g / 1 kg packs are entered with retail and wholesale prices;
- the retail and wholesale screen endpoints return them grouped by category, with packs next to Plum Cake;
- the wholesale customers are entered with credit limits;
- the credit check returns warnings and never blocks;
- every change is in the audit log.

### P.15 Open questions

None. Every question so far is answered. Anything new that comes up while building will be asked before it changes the design.

---

## BILLING

**Feature 3: the billing engine.** It covers:
- a cart with line and bill discounts;
- checkout into an invoice numbered without gaps per financial year;
- invoices that can never be changed once finalized;
- cancellation through credit notes;
- a paid / credit field (cash or UPI when paid);
- customer outstanding balances.

**Status: built.** Plan *revision 3*; all questions answered (also recorded in §1). The code is in `backend/apps/sales`, with tests in `backend/tests/apps/sales/`. It builds on Feature 1 (login, roles, permission codes, audit log) and Feature 2:
- products with retail/wholesale prices, PCS/KG units and fixed-weight packs;
- the walk-in customer and wholesale customers;
- one-day credit with warnings only;
- the existing hooks `resolve_price`, `check_credit`, `get_credit_figures` and `due_date_for`.

Where this section differs from the older sketches in §5.6, §6.1–§6.4 and §11, **this section wins**:
- no GST;
- no payment records, only a paid / credit field;
- no opening balances;
- no rounding to the rupee;
- PDFs come in the next feature.

### B.1 What you asked for and what the system does

| You asked for | What the system does |
|---|---|
| A cart | A **server-side cart** per bill being made. The cashier adds products (pieces, or a weight for KG items), changes quantities, adds discounts and sees live totals. A cart can be **put on hold** and picked up again from any counter. Carts are drafts: no bill number, freely changeable |
| Bill numbers like `CB260000001` and `WS260000001` | **Bill type + 2-digit year + 7-digit number**: `CB` = counter bill (walk-in), `WS` = wholesale customer. Each type has **its own counter**, restarting at 0000001 every financial year (April). Examples: `CB260000001`, `CB260000002` … and `WS260000001` … |
| Gap-free numbering, reset every financial year; same pattern for credit notes | The counters **restart at 0000001 every 1 April**. Credit notes follow the same pattern: `CN260000001`. The number is given **only when the cart is checked out**, in the same database transaction that saves the bill, from a locked counter. A discarded cart or a failed checkout never uses up a number |
| Bills always in 2 decimals, never rounded | Every amount is kept and shown with **exactly 2 decimals**. The total is **not** rounded to the rupee and there is **no "round off"** line: 0.347 kg × ₹480.00 = **₹166.56**, and the customer pays ₹166.56 |
| Discounts; a cashier may give at most 2 % | A **line discount** (% or ₹ on one product) and a **bill discount** (% or ₹ on the whole bill). Total discount up to **2 %** of the bill for anyone; more needs `sales.discount_above_limit` (**Owner, Manager**) |
| Cashiers can bill wholesale customers too | Cashiers get `sales.wholesale_invoice`, so they can make wholesale bills (paid or on credit), acknowledging credit warnings like anyone else |
| Finalized bills can't be changed | Once checked out, a bill and its lines are **locked**: in the service, in the model, and by **database triggers**. Only the payment fields and the "cancelled" marker can change, and only through their own endpoints |
| Paid by cash or UPI, or on credit; no part payment; no payment system | Each bill has **payment status** `PAID` or `CREDIT`. When `PAID`, **one payment mode**, `CASH` **or** `UPI`, for the **full amount**. No split payments, no part payments, no payment records. Walk-in bills are always `PAID`; wholesale bills can be `PAID` or `CREDIT` (due the next day) |
| Owner, Manager and Cashier can mark a bill paid | **Mark paid** (CREDIT → PAID, cash or UPI, full amount) is allowed for Owner, Manager and Cashier (`payments.record`, already their default). Several bills of one customer can be marked paid at once. Undoing a wrong "paid" (PAID → CREDIT, with a reason) is also allowed for **Owner, Manager and Cashier** (`payments.void`). Every change is audited with who did it and why |
| Cancel a paid bill too; no partial returns; full amount returned | Any bill, paid or on credit, can be cancelled **as a whole** with a **credit note**. For a **paid** bill, the credit note records that the **full amount was given back** and how (cash or UPI). For a **credit** bill, nothing is refunded and the amount simply stops being owed |
| Customer outstanding balances | Outstanding = total of a customer's **unpaid (CREDIT), not cancelled** bills, kept in `Customer.outstanding_balance` (Feature 2's field). Overdue = unpaid past the due date (the next day). There's an outstanding list, and Feature 2's credit status and warnings now use these real figures |

### B.2 Scope

**Included**
1. New app **`sales`** with carts, invoices (bills), credit notes and document number sequences.
2. Cart: create, change customer, add, change and remove items, line and bill discounts, live totals, hold and resume, discard, checkout.
3. Checkout:
   - prices fixed from Feature 2 at that moment;
   - the gap-free number is given;
   - customer and product details are copied onto the bill;
   - the payment status is set;
   - credit warnings must be acknowledged;
   - outstanding is updated.
4. Bills: list, filter, view. Mark paid (one or several), undo paid (correction). Cancel with a credit note.
5. Credit notes: list and view.
6. Outstanding balances: per-customer list with overdue. Feature 2's `get_credit_figures` is replaced with real figures.
7. **Locking:** bills and credit notes can't be changed (services, models, DB triggers). Feature 2 rule enforced here: a product's unit can't change once it has been billed.
8. Audit entries, permissions, filters, Swagger docs, read-only admin, tests. Same patterns and test layout (`tests/apps/sales/...`) as before.

**Not included (later features)**
- **Printing:** A4 bill and 80 mm receipt PDFs. This is the next feature; the bills already hold everything needed.
- **A payments system:** payment records, receipts, advances.
- **Part payments and split cash+UPI payments:** not allowed, as you decided.
- **Partial returns:** as you decided, only whole bills are cancelled. Credit notes have their own lines, so partial returns could be added later without changing the tables.
- Stock deduction (Inventory feature) and cost/profit (Production feature). Bill lines keep product, quantity and pack weight for them.
- Reports: daily sales, cash/UPI tally, product sales (Reports feature).
- GST, backdated bills, changing a line's price by hand (`sales.override_price` stays unused; use a discount).

### B.3 Key decisions

| Topic | Decision | Why |
|---|---|---|
| Cart storage | **Separate cart tables** (`Cart`, `CartItem`), not "draft bills" | The bill table holds only real numbered documents, which keeps numbering, locking and reports simple |
| Customer → price | The cart's **customer decides the price**: walk-in → retail, wholesale → wholesale (`resolve_price`). Changing the customer re-prices the cart | One retail and one wholesale rate |
| When prices are fixed | The cart shows **current** prices; the price is **fixed on the bill at checkout** | A bill never changes afterwards |
| Number format | `{type}{yy}{number:07d}`: `CB` / `WS` + 2-digit year + 7 digits (11 characters); up to 9,999,999 bills per type per year | Your format |
| The year in the number | The **financial year's starting year**: FY 2026-27 (1 Apr 2026 – 31 Mar 2027) → `26`. The counter restarts at 0000001 on 1 April | Your rule: reset every financial year. The 2 digits name the financial year the bill belongs to, so `…26…` runs until 31 March 2027 |
| Number given | **At checkout only**, in the same transaction that saves the bill, from a locked sequence row | The only way to be truly gap-free |
| Bill date | **Always today** (shop time) at checkout; no backdating | Keeps numbers and dates in order |
| Amounts | Every amount **2 decimals**, rounded to the paisa (half up) only where a multiplication or % makes more decimals; **the total is never rounded to the rupee** | Your rule |
| Bill discount in reports | Spread across the lines in proportion to their value (the paise left over go to the largest line) | Product sales reports later show what was really earned per product |
| Discount limit | Total discount (line + bill) as % of the bill before discounts: **up to 2 %** for everyone; above needs `sales.discount_above_limit` (Owner, Manager). Checked when a discount is entered **and** at checkout | Your rule. This is a permission check, not credit, so it does block |
| Credit warnings | At checkout of a CREDIT bill, `check_credit` runs. Warnings that need acknowledging must be listed in `acknowledged_warnings`, otherwise the reply is the list of warnings to show (409). The cashier ticks them and sends again | "Only warn, let the cashier decide". The acknowledgement is audited |
| Walk-in bills | Always `PAID` (cash or UPI, full amount) | Nobody to collect from |
| One payment mode, full amount | `CASH` or `UPI` only; a paid bill is paid in full; for cash, the amount given (if entered) must cover the total and the change is worked out | No part payments or split payments |
| Mark paid / undo | Mark paid: Owner, Manager, Cashier (`payments.record`). Undo paid (PAID → CREDIT, with a reason): Owner, Manager, Cashier (`payments.void`). Paid date: today or earlier, not before the bill date | Your rule. The required reason and the audit entry (who, when, why) let the Owner review every undo |
| Outstanding | Cached on the customer, updated in the same transaction as every checkout, status change and cancellation; a check command can rebuild it | Fast lists; the check command proves it's right |
| Cancellation | Whole bill only, with a credit note. **Paid bill → the full amount is returned** (cash or UPI, default the bill's payment mode). **Credit bill → nothing returned**, the amount stops being owed | Your rule |
| Nothing deleted | Bills and credit notes are never deleted. Cart items *can* be removed (a cart is a draft) | Billing history is permanent; drafts are not |

### B.4 Calculation rules (2 decimals, no rounding of the total)

In order, for every cart (live) and at checkout (final):
1. **Line gross** = quantity × unit price, to 2 decimals (half up). Quantity follows the unit: whole pieces for PCS; up to 3 decimals (grams) for KG.
   - 2 × ₹15.00 = ₹30.00
   - 0.347 kg × ₹480.00 = ₹166.56
2. **Line discount:** a % of the line gross or a ₹ amount, to 2 decimals, never more than the line gross.
3. **Line net** = line gross − line discount.
4. **Subtotal** = sum of line nets.
5. **Bill discount:** a % of the subtotal or a ₹ amount, to 2 decimals, never more than the subtotal.
6. **Grand total** = subtotal − bill discount. **Exactly this, 2 decimals, not rounded.**
7. **Bill discount share** per line = bill discount × line net ÷ subtotal, to 2 decimals. Whatever is left over goes to the largest line, so the shares add up exactly.
8. **Discount %** (for the 2 % limit) = (all line discounts + bill discount) ÷ sum of line gross × 100.
9. **Change** (cash with amount given) = amount given − grand total, 2 decimals.
10. **Due date** (credit bills) = bill date + 1 day (Feature 2's `due_date_for`).

A grand total of ₹0.00 (everything discounted) needs `sales.discount_above_limit`.

### B.5 Data models (new app `sales`)

All money `Decimal(12,2)`, quantities `Decimal(14,3)`. Every model has `created_at`, `updated_at`, `created_by`.

#### `sales.DocumentSequence`: the gap-free counters
| Field | Type | Notes |
|---|---|---|
| `series` | Char(20) | `COUNTER_BILL`, `WHOLESALE_BILL`, `CREDIT_NOTE` |
| `fy_start_year` | PositiveSmallInt | 2026 for FY 2026-27 |
| `last_number` | PositiveInt | Last number given (max 9,999,999) |

Constraint: `unique(series, fy_start_year)`. The row is locked and increased inside the checkout or cancel transaction, and a new row starts on the first document of each financial year.

**Number format:** `{prefix}{yy}{number:07d}`:

| Series | Prefix | First number in FY 2026-27 |
|---|---|---|
| Counter bills (walk-in) | `CB` | `CB260000001` |
| Wholesale bills | `WS` | `WS260000001` |
| Credit notes | `CN` | `CN260000001` |

Prefixes are settings (`DOCUMENT_PREFIXES`). `yy` = the last 2 digits of the financial year's starting year, using `FY_START_MONTH` = 4 (April).

#### `sales.Cart`: a bill being made (draft)
| Field | Type | Notes |
|---|---|---|
| `id` | UUID | Can't be guessed or confused with bill ids |
| `customer` | FK Customer, PROTECT | Walk-in by default; a wholesale customer switches the cart to wholesale prices |
| `status` | `OPEN` / `HELD` / `CHECKED_OUT` / `DISCARDED` | Only OPEN and HELD can be changed |
| `label` | Char(60), optional | For held bills, e.g. "Blue shirt", "Hotel Sagar boy" |
| `note` | Char(200), optional | Copied to the bill |
| `bill_discount_type` | `NONE` / `PERCENT` / `AMOUNT` | |
| `bill_discount_value` | Decimal(12,2) | The % or ₹ as entered |
| `invoice` | One-to-one Invoice, nullable | Set at checkout |
| `created_by` | FK User | Who started it |
| `checked_out_at`, `discarded_at` | DateTime, nullable | |

Read-only (calculated in every reply, never stored):
- the channel (from the customer);
- live line and bill totals;
- the discount %;
- credit warnings (wholesale);
- any unavailable items.

#### `sales.CartItem`: one line in a cart
| Field | Type | Notes |
|---|---|---|
| `cart` | FK Cart, CASCADE | |
| `product` | FK Product, PROTECT | Must be active and sold on the cart's channel when added |
| `quantity` | Decimal(14,3) | Checked against the product's unit (PCS whole; KG ≤ 3 decimals) |
| `discount_type` | `NONE` / `PERCENT` / `AMOUNT` | |
| `discount_value` | Decimal(12,2) | As entered |
| `position` | PositiveSmallInt | Order on the screen and on the bill |

Adding a product already in the cart **increases its quantity**. No price is stored: it's always the product's current price until checkout.

#### `sales.Invoice`: a finalized bill (locked)
| Field | Type | Notes |
|---|---|---|
| `number` | Char(11), unique | `CB260000042` / `WS260000007` |
| `series` | Char(20) | `COUNTER_BILL` / `WHOLESALE_BILL` |
| `fy_start_year`, `sequence` | Ints | `unique(series, fy_start_year, sequence)`: the database backstop for "no duplicates" |
| `invoice_date` | Date | Today (shop time) at checkout |
| `channel` | `RETAIL` / `WHOLESALE` | |
| `customer` | FK Customer, PROTECT | |
| `customer_code`, `customer_name`, `customer_phone`, `customer_address` | Snapshot | As at checkout: reprints never change |
| `subtotal_gross` | Money | Sum of line gross |
| `line_discount_total` | Money | |
| `bill_discount_type`, `bill_discount_value`, `bill_discount_amount` | | As entered and as worked out |
| `discount_total` | Money | Line + bill discounts |
| `grand_total` | Money | B.4 step 6: 2 decimals, **not rounded** |
| `discount_pct` | Decimal(5,2) | For the 2 % limit and reports |
| `payment_status` | `PAID` / `CREDIT` | **Changeable** only through mark-paid / undo-paid |
| `payment_mode` | `CASH` / `UPI` / null | Required when PAID (full amount); null when CREDIT |
| `paid_on` | Date, nullable | Date the money came in |
| `payment_updated_by`, `payment_updated_at` | FK User / DateTime | Last payment-status change |
| `due_date` | Date, nullable | Credit bills: bill date + 1. Kept when paid, for history |
| `amount_tendered`, `change_returned` | Money, nullable | Counter cash only, for the receipt |
| `status` | `FINALIZED` / `CANCELLED` | CANCELLED only when a credit note is created |
| `acknowledged_warnings` | JSON list | Credit warnings acknowledged at checkout |
| `note` | Char(200) | From the cart |
| `finalized_by` | FK User | Who checked out |
| `cart` | One-to-one Cart | Where it came from |

**Locked once created:** everything except `payment_status`, `payment_mode`, `paid_on`, `payment_updated_by`, `payment_updated_at` and `status` (→ CANCELLED). Never deleted.

Indexes:
- `(invoice_date, status)`
- `(customer, payment_status, status)`
- `(payment_status, due_date)`

#### `sales.InvoiceLine`: one line of a bill (locked)
| Field | Type | Notes |
|---|---|---|
| `invoice` | FK Invoice, PROTECT | |
| `line_no` | PositiveSmallInt | 1, 2, 3 ... |
| `product` | FK Product, PROTECT | |
| `product_code`, `product_name`, `unit_code`, `unit_symbol` | Snapshot | |
| `pack_of`, `pack_weight` | Snapshot, nullable | Lets Inventory later count a 500 g pack as 0.5 kg of plum cake |
| `quantity` | Decimal(14,3) | |
| `unit_price` | Money | Retail or wholesale price at checkout |
| `gross_amount` | Money | quantity × unit price |
| `discount_type`, `discount_value`, `discount_amount` | | Line discount |
| `bill_discount_share` | Money | This line's part of the bill discount |
| `net_amount` | Money | gross − line discount − bill discount share |

Constraint: `unique(invoice, line_no)`. Never changed, never deleted.

#### `sales.CreditNote`: cancels a whole bill (locked)
| Field | Type | Notes |
|---|---|---|
| `number` | Char(11), unique | `CN260000003` |
| `fy_start_year`, `sequence` | Ints | `unique(fy_start_year, sequence)` |
| `note_date` | Date | Today |
| `invoice` | One-to-one Invoice, PROTECT | One credit note cancels one whole bill |
| `customer` + snapshot fields | | As on the bill |
| `amount` | Money | = the bill's grand total (always the full amount) |
| `reason` | Char(200) | Required |
| `invoice_was` | `PAID` / `CREDIT` | The bill's payment status at cancellation |
| `refund_mode` | `CASH` / `UPI` / `NONE` | **Paid bill:** how the **full amount** was given back (CASH or UPI; defaults to the bill's payment mode). **Credit bill:** `NONE` |
| `refund_amount` | Money | Paid bill: = `amount` (always the full amount). Credit bill: 0.00 |

#### `sales.CreditNoteLine` (locked)
Copies of the bill's lines (product, quantities, amounts).

**Locking at the database level:** SQLite triggers, in their own migration:
- refuse **any** UPDATE or DELETE on bill lines, credit notes and credit-note lines;
- refuse DELETE on bills, and UPDATE of any bill column except the payment fields and `status`.

**Changes to Feature 2 tables:** none in the database. `Customer.outstanding_balance` (already there) is kept up to date by this feature.

### B.6 Outstanding balances and overdue

- **Outstanding** of a customer = sum of `grand_total` of their bills with `status = FINALIZED` and `payment_status = CREDIT`.
- **Overdue** = the same, limited to `due_date < today`. Also reported: the oldest due date and the number of bills.
- **Kept up to date** in the same transaction as:

  | Event | Outstanding |
  |---|---|
  | Checkout as CREDIT | + grand total |
  | Mark paid | − grand total |
  | Undo paid | + grand total |
  | Cancel a credit bill | − grand total |
  | Cancel a paid bill | no change: it was already paid, and the money goes back |

- **Feature 2 hook:** `parties.services.get_credit_figures(customer)` starts returning these real figures. So the credit status, the `credit_status` filter and `check_credit` all work with real numbers with no change to their code, and `CUSTOMER_HAS_DUES` now blocks deactivating a customer who owes money.
- **Safety check:** the management command `check_outstanding` recomputes every customer from their bills and reports (or fixes, with `--fix`) any difference.

### B.7 Flows

**Counter sale (walk-in)**
1. `POST carts/` (no customer = walk-in).
2. Add items: `POST carts/{id}/items/` (2 × Egg Puff, 0.347 kg Tea Cake).
3. The cart shows ₹30.00 + ₹124.92 = **₹154.92**.
4. Checkout with `payment_status: PAID`, `payment_mode: CASH`, `amount_tendered: 200.00`.
5. Bill `CB260000042` is created; change **₹45.08**.

**Wholesale sale on credit (a cashier can do this)**
1. `POST carts/` with the customer (wholesale prices).
2. Add items.
3. Checkout with `payment_status: CREDIT`. If the customer is overdue, over the limit or on hold, the reply is `409 CREDIT_WARNINGS_NOT_ACKNOWLEDGED` with the warnings.
4. The cashier decides. To go ahead, checkout again with the warnings in `acknowledged_warnings`.
5. Bill `WS260000007` is created, due tomorrow, and outstanding goes up.

**Next day: customer pays in full**
- The Owner, a Manager or a Cashier opens the outstanding list or the customer's unpaid bills.
- **Mark paid**, cash or UPI, for one bill or several.
- Outstanding goes down; each change is audited.

**Wrong bill, already paid**
1. `POST invoices/{id}/cancel/` with a reason.
2. The credit note `CN260000003` records that the **full ₹154.92 was given back** in cash (or UPI).
3. The bill shows CANCELLED; its number stays.
4. A new, correct bill is made from a new cart.

**Wrong bill, on credit:** same, but nothing is given back, and the customer's outstanding goes down by the bill's total.

**Hold a bill:** `PATCH carts/{id}/` with `status: HELD` and a `label`. Held carts show in `GET carts/?status=HELD` from any counter; `PATCH` back to `OPEN` to continue.

### B.8 Services (following the Feature 1 & 2 patterns)

All changes run in `transaction.atomic()`, check the actor's permission themselves, and write their audit entry in the same transaction.

**`apps/sales/services/carts.py`**
| Function | Does | Audit |
|---|---|---|
| `create_cart(actor, customer=None)` | New OPEN cart; walk-in by default; channel permission checked | n/a (drafts aren't audited) |
| `update_cart(actor, cart, **fields)` | Customer (re-prices, checks items are sold on the new channel), label, note, OPEN ↔ HELD, bill discount (2 % limit checked) | n/a |
| `add_item(actor, cart, product, quantity, discount...)` | Product active and sold on the channel; quantity fits the unit; merges with an existing line | n/a |
| `update_item` / `remove_item` / `clear_cart` | Change quantity or discount, remove one line, remove all | n/a |
| `discard_cart(actor, cart)` | Status DISCARDED | n/a |
| `price_cart(cart)` | B.4 with current prices: lines, totals, discount %, unavailable items, credit warnings preview (wholesale) | n/a (read only) |
| `check_discount_limit(actor, totals)` | 403 DISCOUNT_ABOVE_LIMIT if above `MAX_DISCOUNT_PCT` (2) and the actor lacks `sales.discount_above_limit` | n/a |

**`apps/sales/services/numbering.py`**
| Function | Does |
|---|---|
| `financial_year(on_date)` | 2026-06-01 → 2026; 2027-03-31 → 2026; 2027-04-01 → 2027 |
| `next_document_number(series, on_date)` | Locks the (series, FY) row, +1, returns e.g. `WS260000007` (and the sequence number); refuses beyond 9,999,999 |

**`apps/sales/services/checkout.py`**
| Function | Does | Audit |
|---|---|---|
| `checkout(actor, cart, *, payment_status, payment_mode=None, amount_tendered=None, acknowledged_warnings=())` | B.4 + the rules in B.9; takes the number; creates the bill + lines with snapshots; updates outstanding; closes the cart. Checking out an already checked-out cart returns its bill again (safe to retry) | `invoice.finalized`; `credit.warnings_acknowledged` (when there were warnings) |

**`apps/sales/services/invoices.py`**
| Function | Does | Audit |
|---|---|---|
| `mark_paid(actor, invoice, *, payment_mode, paid_on=None)` | CREDIT → PAID, full amount, CASH or UPI; needs `payments.record`; `paid_on` between the bill date and today; not for cancelled bills; outstanding − total | `invoice.payment_status_changed` |
| `mark_paid_bulk(actor, invoices, *, payment_mode, paid_on=None)` | Same for several unpaid bills of **one** customer, all or nothing | one entry per bill + `invoice.bulk_marked_paid` |
| `undo_paid(actor, invoice, *, reason)` | PAID → CREDIT (a correction); wholesale bills only; needs `payments.void` (Owner, Manager, Cashier); reason required (3-200 characters); not for cancelled bills; outstanding + total | `invoice.payment_status_changed` (with the reason) |
| `cancel_invoice(actor, invoice, *, reason, refund_mode=None)` | Needs `sales.cancel_invoice`; whole bill only. Creates the credit note + lines (next `CN` number); bill → CANCELLED. Paid bill: `refund_mode` CASH/UPI (default: the bill's payment mode), refund = full amount. Credit bill: refund NONE, outstanding − total | `invoice.cancelled`, `credit_note.created` |
| `outstanding_summary(as_of=today)` | Per customer: outstanding, overdue, oldest due date, unpaid bill count; totals | n/a (read only) |
| `recompute_outstanding(customer=None, fix=False)` | The safety check in B.6 | `customer.outstanding_recomputed` (only when something is fixed) |

**Feature 2 hooks filled in here:**
- `parties.services.get_credit_figures`: real figures.
- `catalog.services.update_product`: refuses a **unit change once the product is on any bill** (`UNIT_LOCKED_BY_INVOICES`).

### B.9 Checkout rules

Checks, in order. The first failure answers and nothing is saved.

| Check | Error |
|---|---|
| Cart is OPEN or HELD (already checked out → return its bill) | `CART_CLOSED` (discarded) |
| Cart has at least one item | `CART_EMPTY` |
| Every item is still active and sold on the channel, and its quantity fits the unit | `CART_HAS_UNAVAILABLE_ITEMS` (lists them) |
| Customer is active | `CUSTOMER_INACTIVE` |
| The actor may bill this channel: `sales.counter_bill` (walk-in), `sales.wholesale_invoice` (wholesale) | `PERMISSION_DENIED` |
| Discount ≤ 2 %, or the actor has `sales.discount_above_limit` | `DISCOUNT_ABOVE_LIMIT` |
| Walk-in → `payment_status` must be PAID | `WALK_IN_MUST_PAY` |
| PAID → exactly one `payment_mode`: CASH or UPI | `PAYMENT_MODE_REQUIRED` |
| CASH with `amount_tendered` → it covers the grand total (no part payment) | `NOT_ENOUGH_TENDERED` |
| CREDIT → every `check_credit` warning that needs acknowledging is in `acknowledged_warnings` | `CREDIT_WARNINGS_NOT_ACKNOWLEDGED` (409, lists the warnings to show; **never a refusal**) |

### B.10 Permissions

Existing codes from Feature 1. Three default changes when this feature is built (marked ✏️):

| Code | Allows in this feature | Default roles |
|---|---|---|
| `sales.counter_bill` | Carts and checkout for the **walk-in** customer; today's bills and credit notes | Owner, Manager, Cashier |
| `sales.wholesale_invoice` | Carts and checkout for **wholesale** customers (paid or credit) | Owner, Manager, **Cashier ✏️** (today: off for cashiers) |
| `sales.discount_above_limit` | Discounts above **2 %** | Owner, Manager |
| `payments.record` | **Mark paid** (one or several); see unpaid bills of any date and the outstanding list (needed to mark yesterday's bills paid) | Owner, Manager, Cashier (already the default) |
| `payments.void` | **Undo paid** (PAID → CREDIT correction, with a reason) | Owner, Manager, **Cashier ✏️** (today: off for cashiers) |
| `sales.cancel_invoice` | Cancel a bill with a credit note (paid or credit) | Owner, Manager |
| `sales.view_history` | See **all** bills and credit notes of any date | Owner, Manager |
| `sales.override_credit_limit` | **Removed ✏️**: credit never blocks, so there's nothing to override | n/a |
| `sales.override_price` | Not used in this feature | unchanged |

**Cashiers see:**
- today's bills;
- **any unpaid (credit) bill** of any date, so they can mark it paid;
- **any bill whose payment status was changed today**, so a wrong "paid" can be undone;
- the outstanding list.

Owner and Manager see everything.

### B.11 APIs

All under `/api/v1/sales/`, JWT required, same error format, pagination, filters, Swagger docs and 405 for DELETE/PUT on documents as before. Cart items are drafts, so they *can* be deleted.

#### Carts
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 1 | GET | `carts/` | counter_bill or wholesale_invoice | Open and held carts (filters: `status`, `customer`, `mine`), newest first |
| 2 | POST | `carts/` | counter_bill (walk-in) / wholesale_invoice (wholesale) | Start a cart (no customer = walk-in) |
| 3 | GET | `carts/{id}/` | the cart's channel | The cart with items, live totals (2 decimals), discount %, unavailable items and credit warnings |
| 4 | PATCH | `carts/{id}/` | same | Change customer (re-prices), bill discount, label, note, hold / resume |
| 5 | POST | `carts/{id}/items/` | same | Add a product and quantity (merges); optional line discount |
| 6 | PATCH | `carts/{id}/items/{item_id}/` | same | Change quantity or line discount |
| 7 | DELETE | `carts/{id}/items/{item_id}/` | same | Remove a line |
| 8 | POST | `carts/{id}/clear/` | same | Remove every line |
| 9 | POST | `carts/{id}/discard/` | same | Throw the cart away (no number used) |
| 10 | POST | `carts/{id}/checkout/` | same (+ discount permission above 2 %) | Finalize: `CB…` / `WS…` number, snapshots, payment status, outstanding. Returns the bill |

#### Bills (invoices)
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 11 | GET | `invoices/` | counter_bill (today, unpaid, payment changed today) / view_history (all) | List. Filters: `date_from`, `date_to`, `customer`, `channel`, `payment_status`, `payment_mode`, `status`, `overdue`, `number`; search number/customer; ordering by date/number/total |
| 12 | GET | `invoices/{id}/` | same | One bill with lines, payment details and its credit note (if cancelled) |
| 13 | POST | `invoices/{id}/mark-paid/` | payments.record | CREDIT → PAID, full amount, `payment_mode` CASH/UPI, optional `paid_on` |
| 14 | POST | `invoices/mark-paid/` | payments.record | Mark several unpaid bills of one customer paid at once (`invoice_ids`, `payment_mode`, `paid_on`) |
| 15 | POST | `invoices/{id}/undo-paid/` | payments.void | PAID → CREDIT with a `reason` (correction; wholesale bills only); Owner, Manager, Cashier |
| 16 | POST | `invoices/{id}/cancel/` | sales.cancel_invoice | Cancel the whole bill with a credit note (`reason`; `refund_mode` for paid bills; full amount returned). Returns the credit note |

#### Credit notes
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 17 | GET | `credit-notes/` | counter_bill (today) / view_history (all) | List. Filters: `date_from`, `date_to`, `customer`, `refund_mode`, `invoice_was`; search number / bill number / customer |
| 18 | GET | `credit-notes/{id}/` | same | One credit note with its lines and the cancelled bill |

#### Outstanding balances
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 19 | GET | `outstanding/` | payments.record or view_history | Customers who owe money: outstanding, overdue, oldest due date, unpaid bills; totals at the top. Filters: `overdue_only`; ordering by outstanding / oldest due date |
| 20 | GET | `outstanding/{customer_id}/` | payments.record or view_history | One customer's unpaid bills (oldest first) with totals: the screen used when the customer comes to pay |

#### Numbering
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 21 | GET | `sequences/` | sales.view_history | For `CB`, `WS` and `CN`: current financial year, last number used and next number (e.g. next `WS260000008`) |
| 22 | GET | `sequences/documents/` | sales.view_history | *(Added with the frontend's Bill numbers page.)* The numbers used: bills and credit notes in one list, filtered by `series` (`COUNTER_BILL` / `WHOLESALE_BILL` / `CREDIT_NOTE`), `date_from`, `date_to` and `search` (number or customer), ordered newest first or by number; paged. `summary` gives, per series, how many numbers were used on those dates and the first and last one. Read only |

**22 endpoints in total:** 10 carts, 6 bills, 2 credit notes, 2 outstanding and 2 numbering.

**Existing endpoints that change behaviour** (no new URLs):
- `customers/{id}/credit/` and the `credit_status` filter show real outstanding and overdue figures.
- `customers/{id}/deactivate/` refuses customers who owe money.
- `catalog/products/{id}/` PATCH refuses a unit change once the product has been billed.

**New error codes:** `CART_EMPTY`, `CART_CLOSED`, `CART_HAS_UNAVAILABLE_ITEMS`, `INVALID_QUANTITY`, `DISCOUNT_TOO_LARGE` (more than the line or bill), `DISCOUNT_ABOVE_LIMIT`, `CUSTOMER_INACTIVE`, `WALK_IN_MUST_PAY`, `PAYMENT_MODE_REQUIRED`, `NOT_ENOUGH_TENDERED`, `CREDIT_WARNINGS_NOT_ACKNOWLEDGED`, `INVOICE_CANCELLED`, `ALREADY_PAID`, `NOT_PAID`, `INVALID_PAID_DATE`, `REFUND_MODE_REQUIRED`, `MIXED_CUSTOMERS` (bulk mark paid), `SEQUENCE_EXHAUSTED`, `UNIT_LOCKED_BY_INVOICES`.

### B.12 Audit actions added

`invoice.finalized`, `credit.warnings_acknowledged`, `invoice.payment_status_changed`, `invoice.bulk_marked_paid`, `invoice.cancelled`, `credit_note.created`, `customer.outstanding_recomputed`. Carts aren't audited (drafts); the bill entry records the cart it came from.

### B.13 Tests (same layout: `tests/apps/sales/test_<module>.py`)

1. **Calculations (2 decimals, never rounded):**
   - 2 × ₹15.00 = ₹30.00; 0.347 kg × ₹480.00 = ₹166.56, and the grand total stays ₹166.56;
   - % and ₹ line and bill discounts, capped at the amount;
   - bill-discount shares that add up exactly;
   - change for cash.
2. **Discount limit:** 2.00 % allowed for a cashier, 2.01 % refused; allowed for Owner and Manager; checked again at checkout.
3. **Cart:**
   - walk-in by default;
   - changing the customer re-prices, and refuses items not sold on the new channel;
   - merging lines;
   - quantity rules;
   - hold, resume, clear, discard;
   - unavailable items shown.
4. **Numbering:**
   - `CB260000001`, `CB260000002` … and `WS260000001` … counted separately;
   - credit notes `CN260000001` …;
   - a failed or discarded checkout uses no number;
   - 31 March 2027 → 1 April 2027 restarts at `…270000001`;
   - parallel checkouts (threads, own database file) give unique numbers with no gaps.
5. **Checkout:** every rule in B.9; a cashier can bill a wholesale customer, paid and on credit; retry returns the same bill; snapshots kept after the product or customer changes.
6. **Credit warnings:** the 409 lists the warnings; acknowledged warnings let the bill through and are audited; nothing ever refuses a bill.
7. **Locking:** bills, lines and credit notes can't be changed or deleted through services, models or QuerySets, nor with raw SQL (triggers); only the payment fields and status change, only through their services.
8. **Payment status:**
   - mark paid (one and bulk) by Owner, Manager and Cashier; full amount, one mode;
   - undo paid by Owner, Manager and Cashier; reason required and audited; a cashier can still find and undo a bill they marked paid today;
   - paid date rules;
   - cancelled bills refused;
   - outstanding correct after each change.
9. **Cancellation:**
   - paid bill → credit note with refund = full amount (default mode = the bill's);
   - credit bill → refund NONE and outstanding reduced;
   - cancelling twice refused;
   - the bill number stays.
10. **Outstanding:**
    - sums and overdue (bill Monday, overdue Wednesday);
    - Feature 2's credit status and filters use real figures;
    - `check_outstanding` finds and fixes a wrong cache.
11. **Permissions:** a table-driven test covering every role × all 21 endpoints; cashiers see only today's bills, unpaid bills and bills whose payment changed today.
12. **Swagger:** every new operation documented; `docs/openapi.yaml` up to date.

### B.14 Build order

1. `sales` models + migrations (incl. triggers) → numbering (financial year, sequences, the `CB` / `WS` / `CN` number format).
2. Cart services + calculation → cart API.
3. Checkout (numbering, snapshots, payment status, credit warnings) → bill API.
4. Mark paid (single + bulk), undo paid, cancellation and credit notes.
5. Outstanding (cache, Feature 2 hooks, summary endpoints, check command).
6. Permission default changes in the Feature 1 catalogue; permission matrix; Swagger; README; curl happy flow.

**Done when:**
- a cashier sells 2 Egg Puffs and 0.347 kg of Tea Cake to a walk-in for ₹154.92 cash (change from ₹200.00: ₹45.08) as `CB260000001`;
- a cashier bills a wholesale customer on credit as `WS260000001` after acknowledging an overdue warning;
- a cashier marks yesterday's bills paid by UPI the next day, and outstanding goes to ₹0.00;
- a paid bill is cancelled with `CN260000001` and the full amount is recorded as returned;
- numbers have no gaps and restart in April;
- nobody can change a finalized bill.

### B.15 Open questions

None. Every question is answered:
- numbering resets every financial year;
- credit notes use the same pattern (`CN260000001`);
- cashiers can undo "paid" as well as mark it;
- the earlier answers (`CB`/`WS` format, 2 decimals with no rounding, 2 % cashier discount limit, cashiers bill wholesale customers, cash or UPI for the full amount, full refund when a paid bill is cancelled, no partial returns).

Anything new that comes up while building will be asked before it changes the design.

---

## CUSTOMER ACCOUNT

**Feature 4: wholesale customers' account and purchase history.** Add and list wholesale customers, and for each one see:
- the money they owe;
- every item they have bought, with quantities;
- what they bought on each day, filterable by date.

**Status: built** (revision 3, all questions answered; also recorded in §1). It builds on Feature 2 (customers) and Feature 3 (bills).

*Built as planned, with these small additions:*
- *`history.py` also has `account_outstanding` (the outstanding block, with `as_of`), `period_totals` and `purchase_history` (the purchases endpoint's period, totals and days to page through). The view pages the days and calls `day_details` for one page.*
- *Each day and the period totals also show `cancelled_bills`. Within a day, bills are oldest first and items are sorted by name.*
- *`?date=` can't be combined with `date_from`/`date_to` (400 `INVALID_DATE_RANGE`). An unknown `ordering` is a 400 `VALIDATION_ERROR`.*
- *CSV import: when a row has both numbers and a `map_link`, the numbers are used. The template has a `map_link` column and an example row that uses it.*
- *The account endpoint re-reads the cached outstanding balance, so it always matches the credit warnings.*

### A.1 What you asked for and what already exists

| You asked for | Status | What the system does |
|---|---|---|
| Add a wholesale customer: name, address, phone | **Exists** (Feature 2): `POST /api/v1/customers/` | Name (unique), phone (10 digits, `+91` and spaces removed) and address. The code `C0001 …` is automatic. **Change planned:** the address (the customer's location) becomes **required** for every wholesale customer; today it is optional |
| A map location for each customer | **New** | Two new fields, **latitude** and **longitude** (required for every wholesale customer), entered by pasting a Google Maps link, by typing the coordinates, or by "use my current location" on a phone. Every reply includes a ready **`map_url`** that opens the place in Google Maps (app or browser) |
| List all wholesale customers | **Exists** (Feature 2): `GET /api/v1/customers/` | Wholesale customers only (the walk-in customer is left out), with search by name / phone / code, sorting and paging. `?page_size=200` returns all 30–35 at once for a billing-screen dropdown |
| Detail: outstanding money | **Partly exists**: `customers/{id}/credit/` and `sales/outstanding/{id}/` | **New:** one **account** endpoint that shows outstanding money together with the purchase totals and items |
| Detail: all items purchased till now, with quantities | **New** | Part of the account endpoint: one row per product with the total quantity, number of bills, amount spent, and first and last date bought |
| Date filter | **New** | `date_from` / `date_to` on both new endpoints. Leave them out for "everything till now" |
| For each date, what the customer bought | **New** | A **day-by-day** endpoint: for each date, that day's bills and items, with day totals |

### A.2 Scope

**Included**
1. Make the **text address required** for every wholesale customer:
   - refused without it when creating, editing or importing from CSV;
   - an edit can't empty it.
2. Add a **required map location** (latitude + longitude) for every wholesale customer (A.4, A.5). It is entered as:
   - a pasted Google Maps link;
   - typed coordinates;
   - the phone's current position.

   Every customer reply then includes a ready-to-open `map_url`. This applies to create, edit and CSV import/export. Your database has no wholesale customers yet, so no existing customer lacks either. The built-in walk-in customer is exempt from both.
3. New endpoint **`customers/{id}/account/`**: customer details, outstanding and overdue money (always as of today), purchase totals for the chosen period, and the **items bought** in the period, one row per product.
4. New endpoint **`customers/{id}/purchases/`**: the **day-by-day** history for the chosen period, newest day first, one page of days at a time. Each day has its bills and the items bought that day.
5. Services, serializers, filters, permissions, Swagger docs and tests, following the earlier features' patterns and test layout.

**Not included (later)**
- A printable or downloadable **customer statement** (PDF/CSV). Not needed now, as you decided; it will be done later with printing as a whole.
- Walk-in history (one anonymous customer, so a per-customer history means nothing for walk-ins).
- Charts or comparisons between customers (Reports feature).
- Showing customers on a map, routes or distances (the location is stored, so this can come later).
- Reading **short** share links (`maps.app.goo.gl/…`): they don't contain the coordinates, and opening them would need the internet from the shop PC (A.5).

### A.3 What counts as a purchase

| Rule | Decision |
|---|---|
| Which bills count | The customer's **finalized** bills (`status = FINALIZED`), paid or on credit |
| Cancelled bills | **Not counted** in quantities or amounts (their credit note undid them). In the **day-by-day** history they are still **shown, marked CANCELLED** with the credit note number, so the history matches what happened. The day totals leave them out |
| Which date | The **bill date** (`invoice_date`, shop-local) |
| Quantities | Added up **per product**, in the product's own unit: pieces for PCS products, kg (3 decimals) for KG products. Pieces and kg are never added together |
| Fixed-weight packs | Counted as **packs**, in their own row: e.g. "Plum Cake 500 g: 12 pcs", separate from "Plum Cake: 3.250 kg". **Never mixed** into the weighed product's kg, as you decided |
| Amount per product | Sum of each line's **net amount**: after line discount and the line's share of any bill discount, i.e. what the customer really paid for that product. 2 decimals, never rounded |
| Product names | Grouped by product, so a product renamed later is still one row; the row shows the **current** name and code |
| Outstanding money | Always **as of today**, not limited by the date filter (it's what they owe now). The period totals separately show how much of *that period's* bills is still unpaid |
| Date filter | `date_from` and `date_to` (YYYY-MM-DD, both optional, both inclusive). Leave both out = everything till now. `date_from` after `date_to` → 400 |

### A.4 Data models

**No new tables.** The purchase history is read from Feature 3's bills (`Invoice`, `InvoiceLine`, `CreditNote`).

#### `parties.Customer`: two new fields for the map location
| Field | Type | Notes |
|---|---|---|
| `latitude` | Decimal(9,6), nullable | −90 to 90, 6 decimals (about 10 cm). Required for wholesale customers; empty for the walk-in customer |
| `longitude` | Decimal(9,6), nullable | −180 to 180, 6 decimals. Required together with `latitude` |
| `map_url` | Not stored: worked out in every reply | `https://www.google.com/maps/search/?api=1&query={latitude},{longitude}`: Google's official link format, which opens the Google Maps app on a phone or the website on the PC |

**Database safety checks** (migration):
- latitude and longitude are both set or both empty;
- the values are within range;
- every wholesale customer has both; the walk-in customer has neither.

The migration checks first that no wholesale customer lacks a location. Yours has none, so it applies cleanly; if one did, it would stop and name them.

The **text address** stays the existing `address` field, now required for wholesale customers by the services (and by a database check that it isn't empty).

One index is added so per-customer history stays fast over years of bills:

| Table | Index | Why |
|---|---|---|
| `sales_invoice` | `(customer, invoice_date)` | Day-by-day history and date filters per customer |

The existing index `(customer, payment_status, status)` already serves outstanding. Bill lines are found through their bill; the existing foreign-key indexes are enough at this size (~35 customers, ~100 products).

### A.5 Services (new module `apps/sales/services/history.py`)

All read-only: nothing changes and nothing is audited. The actor's permission is checked by the view.

| Function | Does |
|---|---|
| `purchase_period(date_from, date_to)` | Checks the date filter (both optional; from ≤ to, else 400 `INVALID_DATE_RANGE`) and returns it |
| `customer_account(customer, date_from=None, date_to=None, ordering="-amount")` | Everything the account endpoint shows: customer details; outstanding, overdue, unpaid bills, oldest due date (as of today, from Feature 3's `credit_figures_for`); period totals (number of bills, amount bought, of which paid and of which still unpaid, number of cancelled bills, first and last purchase date); and the **items** list (`items_purchased`) |
| `items_purchased(customer, date_from, date_to, ordering)` | One row per product from the customer's finalized bill lines in the period: product id, code, current name, unit, **total quantity**, number of bills, **amount**, average price per unit, first and last date bought. Sorted by amount (default), quantity, name or last date bought |
| `purchase_days(customer, date_from, date_to)` | The dates (newest first) on which the customer has bills in the period: what the day-by-day endpoint pages through |
| `day_details(customer, dates)` | For each given date: its bills (number, time, total, paid/credit, payment mode, cancelled + credit note number) and the **items bought that day** (per product: quantity and amount, cancelled bills left out), plus day totals (bills, amount, of which paid, of which unpaid) |

Cancelled bills, quantities per unit and net amounts follow A.3 everywhere.

**Map location** (in `apps/parties/services.py`, used by create, edit and CSV import):

| Function | Does |
|---|---|
| `parse_location(latitude=None, longitude=None, map_link=None)` | Returns (latitude, longitude) rounded to 6 decimals. Takes **either** numbers **or** a pasted link/text |
| `map_url(customer)` | The Google Maps link for the reply (null for the walk-in customer) |

Links and text `parse_location` understands:
- a Google Maps address-bar link containing `@12.971599,77.594566`;
- links with `?q=…`, `query=…` or `ll=…`;
- place links with `!3d…!4d…`;
- plain "12.971599, 77.594566" as shown when you long-press a place in Google Maps.

| Rule | Result |
|---|---|
| Missing for a wholesale customer (create, or an edit that clears it) | 400 `VALIDATION_ERROR` on `location` |
| Only one of latitude/longitude | 400 `VALIDATION_ERROR` |
| Out of range, or exactly 0, 0 (a typical "not set" mistake) | 400 `INVALID_LOCATION` |
| A short share link (`maps.app.goo.gl/…`, `goo.gl/maps/…`) or a link without coordinates | 400 `MAP_LINK_NO_COORDINATES`, with how to get them: long-press the place in Google Maps and copy the numbers, or paste the full link from the browser's address bar. The server never opens links: the shop PC may be offline, and it keeps things private |
| Outside India (latitude 6–38, longitude 68–98) | Saved, with the warning `LOCATION_OUTSIDE_INDIA`: usually latitude and longitude typed the wrong way round |
| Location changed | Audited in `customer.updated` (old → new coordinates) like any other field |

**"Use my current location":** the frontend reads the phone's GPS (with the user's permission) and sends the numbers as `latitude`/`longitude`. Nothing special is needed on the server.

### A.6 Permissions

No new permission codes:

| Endpoint | Permission | Default roles |
|---|---|---|
| `POST customers/` (add) | `customers.manage` (exists) | Owner, Manager |
| `GET customers/` (list) | `customers.view` (exists) | Owner, Manager, Cashier |
| `GET customers/{id}/account/` (new) | `customers.view` **and** `sales.view_history` (exists) | **Owner, Manager** |
| `GET customers/{id}/purchases/` (new) | `customers.view` **and** `sales.view_history` (exists) | **Owner, Manager** |

**Only the Owner and Manager see a customer's full purchase history and amounts**, as you decided. This reuses `sales.view_history` ("see bills from before today"), which only they have by default, so no new permission code is needed. If the Owner ever switches it on for cashiers on the roles screen, cashiers also see the history.

Cashiers keep what they need at the counter:
- the customer list and details;
- the outstanding list and one customer's **unpaid** bills (Feature 3), so they can mark bills paid.

The walk-in customer has no account: both new endpoints answer `409 WALK_IN_CUSTOMER` for it.

### A.7 APIs

All under `/api/v1/`.

#### Existing (Feature 2): now with a required text address and map location
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 1 | POST | `customers/` | customers.manage | **Add** a wholesale customer: `name`, `phone`, `address` (text), and the map location: `latitude` + `longitude` **or** `map_link` (all required), plus optional contact person, alt phone, notes, credit limit. Replies with the customer, its code and `map_url` |
| 2 | GET | `customers/` | customers.view | **List** wholesale customers (each row now with `address`, `latitude`, `longitude`, `map_url`): search, filters, sorting, paging |

These existing endpoints also change (no new URLs):
- `GET customers/{id}/` returns `latitude`, `longitude` and `map_url`.
- `PATCH customers/{id}/` accepts a new location (`latitude` + `longitude` or `map_link`) but can't clear the address or the location.
- CSV import and export have the columns `latitude`, `longitude` (required for new customers) and an optional `map_link` (used when the numbers are blank).

#### New
| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 3 | GET | `customers/{id}/account/` | customers.view + sales.view_history (Owner, Manager) | **Customer detail with money and items.** Query: `date_from`, `date_to` (optional), `ordering` for items (`-amount` default, `-quantity`, `name`, `-last_bought`) |
| 4 | GET | `customers/{id}/purchases/` | customers.view + sales.view_history (Owner, Manager) | **Day-by-day purchases.** Query: `date_from`, `date_to` (optional); `?date=YYYY-MM-DD` for a single day; `page`, `page_size` (days per page, default 31, max 366). Newest day first |

**What `account/` returns** (one object):

| Part | Fields |
|---|---|
| `customer` | id, code, name, phone, alt_phone, address, latitude, longitude, map_url, contact_person, is_active, credit_limit, credit_hold |
| `outstanding` (as of today) | outstanding, overdue, unpaid_bills, overdue_bills, oldest_due_date, credit_status (Feature 2's status word) |
| `period` | date_from, date_to (null = not limited), first_purchase, last_purchase |
| `totals` (period) | bills, amount, paid_amount, unpaid_amount, cancelled_bills |
| `items` (period) | for each product: product_id, code, name, unit (code, symbol), quantity, bills, amount, average_price, first_bought, last_bought |

**What `purchases/` returns** (one page of days):

| Part | Fields |
|---|---|
| paging | count (number of days with bills in the period), next, previous |
| `period` and `totals` | as in `account/`, for the whole filtered period (not just this page) |
| `results`: one entry per day | date, bills_count, amount, paid_amount, unpaid_amount |
| each day's `bills` | id, number, time, grand_total, payment_status, payment_mode, status (FINALIZED / CANCELLED), credit_note (number or null) |
| each day's `items` | product_id, code, name, unit, quantity, amount (cancelled bills left out) |

**New error codes:**
- `INVALID_DATE_RANGE` (400): `date_from` is after `date_to`, or a date can't be read.
- `INVALID_LOCATION` (400): coordinates out of range or 0, 0.
- `MAP_LINK_NO_COORDINATES` (400): a short or coordinate-less link.
- `WALK_IN_CUSTOMER` (409): asked for the walk-in customer's account. The code already exists.

**New warning:** `LOCATION_OUTSIDE_INDIA`.

`ADDRESS_REQUIRED` isn't a new code: a missing address is a normal `VALIDATION_ERROR` on the `address` field (create, edit, CSV import). `PATCH customers/{id}/` (existing) also refuses to empty the address.

### A.8 Tests (same layout: `tests/apps/sales/services/test_history.py`, `tests/apps/sales/test_views.py`, …)

1. **Add:**
   - a wholesale customer without an address **or** without a map location is refused: create, edit (clearing it) and CSV import;
   - the walk-in customer is exempt from both.
2. **Map location:**
   - each supported link form and plain coordinates give the right latitude/longitude;
   - short `maps.app.goo.gl` links give `MAP_LINK_NO_COORDINATES`;
   - only one of latitude/longitude, out of range, or 0, 0 are refused;
   - outside India → warning;
   - rounding to 6 decimals;
   - `map_url` format;
   - the database refuses a wholesale customer without a location even bypassing the services;
   - changes are audited;
   - CSV import with numbers or with `map_link`.
3. **Items:**
   - quantities add up per product across bills (2 + 3 Egg Puffs = 5 pcs; 0.347 + 1.5 kg Tea Cake = 1.847 kg);
   - packs are in their own row;
   - amounts are net of line and bill discounts and add up exactly to the bill totals;
   - a renamed product stays one row;
   - ordering works.
4. **Cancelled bills:** left out of items and totals; shown (marked) in the day list with the credit note number.
5. **Date filter:**
   - from/to inclusive, one day, open-ended on either side;
   - from after to → 400;
   - outstanding is **not** filtered (bill from last month still owed shows in outstanding even when filtering this week).
6. **Day-by-day:**
   - newest first;
   - days without bills don't appear;
   - two bills on one day are grouped;
   - day totals split paid/unpaid;
   - paging over many days, with totals for the whole period on every page.
7. **Outstanding:** matches Feature 3's figures after checkout, mark paid, undo paid and cancellation.
8. **Permissions and walk-in:**
   - Owner and Manager can open both new endpoints;
   - **Cashier and Employee get 403** (`required: sales.view_history`);
   - a cashier can still list customers and see unpaid bills;
   - the walk-in customer → 409; unknown id → 404.
9. **Swagger:** the new operations are documented; `docs/openapi.yaml` up to date.

**Done when:** Hotel Sagar is added with its text address and map location (its `map_url` opens the shop in Google Maps), and for Hotel Sagar the Owner can see "owes ₹1,080.00 (₹120.00 overdue)", the list "Egg Puff 250 pcs, Tea Cake 18.500 kg …" for any chosen dates, and day by day which bills and items were bought, with cancelled bills marked.

### A.9 Open questions

None. Every question is answered:
- a required text address **and** a required map location;
- purchase history and amounts for Owner and Manager only;
- packs never mixed with kg;
- no printable statement for now.

---

## REPORTS (first part: the dashboard)

**Status: built.** The frontend's Home page (FRONTEND_PLAN.md page 4) needed two figures that no endpoint gave: today's sales and money, and sales per day. These are the first pieces of §12's Reports; the rest of the Reports feature (top sellers, profit, ageing, CSV) will be planned separately.

**App:** `apps/reports`: read-only, no models, no new permission codes, nothing audited.

| Endpoint | Permission | What it returns |
|---|---|---|
| `GET reports/today/` | `reports.today` (Owner, Manager, Cashier) | date; sales_total, bills; counter / wholesale {total, bills}; paid {cash, upi}; credit_given {total, bills}; received {cash, upi, total}; collected {cash, upi, total, bills}; refunds {cash, upi, total, cancelled_bills}; drawer {cash, upi}; by_hour [{hour, total, bills}] |
| `GET reports/sales-by-day/` | `reports.sales` (Owner, Manager) | date_from, date_to, total, bills, days [{date, total, bills}] |

**Definitions** (shop-local dates; 2 decimals, never rounded):
- **Sales** = FINALIZED bills with that bill date. Cancelled bills are left out.
- **paid / credit_given** = those sales split by their *current* payment status. A credit bill paid later moves to "paid".
- **Received** = bills marked PAID with `paid_on` = the day, whatever their bill date and even if cancelled afterwards: the money did come in.
- **Collected** = the part of received for bills from earlier days.
- **Refunds** = credit notes of the day by refund mode.
- **Drawer** = received − refunds, per mode: what the cash drawer and the UPI account should show for the day.
- **By hour** = sales per shop-local hour of checkout. Every hour from the first sale to the last is listed, and for today up to the current hour.
- **Sales by day:**
  - both dates optional (default: the last 7 days up to today);
  - every day listed, empty days as 0;
  - at most 366 days;
  - `INVALID_DATE_RANGE` for unreadable or reversed dates.

**Tests:** `tests/apps/reports/`. They cover:
- a full day with cash, UPI and credit bills, a collection, and a cancellation with refund (drawer exact);
- undo-paid taking the money back out;
- empty days;
- ranges and their errors;
- permissions for all four roles.


---

## DELIVERIES

**Feature 5: the shop's location, deliveries of wholesale bills and live tracking on a map.** Planned in its own file: [`DELIVERY_PLAN.md`](DELIVERY_PLAN.md) (revision 3: Part A backend, all questions answered; Part B frontend). **Status:** plan only.
