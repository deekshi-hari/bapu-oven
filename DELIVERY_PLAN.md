# Deliveries and live tracking: Plan

**Feature 5.** Put the bakery's own location on the map, send wholesale bills out with delivery boys, follow every delivery live on a map, and record when each customer received their goods and paid.

**Status:** plan only (revision 3). **Part A (backend): all questions answered.** **Part B (frontend): one small question left (B.13).** Nothing is built yet.

**Builds on:**
- Feature 1: logins, roles, permission codes, audit log;
- Feature 2: wholesale customers, each with a required map location;
- Feature 3: wholesale bills (`WS…`), paid or on credit, "mark paid" and "cancel with a credit note";
- the map plan in `FRONTEND_PLAN.md` §10 (the shop's own map tiles, no Google map service);
- the private HTTPS connection for phones in `FRONTEND_PLAN.md` §11, item 3 (Tailscale).

### Your answers
- **Only wholesale bills** are delivered. No other kind of delivery.
- A bill is first put **"delivery in progress"** (given to a delivery boy); only then can the delivery boy **start** the delivery.
- Every delivery boy has **his own phone** and **logs in** with his own account. The **web app stays open with the map** while he delivers.
- Customers **can pay the delivery boy**:
  - he marks **"cash received"**;
  - when he gives the cash to the **cashier, owner or manager**, *they* mark the bill **paid**, which closes it.
- At most **15 delivery boys**.
- Tracking **every 15 seconds** is fine.
- The **Owner, Manager and Cashier** give bills to delivery boys and see the live map (revision 3; this replaces the earlier "only Owner and Manager").
- A **failed delivery** is not sent again: the **Manager cancels the bill**, and it stays a cancelled bill.
- **No messages** to customers for now. **No vehicle numbers.**
- **Proof of delivery:** the optional name of who received it. No photos or signatures for now.
- GPS tracks are **deleted after 60 days**.
- "Arrived" at **150 m**; the "far from the customer" warning at **300 m**.
- A customer who pays by **UPI** to the shop: the delivery boy does nothing special, and the **cashier marks the bill paid** as today.

---

# Part A: Backend

---

## 0. What you asked for, and what the system does

| You asked for | What the system does |
|---|---|
| Put our bakery's location | A **shop profile** (one row): shop name, address, phone and **map location**, set by the Owner the same three ways as a customer (phone GPS at the shop, pasted Google Maps link, typed numbers). Every delivery trip starts there, and maps are centred on it |
| Delivery only for wholesale bills | Only finalized **wholesale** bills (`WS…`) can be given a delivery. Counter bills never show delivery options |
| "Delivery in progress" for bills, then the delivery boy starts | The Owner, Manager or Cashier gives bills to a delivery boy: each becomes **Delivery in progress** (assigned to him). He sees them on his phone's map and presses **Start delivery**. All his in-progress bills are then **Out for delivery** and his phone is tracked |
| Delivery boys log in, phone with the web app open on the map | A new **Delivery** role. His page is a **map**: the shop, his customers as pins, and where he is now. While it's open it sends his position every 15 s |
| Track our deliveries on a map | A **live map for the Owner, Manager and Cashier**: every delivery boy on the road (up to 15), the route each has travelled, and each customer's pin coloured by status. It updates every ~10 s. Any past trip can be replayed |
| Customer pays the delivery boy; he marks cash received | On a delivered credit bill he presses **Cash received**. The time and place are saved. **The bill is not paid yet**: the money is still in his pocket |
| He gives the cash to cashier/owner/manager, who marks it paid and closes it | A **"Cash from delivery boys"** screen lists, per delivery boy, the bills he has collected cash for. The person taking the money ticks them and presses **Received ₹2,340.00**. Each bill is **marked paid (Cash)** through the normal mark-paid rules and is closed |
| Customer pays by UPI | Nothing special on the delivery boy's phone: the **cashier marks the bill paid (UPI)** as today. (While a delivery boy has marked **cash received** on a bill, the normal Mark paid is refused for it, so one bill can't be paid twice) |
| Manager cancels a failed delivery's bill | A failed delivery goes to a **Failed deliveries** list. It is **never** put on another trip. The Owner or Manager **cancels the bill** (the normal credit note, with the failure reason filled in), and it stays cancelled. To deliver it after all, a new bill is made ("Bill again") |

---

## 1. How it works in a day (the story)

1. **Morning:** wholesale orders are billed as today (`WS…` bills, paid or on credit).
2. **Give out the deliveries:** the Manager (or the Cashier) opens *Deliveries* and sees the bills **waiting for delivery**, grouped by customer, on a list and a map. He ticks Hotel Sagar's and five other customers' bills and gives them to **Suresh**. Those bills are now **Delivery in progress**.
3. **Suresh's phone:** he is signed in, and his page shows a map with the shop and six customer pins, with the bills and amounts for each. He presses **Start delivery**. His bills are **Out for delivery**, and his position is sent every 15 s.
4. **On the road:**
   - the live map (Owner, Manager, Cashier) shows Suresh's dot moving and the line he has travelled, next to the other delivery boys;
   - when Suresh comes within 150 m of a customer, that pin shows **Arrived 9:42**.
5. **At each customer**, for that customer's bills, Suresh presses:
   - **Delivered**, optionally with who received it. The time and place are saved, with a warning if he is far from the customer's saved pin;
   - **Cash received**, if the bill is on credit and the customer pays him now (full amount). Time and place are saved;
   - **Could not deliver**, with a reason: shop closed, refused, not reachable, other.
6. **End:** back at the shop he presses **End delivery**. Tracking stops, and the trip is saved with its distance and time.
7. **Cash:** he gives ₹2,340 to the cashier. She opens *Cash from delivery boys → Suresh*, sees the three bills (₹2,340.00 in all), and presses **Received**. The three bills are **paid (Cash)**, closed, and counted in today's cash.
8. **Failed ones:** the Manager sees *Failed deliveries: 1 (Annapoorna Mess, shop closed)* and **cancels** that bill with its credit note.

---

## 2. A bill's delivery, step by step

A wholesale bill's delivery has one of these statuses (kept in the new `deliveries` app; the bill itself is never changed, see section 6):

```
                      ┌─ (taken back) ─┐
                      ▼                │
 WAITING ──give to a delivery boy──► IN_PROGRESS ──he presses Start──► OUT
 (no delivery yet)                     "Delivery in progress"          "Out for delivery"
                                                                        │
                        ┌───────────────────────────────┬──────────────┤
                        ▼                               ▼              ▼
                    DELIVERED                         FAILED       (trip ended without
                        │                               │           trying it: back to
           (credit) Cash received                       │           IN_PROGRESS for his
                        │                               │           next start)
          handed over ► bill marked PAID         Owner/Manager
                                                 cancels the bill ► CANCELLED
```

| Status | Meaning | Who moves it on |
|---|---|---|
| **Waiting** | A finalized wholesale bill with no delivery yet (not a stored row: simply "no delivery") | Owner/Manager/Cashier gives it to a delivery boy |
| **Delivery in progress** (`IN_PROGRESS`) | Given to a delivery boy, not on the road yet | He starts; or the Owner/Manager/Cashier takes it back (→ Waiting) or gives it to someone else |
| **Out for delivery** (`OUT`) | On his current trip | He marks Delivered or Could not deliver |
| **Delivered** (`DELIVERED`) | Customer has the goods | — (cash, if any, follows: section 8.4) |
| **Failed** (`FAILED`) | Could not deliver. **Never sent again** | Owner/Manager cancels the bill |
| **Cancelled** (`CANCELLED`) | The bill was cancelled (after a failure, or for another reason before delivery) | — |

**Cash on a delivered credit bill:** `—` → **Cash received** (by the delivery boy) → **Handed over** (bill marked paid by the cashier/owner/manager).

A bill that was **already paid** at the counter can be delivered too. His screen then shows "Paid, nothing to collect".

---

## 3. Scope

**Included**
1. **Shop profile** with the shop's map location (section 6.1).
2. A new **Delivery** role and three permission codes (section 7).
3. **Bill deliveries:** give bills to delivery boys, take them back, start, delivered / could not deliver, end.
4. **Trips and live tracking:**
   - positions every 15 s from Start to End;
   - the live board for the live map;
   - replay of any trip;
   - automatic "arrived".
5. **Cash at the door** marked by the delivery boy, and the **hand-over** that marks bills paid.
6. **Failed deliveries** list; cancelling uses the existing cancel-with-credit-note.
7. Old GPS tracks **deleted automatically after 60 days**; the delivery records stay.
8. Services, permissions, audit entries, Swagger docs and tests, following the earlier features.

**Not included**
- Counter (walk-in) deliveries: not needed, as you said.
- Messages to customers: not needed now.
- Vehicle numbers: not needed.
- **Route optimisation and arrival-time estimates:** these would need a routing engine with road data on the shop PC. The delivery boy's map can sort his customers "nearest first" from where he is now (straight-line distance).
- Photos or signatures as proof of delivery: not needed now, as you said.
- Re-sending a failed delivery: a failed bill is cancelled, as you decided.

---

## 4. Phones and GPS (what to expect)

The delivery page is a **web page** in the phone's browser. A web page gets GPS readings **only while it is open on screen**. You said the app will stay open with the map, which is exactly what's needed. To help:
- the page asks the phone to **keep the screen on** while a trip is Out;
- positions are **kept on the phone** if the signal drops, and sent when it comes back;
- each **Delivered / Could not deliver / Cash received** press records the exact place and time, even after a gap.

If he locks the phone or switches to another app, positions pause. The live map shows "last seen 3 min ago" and carries on when he comes back. If that becomes a problem, a small **Android app** can track with the screen off. It would use the same backend API unchanged, so it can be decided later.

**Also needed on each delivery phone:**
- the **Tailscale** app, for the private HTTPS address, because browsers allow GPS only over HTTPS;
- mobile data: about 1 MB per hour;
- a charger in the vehicle, as GPS with the screen on uses battery.

---

## 5. Key decisions

| Topic | Decision | Why |
|---|---|---|
| Which bills | Finalized **wholesale** bills only, **paid or on credit**, not cancelled, and with no delivery yet | Your answer. Credit bills are normal (due the next day) |
| Where the delivery status lives | In the new `deliveries` app (one **`BillDelivery`** row per bill), **not** on the bill | Finalized bills are locked in the database (Feature 3). The delivery is a separate record about the bill |
| One delivery per bill | A bill has **at most one** delivery, ever. A failed one is cancelled, never retried | Your answer: a failed bill stays cancelled |
| Grouping | On maps and screens, one **stop** per customer; all that customer's bills on the trip are shown together, and can be marked together | He visits each shop once |
| Order of customers | Not planned in advance. The delivery boy's map sorts his customers **nearest first from where he is** (straight line), and he decides | Simple, and he knows the roads |
| Starting | **Start delivery** takes **all his "in progress" bills** onto a new **trip**. Bills given to him **while he is out** join that trip straight away | Matches "when it is in progress the delivery boys can start" |
| One trip at a time | A delivery boy has **at most one trip Out** | Keeps "where is he" unambiguous |
| Ending a trip | **End delivery** asks about any bills he didn't try: they go **back to "Delivery in progress"** for his next Start. That isn't a failure: he didn't get there | A failure means he tried. Untried bills shouldn't be cancelled |
| Tracking | Every **15 s** while a trip is Out, sent in small batches; points kept on the phone if offline | Your answer; light enough for 15 phones |
| Live map updates | The map asks the server every **10 s** for what's new (polling) | 15 phones and 1–2 viewers are easily handled; no extra server program needed |
| Arrived | Automatic when a position comes within **150 m** of the customer's pin | Progress without a button press |
| Delivered far from the customer | Allowed, warning `FAR_FROM_CUSTOMER` beyond **300 m** | As with credit: the system warns, people decide (a pin may be slightly off) |
| Paid by UPI at the door | Nothing on the delivery boy's phone. The **cashier checks the UPI and marks the bill paid** as today | Your answer |
| Cash at the door | **Delivered credit bills only**, full amount, **cash**. Marking it **doesn't pay the bill**; it records that the delivery boy holds the money. He (or the Owner, Manager or Cashier) can undo it before the hand-over, with a reason | Your answer: the bill is paid when the shop gets the cash |
| Hand-over | Someone with `payments.record` (cashier, owner, manager) receives a delivery boy's cash. They tick the bills (all by default), confirm the **total matches**, and the bills are marked **paid, Cash, paid on today** through Feature 3's mark-paid rules. All or nothing | Your answer. Today's cash drawer then includes the money on the day it reaches the shop |
| Customer's balance before the hand-over | The bill is still **on credit** until the hand-over, so the customer still shows it as owed. Pages show **"₹1,080.00 collected by Suresh, not handed over yet"** next to it | The money isn't in the shop yet; the note prevents confusion. Hand-over the same day keeps it short |
| One bill, one payment | While a delivery boy holds cash for a bill (cash received, not handed over), the normal **Mark paid** for it is refused (`CASH_WITH_RIDER`): take the cash with the hand-over, or undo "cash received" first | A bill can't be paid twice (UPI at the counter **and** cash to the delivery boy) |
| Failed deliveries | Listed for the Owner, Manager and Cashier. Cancelling uses the existing **cancel bill** (`sales.cancel_invoice`, Owner and Manager), with the failure reason filled in. A **paid** bill is refunded in full, as always | Your answer |
| Cancelling a bill before delivery | Allowed as today. Its delivery becomes **Cancelled** and it disappears from the delivery boy's map (a warning if he was already out) | A cancelled bill mustn't be delivered |
| Privacy | Positions only between **Start and End**; only the Owner, Manager and Cashier see them; tracks deleted after **60 days** | Clear purpose and limit (see section 14) |
| Shop location | A small **shop profile** row (name, address, phone, location), edited by the Owner (`settings.manage`) | The rest of the planned BusinessProfile (logo, bill footer …) comes with printing |

---

## 6. Data model

### 6.1 Shop profile (`core.ShopProfile`, exactly one row)

| Field | Type | Notes |
|---|---|---|
| `name` | Char(120) | "Bapu's Oven". It moves here from the frontend's `src/config/shop.ts` |
| `address` | Text | |
| `phone` | Char(15) | Normalised like customers' phones |
| `latitude`, `longitude` | Decimal(9,6) | **Needed before any delivery can start** (`SHOP_LOCATION_MISSING`). Set the same ways as a customer's location (`parse_location`) |
| `updated_by`, `updated_at` | | Audit `shop.updated` with old → new |

Created by a migration. It can never be deleted.

### 6.2 New app `deliveries`

**`BillDelivery`**: the delivery of one bill (at most one per bill).

| Field | Type | Notes |
|---|---|---|
| `invoice` | OneToOne Invoice | A finalized **wholesale** bill |
| `customer` | FK Customer | The bill's customer (for grouping) |
| `customer_name`, `customer_address`, `customer_phone`, `latitude`, `longitude` | copied | Copied when the bill is given out: where the goods were meant to go that day |
| `rider` | FK User | The delivery boy |
| `status` | `IN_PROGRESS`, `OUT`, `DELIVERED`, `FAILED`, `CANCELLED` | Section 2 |
| `assigned_by`, `assigned_at` | | Who gave it out, when |
| `trip` | FK DeliveryTrip, null | Set at Start (or when given to someone already out) |
| `arrived_at` | DateTime, null | Automatic (150 m) |
| `done_at` | DateTime, null | Delivered / could not deliver |
| `done_latitude`, `done_longitude`, `done_accuracy_m` | | The phone's position at that press |
| `distance_from_customer_m` | Integer, null | From that position to the customer's pin |
| `received_by` | Char(80), optional | Who took the goods |
| `failure_reason` | `CLOSED`, `REFUSED`, `NOT_REACHABLE`, `OTHER` | Required when Failed |
| `note` | Char(200), optional | |
| `cash_collected_at` | DateTime, null | **Cash received** by the delivery boy |
| `cash_latitude`, `cash_longitude` | | Where |
| `cash_amount` | Decimal | The bill's total (full amount only) |
| `cash_handed_over_at`, `cash_received_by` (FK User) | | The hand-over; the bill is marked paid at the same moment |

Rules kept by the service and by database constraints:
- one row per bill;
- `failure_reason` only when Failed;
- cash fields only on a Delivered bill that was on credit;
- a hand-over only after cash received.

**`DeliveryTrip`**: one delivery boy's time on the road, from Start to End.

| Field | Type | Notes |
|---|---|---|
| `number` | Char, unique | `DT2611220003`: DT + yymmdd + 4 digits per day, for screens and the audit log |
| `rider` | FK User | |
| `status` | `OUT`, `COMPLETED` | |
| `started_at`, `ended_at` | DateTime | |
| `start_latitude`, `start_longitude` | Decimal | The shop's location copied at Start |
| `distance_m` | Integer | From the accepted positions; updated while Out, final at End |

**`LocationPoint`**: the track of a trip.

| Field | Type | Notes |
|---|---|---|
| `trip` | FK DeliveryTrip | Index (`trip`, `recorded_at`) |
| `latitude`, `longitude` | Decimal(9,6) | |
| `accuracy_m` | Integer | |
| `speed_mps`, `heading` | Decimal, null | If the phone gives them |
| `recorded_at` | DateTime | **The phone's** time of the reading |
| `received_at` | DateTime | The server's time |
| `client_id` | UUID | Made by the phone. Unique per trip, so a batch sent twice is saved once |
| `ignored` | Boolean | Unusable readings (accuracy worse than 300 m, or a jump implying over 150 km/h): kept, but not drawn or counted in the distance |

**Size:** 15 delivery boys × 4 hours × 240 points an hour is about **14,400 rows a day**. With 60-day deletion that's about 860,000 rows at most. SQLite handles this with the index above. The track data adds roughly 40–70 MB to the database (and to each backup).

**Settings** (`config/settings/base.py`, overridable in `.env`):
- `DELIVERY_POINT_SECONDS = 15`
- `DELIVERY_ARRIVAL_RADIUS_M = 150`
- `DELIVERY_FAR_WARNING_M = 300`
- `DELIVERY_STALE_SECONDS = 120`
- `DELIVERY_TRACK_KEEP_DAYS = 60`
- `DELIVERY_MAX_BATCH = 200`

---

## 7. Roles and permissions

**New role `DELIVERY` ("Delivery")** for delivery boys, each with his own login. As with other roles, the Owner can adjust its switches. New users still start as Employee.

**New permission group "Deliveries":**

| Code | Meaning | Owner | Manager | Cashier | Employee | Delivery |
|---|---|:-:|:-:|:-:|:-:|:-:|
| `deliveries.view` | The **live map**, every delivery and trip, replays | ✅ | ✅ | ✅ | ❌ | ❌ |
| `deliveries.manage` | Give bills to delivery boys, take them back or move them, see failed deliveries | ✅ | ✅ | ✅ | ❌ | ❌ |
| `deliveries.ride` | Be given bills; start and end **own** trips; send positions; mark **own** bills delivered / could not deliver / cash received | ⚙️ | ⚙️ | ❌ | ❌ | ✅ |

✅ on by default · ❌ off by default · ⚙️ off by default, switchable by the Owner.

**Existing codes, used unchanged:**
- **Hand-over** (marking the bills paid): `payments.record`, which Cashier, Owner and Manager already have.
- **Cancelling a failed bill:** `sales.cancel_invoice` (Owner, Manager). The Cashier sees the failed list but can't cancel.
- **UPI payments:** the normal Mark paid, `payments.record` (Cashier, Owner, Manager).
- **The shop profile:** `settings.manage` (Owner). Anyone signed in can **read** the shop's name and location.

The **Delivery** role gets **only** `deliveries.ride`. He sees his own bills' customers (name, address, phone, pin) and amounts: what he needs at the door. He sees no other customers, no reports and no prices list.

The catalogue (`apps/accounts/permissions_catalog.py`), the role list, the frontend's `permissions.ts` and the permission-matrix test all get the new role and codes.

---

## 8. Services (business rules)

In `apps/deliveries/services/`, each change inside a transaction, following the earlier features. The audit entry is given with each.

### 8.1 Shop profile (`apps/core/services.py`)
- `get_shop_profile()`
- `update_shop_profile(actor, *, name, address, phone, latitude/longitude or map_link)`:
  - needs `settings.manage`;
  - the location rules are the customers' (including the `LOCATION_OUTSIDE_INDIA` warning);
  - audit `shop.updated`.

### 8.2 Giving out deliveries (`assigning.py`), `deliveries.manage` (Owner, Manager, Cashier)
- `waiting_bills()`: finalized wholesale bills with no delivery, oldest first, grouped by customer, with each customer's pin and straight-line distance from the shop.
- `assign(actor, *, rider, invoice_ids)`:
  - every bill must be waiting (`BILL_NOT_DELIVERABLE`, listing the problem bills: counter bill, cancelled, already has a delivery);
  - the rider must be active and have `deliveries.ride` (`RIDER_NOT_ALLOWED`);
  - copies the customer's details and pin;
  - status **IN_PROGRESS**, or **OUT** on his current trip if he is out;
  - audit `delivery.assigned`.
- `reassign(actor, *, invoice_ids, rider)`: IN_PROGRESS only; audit `delivery.reassigned`.
- `take_back(actor, *, invoice_ids)`:
  - IN_PROGRESS only;
  - the row is removed, so the bill is **waiting** again (a bill that never left the shop has no delivery history worth keeping; the audit entry keeps the record);
  - audit `delivery.taken_back`.
- `failed_deliveries()`: bills FAILED and not yet cancelled. The Owner or Manager cancels them; the Cashier sees the list.

### 8.3 On the road (`riding.py`): own bills and trips only
- `start(rider)`:
  - refused if he is already out (`RIDER_ALREADY_OUT`), has nothing in progress (`NOTHING_TO_DELIVER`), or the shop has no location (`SHOP_LOCATION_MISSING`);
  - makes a trip, puts all his IN_PROGRESS bills on it (→ OUT), copies the shop's location;
  - audit `delivery.trip_started`.
- `record_points(rider, trip, points)`:
  - the trip must be OUT (`TRIP_NOT_OUT`), so **no tracking outside a trip**;
  - at most `DELIVERY_MAX_BATCH` points;
  - duplicates (same `client_id`) are skipped;
  - points older than 24 h, or more than 2 min in the future, are refused;
  - unusable readings are marked `ignored`;
  - sets `arrived_at` on OUT bills within 150 m;
  - updates the distance;
  - returns the counts, any new arrivals and the interval to use;
  - **not audited** (too many; the track is the record).
- `deliver(rider, *, invoice_ids, latitude, longitude, accuracy_m, received_by="", note="")`:
  - the bills must be OUT on his trip (`NOT_YOUR_DELIVERY`, `DELIVERY_DONE`);
  - → DELIVERED with the position and distance to the customer;
  - warning `FAR_FROM_CUSTOMER` beyond 300 m;
  - audit `delivery.delivered`.
- `fail(rider, *, invoice_ids, reason, note="", latitude, longitude, accuracy_m)`:
  - → FAILED;
  - the bill stays as it is until the Owner/Manager cancels it;
  - audit `delivery.failed`.
- `cash_received(rider, *, invoice_ids, latitude, longitude)`:
  - the bills must be **DELIVERED on his trip, on credit, not cancelled, not already collected** (`CASH_NOT_DUE`, with why);
  - records the time, place and amount (the bill's total). **The bill stays on credit**;
  - audit `delivery.cash_received`.
- `undo_cash_received(actor, *, invoice_ids, reason)`:
  - the delivery boy (own bills) or someone with `deliveries.manage` (Owner, Manager, Cashier);
  - before the hand-over only (`ALREADY_HANDED_OVER`);
  - reason 3–200 characters;
  - audit `delivery.cash_received_undone`.
- `end(rider, trip, *, untried="back")`:
  - OUT → COMPLETED;
  - if any bills are still OUT, `untried` must be given. `"back"` returns them to IN_PROGRESS for his next Start; otherwise `UNTRIED_BILLS`, listing them, so the phone can ask;
  - final distance;
  - audit `delivery.trip_ended`.

### 8.4 Cash hand-over (`cash.py`), `payments.record`
- `cash_with_riders()`: per delivery boy, the bills with cash received and not handed over: customer, bill, amount, when collected; with totals.
- `receive_cash(actor, *, rider, invoice_ids, amount)`:
  - the bills must be this rider's, collected and not handed over;
  - `amount` must equal their total (`CASH_MISMATCH`, showing both; a shortfall is a conversation, not a button);
  - **all or nothing:** each bill is marked **paid, Cash, paid on today** through Feature 3's shared `_mark_one_paid`. Outstanding, the audit entry `invoice.payment_status_changed` and today's cash all work as at the counter;
  - a bill someone already marked paid or cancelled in the meantime stops the whole hand-over, with a message naming it;
  - records `cash_handed_over_at` and `cash_received_by`;
  - audit `delivery.cash_handed_over` (rider, bills, total).

### 8.5 Reading (`selectors.py`)
- `live_board(since=None)`: for the live map (Owner, Manager, Cashier), every trip OUT, each with:
  - the delivery boy;
  - his last accepted position and its age ("stale" after 2 min);
  - the new points since `since`;
  - his bills grouped into stops, with status and arrival;
  - the shop's location.
  Also the delivery boys with bills in progress who haven't started yet.
- `my_deliveries(rider)`: what his phone shows: his in-progress or out bills grouped by customer (name, address, phone, pin, bills, amounts, paid or credit, cash received), his current trip, and the shop's location.
- `trip_detail(trip)`, `trip_track(trip, since=None)`: for replays.
- `deliveries(filters)`: by status, rider, date, customer.
- Who sees what:
  - `deliveries.view`: everything;
  - `deliveries.manage`: deliveries and failed ones, but **not** tracks or the live board;
  - a delivery boy: only his own.

### 8.6 Changes to existing features
- **Cancel a bill (Feature 3):**
  - the bill's delivery becomes **CANCELLED** in the same transaction;
  - if it was OUT, the reply carries the warning `ON_DELIVERY`;
  - if cash was received and not handed over, cancelling is refused (`CASH_WITH_RIDER`): first take the cash (hand-over) or undo the collection.
- **Mark paid (Feature 3), single and bulk:** refused for a bill whose cash is with a delivery boy (`CASH_WITH_RIDER`, naming him). UPI payments at the door are simply marked paid by the cashier, as today.
- **Bill details** (`sales/invoices/{id}/`) gain a `delivery` block: status, delivery boy, given out, delivered / failed at, received by, cash received and handed over.
- **The bill list** (`sales/invoices/`) gains a `delivery_status` filter and a field in each row.
- **Outstanding** (`sales/outstanding/…`): each unpaid bill gains `cash_with_rider` (amount and name), so the collect page can say "collected by Suresh".
- **Today's figures** (`reports/today/`): a new `with_delivery_staff` figure, the cash delivery boys are holding (information only). The drawer is unchanged, because those bills aren't paid until the hand-over.

### 8.7 Housekeeping
- Management command `purge_delivery_tracks`: deletes track points older than `DELIVERY_TRACK_KEEP_DAYS` (60). Deliveries, trips, distances and the positions at each press are kept.
- It runs daily with the backup script. Audit `delivery.tracks_purged` (count only).

---

## 9. API (all under `/api/v1/`)

| # | Method | Path | Permission | Purpose |
|---|---|---|---|---|
| 1 | GET | `shop/` | signed in | Shop name, address, phone, location |
| 2 | PATCH | `shop/` | settings.manage | Change them (location: latitude + longitude, or map_link) |
| 3 | GET | `deliveries/waiting/` | deliveries.manage | Bills waiting for delivery, by customer, with pins and distance from the shop |
| 4 | GET | `deliveries/riders/` | deliveries.manage | Delivery boys: in progress / out / free, with counts (for "give to …") |
| 5 | POST | `deliveries/assign/` | deliveries.manage | Give bills to a delivery boy |
| 6 | POST | `deliveries/reassign/` | deliveries.manage | Move in-progress bills to another delivery boy |
| 7 | POST | `deliveries/take-back/` | deliveries.manage | Take in-progress bills back (waiting again) |
| 8 | GET | `deliveries/` | view, manage, or ride (own) | Deliveries. Filters: status (e.g. `FAILED`), rider, date range, customer. Paged |
| 9 | GET | `deliveries/mine/` | deliveries.ride | The delivery boy's page: his bills by customer, his trip, the shop |
| 10 | POST | `deliveries/start/` | deliveries.ride | Start delivery (a new trip with all his in-progress bills) |
| 11 | POST | `deliveries/trips/{id}/points/` | ride (own trip) | A batch of positions |
| 12 | POST | `deliveries/deliver/` | deliveries.ride | Delivered (bills, position, received by, note) |
| 13 | POST | `deliveries/fail/` | deliveries.ride | Could not deliver (bills, reason, note, position) |
| 14 | POST | `deliveries/cash-received/` | deliveries.ride | Cash received at the door (bills, position) |
| 15 | POST | `deliveries/cash-received/undo/` | ride (own) or manage | Undo before the hand-over (reason) |
| 16 | POST | `deliveries/trips/{id}/end/` | ride (own trip) | End delivery (`untried: "back"`) |
| 17 | GET | `deliveries/cash/` | payments.record | Cash held by each delivery boy, by bill |
| 18 | POST | `deliveries/cash/receive/` | payments.record | Take a delivery boy's cash: the bills are marked paid |
| 19 | GET | `deliveries/trips/` | deliveries.view (a rider: own) | Trips by date and rider |
| 20 | GET | `deliveries/trips/{id}/` | as 19 | One trip: its deliveries, times, distance |
| 21 | GET | `deliveries/trips/{id}/track/` | deliveries.view | The route (accepted points; `?since=` for new ones) |
| 22 | GET | `deliveries/live/` | deliveries.view | The live board (`?since=` for what's new) |

**22 endpoints.** Failed bills are cancelled with the existing `POST sales/invoices/{id}/cancel/`. Existing endpoints that change (no new URLs):
- `sales/invoices/` (delivery status field and filter);
- `sales/invoices/{id}/` (delivery block);
- `sales/outstanding/{id}/` (cash with rider);
- `reports/today/` (`with_delivery_staff`);
- invoice cancel (the `ON_DELIVERY` warning and the `CASH_WITH_RIDER` refusal);
- mark paid, single and bulk (the `CASH_WITH_RIDER` refusal).

**Example: sending positions** (`POST deliveries/trips/41/points/`)
```json
{"points": [
  {"client_id": "6f1c…", "latitude": 12.311877, "longitude": 76.652912, "accuracy_m": 14,
   "speed_mps": 6.2, "heading": 87, "recorded_at": "2026-11-22T09:41:15+05:30"}
]}
```
Reply:
```json
{"saved": 1, "duplicates": 0, "ignored": 0, "next_interval_seconds": 15,
 "arrived": [{"customer_name": "Hotel Sagar", "arrived_at": "2026-11-22T09:41:15+05:30"}]}
```

**Example: the live board** (`GET deliveries/live/?since=2026-11-22T09:41:00+05:30`)
```json
{"as_of": "2026-11-22T09:41:20+05:30",
 "shop": {"name": "Bapu's Oven", "latitude": "12.305260", "longitude": "76.656102"},
 "trips": [{
   "id": 41, "number": "DT2611220003", "rider": {"id": 7, "name": "Suresh"},
   "started_at": "2026-11-22T09:05:02+05:30", "distance_m": 5840,
   "last_position": {"latitude": "12.311877", "longitude": "76.652912", "accuracy_m": 14,
                     "recorded_at": "2026-11-22T09:41:15+05:30", "stale": false},
   "new_points": [["12.311877", "76.652912", "2026-11-22T09:41:15+05:30"]],
   "stops": [{"customer_id": 2, "customer_name": "Hotel Sagar", "latitude": "12.308603",
              "longitude": "76.653155", "arrived_at": "2026-11-22T09:41:15+05:30",
              "bills": [{"number": "WS260000041", "grand_total": "1080.00",
                         "payment_status": "CREDIT", "status": "OUT", "cash_collected": false}]}]
 }],
 "waiting_to_start": [{"rider": {"id": 9, "name": "Ravi K"}, "bills": 4}]}
```

**New error codes:**
- `SHOP_LOCATION_MISSING`, `RIDER_NOT_ALLOWED`, `RIDER_ALREADY_OUT`, `NOTHING_TO_DELIVER`;
- `BILL_NOT_DELIVERABLE` (details list the bills);
- `TRIP_NOT_OUT`, `UNTRIED_BILLS`;
- `NOT_YOUR_DELIVERY` (403), `DELIVERY_DONE`;
- `CASH_NOT_DUE`, `ALREADY_HANDED_OVER`, `CASH_MISMATCH`, `CASH_WITH_RIDER`;
- `TOO_MANY_POINTS`, `POINT_TIME_INVALID`.

**New warnings:** `FAR_FROM_CUSTOMER` (distance in details), `ON_DELIVERY`, and the existing `LOCATION_OUTSIDE_INDIA` for the shop.

---

## 10. How live updates reach the maps

- **Live map (Owner, Manager, Cashier):** asks `deliveries/live/?since=<as_of of the last reply>` **every 10 s**. Each reply holds only what's new, so it stays small even with 15 delivery boys. The page stops asking while its tab is hidden.
- **Delivery boy's map:**
  - shows his own position straight from the phone's GPS (no server round trip);
  - sends points every 15 s;
  - refreshes his list (`deliveries/mine/`) every 30 s, so a bill given to him on the road appears.
- **Why not live push (WebSockets):** it would need a second kind of server process on the shop PC. For 15 phones and 1–2 viewers, polling is simpler and just as useful. Server-Sent Events could be added later without changing the data.

---

## 11. The delivery boy's phone (what the backend expects)

*(The screens are designed in the frontend part of this plan.)*
- **Signs in** with his own account; his page opens on **his map**.
- **HTTPS is required** for GPS in a browser: each phone needs the **Tailscale** app and mobile data.
- While a trip is Out, the page:
  - reads the GPS continuously and keeps the screen on;
  - **stores points on the phone** first, then sends a batch every 15 s. If the signal drops, they wait on the phone and go later (the server accepts points up to 24 h old and skips duplicates).
- Every press (Delivered, Could not deliver, Cash received) sends the phone's position at that moment.
- A **Directions** button per customer can open the phone's maps app if he needs turn-by-turn directions. While that app is in front, the web page can't track (section 4).

---

## 12. The maps (ties in with `FRONTEND_PLAN.md` §10)

- **Both maps** (the live map and the delivery boy's map) use the shop's **own map tiles** with Leaflet. No Google map service is used.
- **Tile area:** the tile file must cover the **whole delivery area**: zoom 15–16 along the roads used, 17 around customers. Without tiles, both pages still work as lists, with Google Maps links for each place.
- **What's drawn:**
  - the shop: a bakery pin;
  - customers: pins coloured by status (waiting to start / out / arrived / delivered / failed), with a ₹ mark where cash was received;
  - each delivery boy: a dot with his name and accuracy circle;
  - the route travelled: a line per delivery boy, each in its own colour.
  A past trip replays the same way.

---

## 13. Numbers to expect (15 delivery boys)

| | Per day (4 h on the road each) | Notes |
|---|---|---|
| Positions saved | ~14,400 | 240 per hour per phone |
| Requests from phones | ~3,600 points batches + ~1,800 list refreshes | A few per second at busy times: easy for the shop PC |
| Live map requests | 360 per viewer-hour | Small replies (only what's new) |
| Mobile data per phone | ~4 MB | |

---

## 14. Privacy and staff (please read)

- **When:** tracking happens **only between Start and End** of a trip. The server refuses positions at any other time, so nobody can be followed off duty.
- **Who sees it:** only the **Owner, Manager and Cashier** (`deliveries.view`). Every start, end, delivery, failure, cash received and hand-over is in the audit log.
- **How long:** tracks are **deleted after 60 days** (a setting). The delivery records stay as business records.
- **Tell the delivery boys** (in writing is best) that their phone's location is recorded during delivery trips, why, who sees it and for how long. India's Digital Personal Data Protection Act, 2023, expects a clear purpose and notice for this.

---

## 15. Tests (must pass before Feature 5 is "done")

1. **Shop profile:**
   - only `settings.manage` can change it;
   - GPS / link / numbers as for customers;
   - outside-India warning;
   - nothing can start without a shop location.
2. **Giving out:**
   - only finalized wholesale bills without a delivery (no counter or cancelled bills, no bill twice);
   - rider must have `deliveries.ride`;
   - given to a rider who is out → straight onto his trip;
   - reassign and take back only while in progress.
3. **Start / end:**
   - start takes all in-progress bills;
   - one trip out per rider; nothing to deliver → refused; no shop location → refused;
   - end with untried bills needs `untried: "back"` and returns them to in progress;
   - the final distance is right on a known route (fixed points).
4. **Points:**
   - refused unless the trip is out;
   - only the own rider;
   - batch limit;
   - duplicates skipped;
   - too old / future refused;
   - bad accuracy and impossible jumps ignored and left out of the distance;
   - arrival within 150 m.
5. **At the door:**
   - delivered saves the position and distance, with `FAR_FROM_CUSTOMER` beyond 300 m;
   - could not deliver needs a reason;
   - another rider's bill → `NOT_YOUR_DELIVERY`;
   - a done bill can't be marked again.
6. **Cash:**
   - cash received only on delivered credit bills, and the bill stays on credit;
   - undo before the hand-over, with a reason;
   - hand-over: the amount must match, all or nothing, the bills become paid (Cash, today), outstanding goes down, and the audit entries are written;
   - a bill cancelled or paid in the meantime stops the hand-over;
   - the normal Mark paid (single and bulk) is refused while a rider holds the bill's cash; UPI marking works as before;
   - `with_delivery_staff` on Today's figures; the drawer is unchanged until the hand-over.
7. **Failed and cancelled:**
   - failed bills are listed and never go on another trip;
   - cancelling one (Owner/Manager; not Cashier) marks its delivery cancelled;
   - cancelling an out bill warns;
   - cancelling with cash held by a rider is refused;
   - a paid failed bill is refunded as usual.
8. **Who sees what:**
   - riders see only their own;
   - Cashier gives bills out, sees the live map and takes the cash, but can't cancel bills;
   - every role × all 22 endpoints (the permission-matrix test).
9. **Housekeeping:** the purge deletes only old points and keeps deliveries, trips and distances.
10. **Swagger:** valid schema, every endpoint documented, `docs/openapi.yaml` up to date.

---

## 16. Build order (each step ends with something usable)

| Step | What | Usable when done |
|---|---|---|
| **D1** | Shop profile + location; the Delivery role and the three permission codes | The Owner sets the bakery's location; delivery boys get accounts |
| **D2** | Giving out bills, start / delivered / could not deliver / end, failed list + cancel (no GPS yet) | Deliveries are recorded with times and results |
| **D3** | Positions, arrival, live board, trip replay; the **map tile view** (`FRONTEND_PLAN.md` §11 item 4) if not built by then | The live map (with the frontend part) |
| **D4** | Cash received, hand-over, and the changes to bills, outstanding and Today's figures | Door payments reach the drawer correctly |
| **D5** | Track deletion, Swagger, README, the permission-matrix test, a full day run through the API | Feature 5 done |

---

## 17. Questions

None left for the backend: every answer is recorded at the top of this file. Anything new that comes up while building will be asked before it changes the design.

---

# Part B: Frontend

Same stack and rules as the rest of the app (`FRONTEND_PLAN.md`):
- React, TypeScript and Tailwind;
- data through TanStack Query hooks;
- the server does every calculation;
- permissions decide what is shown;
- plain, short words on screen.

The maps use **Leaflet** with the shop's **own tiles** (`FRONTEND_PLAN.md` §10); no Google map service is called.

## B.1 New pages

The numbers carry on from `FRONTEND_PLAN.md` §5.

| # | Page | Route | Who (default) | Backend |
|---|---|---|---|---|
| 37 | Shop profile and location | `/settings/shop` | Owner (`settings.manage`) | A 1–2 |
| 38 | Deliveries: give out bills, in progress, out, failed | `/deliveries` | Owner, Manager, Cashier (`deliveries.manage`) | A 3–8 |
| 39 | Live map | `/deliveries/live` | Owner, Manager, Cashier (`deliveries.view`) | A 22 |
| 40 | Trips | `/deliveries/trips` | Owner, Manager, Cashier (`deliveries.view`) | A 19 |
| 41 | Trip details and replay | `/deliveries/trips/:id` | same | A 20–21 |
| 42 | Cash from delivery boys | `/deliveries/cash` | Owner, Manager, Cashier (`payments.record`) | A 17–18 |
| 43 | My deliveries (the delivery boy's map) | `/delivery` | Delivery (`deliveries.ride`) | A 9–16 |

"A 3–8" means endpoints 3 to 8 in section 9 of Part A.

**Pages needed first, already planned:** **Staff** and **Add staff member** (pages 25–26). Each delivery boy needs his own login, and the Owner makes these accounts there (role: Delivery). They're built before the delivery pages.

## B.2 Menu and landing page

- A new sidebar group **Deliveries**:

  | Item | Needs |
  |---|---|
  | **Deliveries** | `deliveries.manage` |
  | **Live map** | `deliveries.view` |
  | **Trips** | `deliveries.view` |
  | **Cash from delivery boys** | `payments.record` |

  The **Deliveries** item shows a small number of bills waiting, and a red one if any deliveries have failed.
- **Administration** gets **Shop profile** (`settings.manage`).
- **A delivery boy's view:**
  - he lands on **My deliveries** (`/delivery`) after signing in;
  - his menu has only **My deliveries** and **My profile**;
  - the phone's bottom bar is hidden, because his page uses the whole screen.
- **Home:**
  - a **Deliveries** card (for `deliveries.manage` or `deliveries.view`): waiting, in progress, out, delivered today, failed, and the cash held by delivery boys, each linking to its page;
  - Today's figures show **"With delivery boys ₹2,340.00"** under cash when it isn't zero.

## B.3 Page 37: Shop profile and location (`/settings/shop`)
- **Purpose:** the bakery's name, address, phone and **map location**: the start of every delivery and the centre of the maps.
- **What's on it:**
  - name, address and phone;
  - the **same location picker as the customer form**: "Use my current location" (stand in the shop), paste a Google Maps link, or type the numbers, with the preview and "Check on Google Maps".
- **Rules:**
  - the server's messages show under the fields, and the outside-India warning after saving;
  - until a location is saved, the Deliveries pages show a banner: "Set the shop's location first (Owner: Shop profile)".
- The shop name on the login page, top bar and printouts comes from here (it used to be a fixed setting in the code).

## B.4 Page 38: Deliveries (`/deliveries`)
- **Purpose:** give bills to delivery boys and follow each bill until it's delivered.
- **Tabs:** Waiting · In progress · Out · Failed. Each tab shows its count.
- **Waiting:**
  - one card per customer: name, address, distance from the shop, and their waiting bills (number, date, total, **Paid** / **Credit** badge);
  - **tick** bills (or a whole customer), choose **Give to:** a delivery boy from a list showing each one's state ("free", "3 in progress", "out since 9:05 with 5 bills"), then press **Give out**;
  - a bill given to someone who is already out joins his trip, and the confirmation says so;
  - a small map (when the tiles are installed) shows the waiting customers' pins, to help group nearby customers.
- **In progress:** one card per delivery boy with his bills. Actions: **Move to…** (another delivery boy) and **Take back** (waiting again).
- **Out:** one card per delivery boy on the road: started at, bills delivered / still to go, last seen, and **Show on live map**.
- **Failed:**
  - each bill: customer, delivery boy, time and **reason** ("Shop closed"), and note;
  - **Cancel bill** (Owner and Manager only) opens the normal cancel dialog with the reason filled in ("Delivery failed: shop closed"). A paid bill shows the refund, as always;
  - for the Cashier the button is replaced by "The Owner or Manager cancels failed bills".
- **Refreshes** every 30 seconds and when the window regains focus.
- **Phone:** the same tabs, with cards stacked. Ticking and "Give to" sit in a bar at the bottom.

## B.5 Page 39: Live map (`/deliveries/live`)
- **Purpose:** see every delivery boy on the road now.
- **Layout on the PC:**
  - **the map** fills the screen (the sidebar folds away, as on the billing screen);
  - **a side panel** lists the delivery boys.
- **The panel:** one row per delivery boy out: his colour, name, "out since 9:05", distance so far, "3 of 6 delivered", and **last seen** ("just now", or "4 min ago" in amber when positions stopped). Below: the delivery boys with bills in progress who haven't started.
- **The map:**
  - the shop (bakery pin);
  - each delivery boy as a **coloured dot with his name** and the line of his route today;
  - his customers as numbered pins coloured by status: still to go / arrived / delivered / failed, with a ₹ mark where cash was received.
  Clicking a delivery boy (on the map or in the panel) zooms to him and fades the others. Clicking a customer pin shows the bills, times and "received by".
- **Updates:**
  - it asks for what's new every **10 seconds** and draws the new points smoothly;
  - a dot that hasn't moved for 2 minutes turns grey with "last seen …";
  - when the tab is hidden it stops asking, and catches up when shown again.
- **Without the tile file:** the panel becomes the whole page, with "Open in Google Maps" links for each delivery boy's last position.
- **Phone:** the map full screen, with the panel as a sheet at the bottom.

## B.6 Pages 40–41: Trips and replay (`/deliveries/trips`, `/deliveries/trips/:id`)
- **Trips:** the list by date (default today) and delivery boy: trip number, delivery boy, start and end, time on the road, distance, delivered / failed, cash received.
- **Trip details:**
  - the **route on the map** with the customers' pins;
  - a **timeline**: "9:05 Started · 9:41 Arrived Hotel Sagar · 9:44 Delivered (received by Ramesh) · 9:45 Cash received ₹1,080.00 · … · 11:20 Ended";
  - a **slider** to replay the route: the dot moves along the line with the clock.
- Tracks older than 60 days are deleted. Their trips still show the timeline and distance, with "Route no longer kept".

## B.7 Page 42: Cash from delivery boys (`/deliveries/cash`)
- **Purpose:** take the cash a delivery boy collected. This marks the bills paid and closes them.
- **What's on it:** one card per delivery boy holding cash: the bills (customer, bill number, amount, "collected 9:45 at Hotel Sagar") and the **total**.
- **Taking the cash:**
  1. the bills are ticked (all, by default) and the total updates;
  2. press **Take cash**;
  3. a dialog asks for the **amount counted** (typed, so the cash is really counted);
  4. when it matches, **Received ₹2,340.00 from Suresh** marks every ticked bill **paid (Cash)**.
  If it doesn't match, the difference is shown. The cashier can untick a bill he says he didn't collect; "cash received" on that bill is then undone by him or the Manager with a reason.
- **Afterwards:** a green message; the bills show as paid in Bills, Outstanding and the customer's pages.
- **Phone:** cards stacked, with the Take cash button at the bottom.

## B.8 Page 43: My deliveries (`/delivery`): the delivery boy's phone
Designed for **one hand on a phone in the sun**: big buttons, big text, few words.

- **Top bar:**
  - his name;
  - a tracking chip: **Not started** (grey), or **Tracking on** (green, with a pulse) when out;
  - **Offline: 12 positions waiting** (amber) if the signal is lost; they are sent when it returns.
- **The map (most of the screen):**
  - the shop;
  - his customers as **numbered pins, nearest first** from where he is (the numbers re-order as he moves);
  - **his own dot** with its accuracy circle, and a "centre on me" button.
- **The list** (a sheet he can pull up): one card per customer, nearest first:
  - name, address, distance ("800 m");
  - **Call** (taps the phone number) and **Directions** (opens the phone's maps app; a note says tracking pauses while he's in another app);
  - the bills: number, total, and **Paid** or **Credit: collect ₹1,080.00**.
  - **Buttons**, changing with the status:

    | Status | Buttons |
    |---|---|
    | Out | **Delivered** and **Could not deliver** |
    | Delivered, bill on credit | **Cash received ₹1,080.00** |
    | Cash received, not handed over | "Cash received 9:45" and **Undo** (with a reason) |
- **Start delivery** (big, at the bottom) when he has bills in progress and isn't out:
  1. the phone asks for location permission (the first time only);
  2. the screen is kept on;
  3. tracking starts.
  If permission is refused, or the page isn't on the secure (https) address, a clear message explains what to do (allow location; open the app through the Tailscale address).
- **End delivery** when out. If some bills weren't tried: "2 bills not delivered yet. They stay with you for your next trip."
- **Dialogs:**
  - **Delivered:** "Received by (optional)", note. If he's far from the customer's pin, the reply shows "You're 420 m from Hotel Sagar's saved place: delivered anyway" as information;
  - **Could not deliver:** reason (Shop closed / Refused / Not reachable / Other) and a note;
  - **Cash received:** "Collected ₹1,080.00 in cash from Hotel Sagar?" with Yes / Back.
- **New bills while out:**
  - his list refreshes every 30 s;
  - a bill given to him appears with a short vibration and "New delivery: Mysore Café".
- **Tracking, on the phone:**
  - `watchPosition` with high accuracy;
  - a position is stored in the phone's storage with a random id every 15 s, and the stored ones are sent together;
  - a batch is removed only after the server confirms it;
  - when the page comes back after being hidden, it catches up, and shows "Tracking paused 9:50–9:58 while the app was in the background" once.
- **Signing out while out** is stopped: "End delivery first."
- **Privacy note**, always visible while out: "Your location is shared with the shop until you press End delivery."

## B.9 Changes to pages that exist

| Page | Change |
|---|---|
| **Bill details** (8) | A **Delivery** box for wholesale bills: status, delivery boy, given out, delivered at / failed (reason), received by, cash received and handed over. For a waiting bill (with `deliveries.manage`): a **Give to delivery boy** button |
| **Bills** (7) | A **delivery status** badge on wholesale bills, and a filter: waiting / in progress / out / delivered / failed |
| **Outstanding** (11) and **Collect payment** (12) | A bill whose cash is with a delivery boy shows **"Cash with Suresh, not handed over"**. Its tick box is off, with a link to **Cash from delivery boys**. The server refuses Mark paid for it anyway |
| **Billing screen** (5) success panel | For a wholesale bill: a **Give to delivery boy** button (with `deliveries.manage`), so it can go out straight after billing |
| **Home** (4) | The Deliveries card and the "With delivery boys" cash line (B.2) |
| **Customers** (14–16) | Nothing changes. The saved pin is where deliveries go, so a wrong pin is fixed there |
| **Staff** (25–26) | The role list includes **Delivery** |
| **Roles & permissions** (28) | The three new codes appear under **Deliveries** |

## B.10 How it's built
- **Data hooks:** `src/api/deliveries.ts` (and `deliveriesApi.ts`, `deliveryTypes.ts`), in the same pattern as billing. Polling uses TanStack Query's `refetchInterval`: 10 s for the live map, 30 s for the lists and his page. New track points are **added to** what's on screen (using `since`), not fetched again.
- **Maps:**
  - one shared `MapView` component (Leaflet + react-leaflet), also used later for the customer pages' small map. It holds the shop's tile layer, our own SVG pins and the "tiles not installed" fallback;
  - map code loads **only on pages that show a map**, so the billing screen stays fast;
  - delivery boys get **15 clearly different colours** (each is also labelled by name, so colour is never the only clue).
- **Tracking on the phone:**
  - `src/delivery/trackQueue.ts`: store, send, confirm, retry with growing waits, duplicate-safe;
  - `src/delivery/useTracking.ts`: GPS, wake lock, pause and resume;
  - both kept small and tested on their own.
- **Distances on the phone** (nearest first, "800 m") use the straight-line formula. The server has the final word on "arrived" and "far from the customer".

## B.11 Tests
1. **The tracking queue:**
   - positions are stored, sent in batches and removed only when the server confirms;
   - with no signal they wait, and go in order when it returns;
   - the same batch sent twice is harmless (the ids);
   - after a reload the stored positions are still there.
2. **Nearest first:** the order of customers from a given position (fixed coordinates), and the distance words ("800 m", "1.2 km").
3. **Live map merging:** new points are added to the right delivery boy's line; "last seen" and the grey dot after 2 minutes (fake clock).
4. **Words and badges:** every delivery status and failure reason in plain words; Paid / Credit / Cash received.
5. **Menus and landing:**
   - the Delivery role sees only My deliveries and lands there;
   - the Cashier sees Deliveries, Live map, Trips and Cash, but no Cancel on failed bills.
6. **Live check** (Playwright, on a test database):
   - give out → start → positions (the test browser's location is set and moved) → arrived → delivered → cash received → end → take cash → bill paid;
   - a failed delivery → cancel;
   - at PC and phone sizes, with no page scrolling sideways.

## B.12 Build order (alongside Part A's steps)

| Step | Frontend | With backend | Usable when done |
|---|---|---|---|
| **FD1** | Staff and Add staff member (pages 25–26, with the Delivery role); Shop profile (37) | D1 | Delivery boys have logins; the shop's location is set |
| **FD2** | Deliveries (38) and My deliveries (43) **as lists** (no map yet); failed → cancel | D2 | Bills go out and come back delivered or failed |
| **FD3** | Tiles + `MapView`; the maps on pages 38 and 43; Live map (39); Trips and replay (40–41); tracking queue | D3 | The live map |
| **FD4** | Cash from delivery boys (42) and the changes to Bills, Bill details, Outstanding, Collect payment, Billing and Home | D4 | Door payments reach the drawer correctly |
| **FD5** | Phone checks over the Tailscale address on a real Android phone; polish | D5 | Feature 5 done |

## B.13 Questions for the frontend

1. **Language on the delivery boys' phones:** is English fine, or would **Kannada** be easier for them on the My deliveries page? The page has few words, so a Kannada version of that one page is small work. Other pages stay English.
