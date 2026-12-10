# Bakery Management System: Frontend Plan

**Stack:** React · TypeScript · Tailwind CSS · Recharts (built with Vite)

**Status:** plan, plus the first pages, built in `frontend/` and **connected to the backend**: **Login** (page 1) and **Home / dashboard** (page 4) with the app shell. Sign-in, staying signed in after a reload, permissions and sign-out all work. Each page is its own download (code splitting). **Products, product details, add/edit product, Categories and Units** (pages 18–20, 23, 24) are built and **connected to the backend** (including the CSV exports). **Customers** (pages 14, 15: list, add and edit) and the **billing pages** (pages 5–13: billing screen, held bills, bills, bill details, credit notes, outstanding, collect payment, bill numbers) are built and **connected to the backend**. Printing (page 31) is not built yet: the Print buttons say so. The backend it talks to is in `backend/`. Features 1–4 are built there: login and roles, products and customers, billing, and the customer account. See [`BACKEND_PLAN.md`](BACKEND_PLAN.md) and `backend/README.md`.

This plan is written **page by page**. Sections 0–5 cover what every page shares: stack, conventions, layout and navigation. Section 6 explains each page. Sections 7–14 cover shared components, charts, printing, maps, backend additions, tests, build order, and your decisions and open questions.

---

## 0. What the frontend is for

One web app, used in the browser, for everyone in the shop:

| Who | Device (expected) | Main use |
|---|---|---|
| **Cashier** | Shop PC at the counter: a normal desktop with keyboard and mouse (no touch screen) | Make counter and wholesale bills fast, mark bills paid, find a customer |
| **Owner / Manager** | Shop PC, and their phone | Everything a cashier does, plus products, prices, customers, credit, cancelling bills, history, staff |
| **Owner / Manager on the road** | Phone, over a private connection to the shop server (section 11, item 3) | Add a wholesale customer at their shop with the **phone's location**, see a customer on the map, check who owes money |
| **Employee** (kitchen) | Phone or shop PC | For now only the product list; production and stock screens come with those backend features |

**Main rules for the frontend**
- **The server does every calculation.** The frontend never works out totals, discounts, change, outstanding or credit status. It sends what the person did (product, quantity, discount) and shows what the server replies. This keeps bills exactly as the backend rules say (2 decimals, never rounded). Three small *previews* are worked out on the screen, with the server's own rounding on whole paise, before anything is saved: the weight dialog's line amount, the change while the amount given is typed, and the total of the bills ticked for "Mark paid". What is saved and shown afterwards always comes from the server.
- **Money and quantities stay as text.** The API sends `"154.92"` and `"0.347"` as strings. The frontend shows them as they are, only adding ₹ and Indian digit grouping (₹1,08,000.00). It never adds them up with JavaScript numbers. The one exception is chart geometry (section 8).
- **Permissions decide what is shown.** Menus, pages and buttons appear only for people whose role has the permission code. The server still checks every request, so a hidden button is a convenience, not the protection.
- **Nothing is deleted.** Like the backend, the screens offer "Deactivate", never "Delete". Bills are cancelled with a credit note.
- **Warnings never block.** Credit warnings, "possible duplicate" and "location outside India" are shown clearly. The person decides.
- **Staff only.** Wholesale customers never log in; there is no customer portal for now.
- **English only.**

---

## 1. Tech stack

### Required (your choice)
| Tool | Used for |
|---|---|
| **React** (current stable) | The UI, as function components with hooks |
| **TypeScript** (strict mode) | Every file is `.ts` / `.tsx`. API types are **generated from the backend's `docs/openapi.yaml`**, so a backend change that breaks the frontend fails the type check |
| **Tailwind CSS** | All styling: utility classes plus a small set of design tokens (colours for paid / credit / overdue / cancelled, spacing, larger text on the billing screen) |
| **Recharts** | Every chart: dashboard, outstanding, customer account and, later, reports (section 8) |

### Supporting libraries (small, widely used, each with one job)
| Library | Why |
|---|---|
| **Vite** | Dev server and build. The backend already allows `localhost:5173` (Vite's port) in development |
| **React Router** | Pages and URLs (`/bills/123`), protected routes, back button |
| **TanStack Query** | Loading, caching and refreshing server data; retries; "refresh when the window gets focus" (held bills, outstanding) |
| **openapi-typescript + openapi-fetch** | Types generated from `openapi.yaml`, and a typed API client, so every request and reply is checked |
| **React Hook Form + Zod** | Forms with simple client checks (required, format). Business rules stay on the server |
| **Headless UI** | Accessible dialogs, menus, tabs, switches and comboboxes, styled with Tailwind |
| **lucide-react** | Icons |
| **Leaflet + react-leaflet** | The small map on the customer pages, drawn from the shop's **own map tiles**: no Google, no API key, works offline (section 10) |
| **Vitest, React Testing Library, MSW, Playwright** | Tests (section 12) |
| **ESLint + Prettier** | Lint and format, like ruff on the backend |

**No extra libraries for:**
- **printing:** print pages are ordinary React pages with print CSS (section 9);
- **signing out when idle:** one small hook (section 2.8).

**No Redux.** Each kind of state has one home, and components read what they need through hooks instead of passing props down many levels. Section 2.7 explains this.

---

## 2. How the frontend talks to the backend (shared conventions)

### 2.1 Login and tokens
- `POST auth/login/` returns `access`, `refresh` and `user`. `user` includes `role` and the **list of permission codes**.
- **Access token:** kept **in memory** and sent as `Authorization: Bearer …`. It lives in a plain module (`src/auth/tokenStore.ts`), not in React state, so the API client can read it without any component passing it along.
- **Refresh token:** kept in `localStorage`, so reloading the counter PC doesn't log the cashier out (the backend's refresh lifetime is 12 h).
- **Before a request:** if the access token is missing (after a reload) or expires within 30 seconds, the client refreshes it first.
- **Expired access token (401):** the client calls `auth/token/refresh/` **once**, with every request waiting for that one call, then repeats the request. If the refresh fails, it shows the login page with "Your session ended, please log in again".
- **Several tabs:** the server **rotates** the refresh token on every refresh and blacklists the old one. Tabs therefore take turns refreshing, using a browser Web Lock, and each reads the newest refresh token from `localStorage` inside the lock. Signing out in one tab (the refresh token disappears) signs out the others.
- **Components never touch tokens.** They ask `useAuth()` who is signed in; only the API client (`src/api/client.ts`) sends tokens.
- **403 `PASSWORD_CHANGE_REQUIRED`:** the app goes to the forced change-password page.
- **Log out:** `POST auth/logout/`, then clear both tokens.
- **Permissions stay fresh:** `GET auth/profile/` is called again when the window regains focus and every 5 minutes. When the Owner changes a role's switches, menus update without a new login.

### 2.2 Permission checks in the UI
- A `usePermission("sales.view_history")` hook and a `<Can permission="...">` wrapper.
- Each route declares the permission(s) it needs; without them the person sees the **"Not allowed"** page (not an error).
- When the server still answers 403 `PERMISSION_DENIED`, the message names the missing permission (`details.required`) and suggests asking the Owner.

### 2.3 Errors and warnings
The backend always answers errors as `{"error": {"code", "message", "details"}}`.

| What comes back | How it is shown |
|---|---|
| `VALIDATION_ERROR` with field errors in `details` | Under each form field. Keys that aren't a field (e.g. `location`) show on their section |
| A business error (`DISCOUNT_ABOVE_LIMIT`, `CUSTOMER_HAS_DUES`, `INVOICE_CANCELLED` …) | The server's `message` in a red box inside the dialog or page. The `code` picks a friendlier layout where useful |
| `warnings: [...]` on a successful reply | Yellow notices on the result (e.g. "Another customer has the same phone number", with links to the matches) |
| `409 CREDIT_WARNINGS_NOT_ACKNOWLEDGED` | The credit warnings dialog on the billing screen (page 5) |
| `429 THROTTLED` | "Too many tries, wait N seconds" with a countdown (`details.retry_after`) |
| Server unreachable | A red bar at the top: "Can't reach the shop server", with a retry. The billing screen disables Checkout until it's back |

### 2.4 Money, quantities and dates
- **Money:** `formatMoney("108000.00")` → `₹1,08,000.00`. It works on the string: it splits rupees from paise and applies Indian grouping. No floating point, so no rounding surprises.
- **Quantities** follow the unit's `decimal_places`:
  - PCS: `"5.000"` → `5 pcs`;
  - KG: `"1.847"` → `1.847 kg`.
- **Weight input** accepts kg (`0.347`) or grams (`347 g`) and always sends kg with at most 3 decimals.
- **Dates and times:** shown in shop time (Asia/Kolkata), as `22 Nov 2026` and `10:15 am`; sent as `YYYY-MM-DD`.
- **"Today":** taken from the server's clock (`GET health/` returns the server time), so a wrong PC clock can't change default filters.

### 2.5 Lists
- Every list uses the backend's paging (`?page=&page_size=`), search (`?search=`) and sorting (`?ordering=`). Page sizes: products 15, categories 10, units 5 (the backend's defaults); customers 15 (asked for by the page; the backend's default there is 50); other lists 50. Drop-downs fetch the whole list (`page_size=200`). A page number past the end (e.g. an old bookmark) goes back to page 1.
- Filters are kept **in the URL** (`/bills?date_from=2026-11-01&payment_status=CREDIT`), so a filtered list can be bookmarked, shared and survives the back button.
- On phones, tables become stacked cards.

### 2.6 API types
- `npm run api:types` generates `src/api/schema.d.ts` from `../backend/docs/openapi.yaml`.
- A test fails if the generated file is out of date, like the backend's schema test.

### 2.7 State management (no Redux, no prop drilling)

**"State"** is any data the screen shows that can change. This app has six kinds. Each has **one home**, and any component that needs a piece of state **asks for it with a hook**. Nothing is passed down through layers of components that don't use it. That passing-down is "prop drilling", and it is avoided by design.

| Kind of state | Examples | Where it lives | How a component gets it |
|---|---|---|---|
| **1. Server data** (most of the app) | Products, the cart and its totals, bills, customers, outstanding, held bills | **TanStack Query** cache, one entry per key: `["cart", id]`, `["customers", filters]` … | `useCart(id)`, `useCustomers(filters)`, `useOutstanding()` |
| **2. Who is logged in** | User, role, permission codes, access token | **One React Context** (`AuthProvider`), changed only at login, logout and the 5-minute profile refresh | `useAuth()`, `usePermission("sales.view_history")`, `<Can>` |
| **3. What the page is showing** | Filters, date range, page number, open tab, search text | **The URL** (`/bills?date_from=…&payment_status=CREDIT`) | `useSearchParams()` (React Router), wrapped in small hooks such as `useBillFilters()` |
| **4. Forms being filled in** | Add customer, product, staff | **React Hook Form**, inside the form only | `useForm()` in the form component |
| **5. Small screen-only things** | Is a dialog open, the weight being typed, which line is selected | **`useState`** in the component that owns it | Plain React |
| **6. Remembered on this device** | Open bill tabs (cart ids) at the counter, last username | **`localStorage`**, through one small hook | `useOpenCarts()`, `useLastUsername()` |

**Why Redux isn't needed**
- Redux is mainly used to keep a **copy of server data** in the browser and keep it up to date by hand. Here TanStack Query does that job automatically. It handles:
  - fetching once and sharing the result;
  - loading and error states;
  - refreshing when the window gets focus;
  - retrying;
  - throwing away old data.
- The **server does every calculation** (totals, discounts, credit status), so the browser holds very little state of its own. There is nothing complex left for Redux to manage.
- Everything else is either tiny (a dialog's open/closed flag) or belongs in the URL or a form.
- If a real need appears later, e.g. a working **offline mode** for billing, the first step would be **Zustand**, a tiny store of a few lines. Redux would come after that.

**How this avoids prop drilling: the billing screen as an example**

```
BillingPage
├── ProductGrid        → useScreenProducts(channel)      (server data)
├── CartPanel
│   ├── CustomerPicker → useCart(cartId), useUpdateCart()
│   ├── CartLines      → useCart(cartId)
│   │   └── CartLine   ← gets its one `line` as a prop (one level only)
│   └── CartTotals     → useCart(cartId)
└── PayDialog          → useCart(cartId), useCheckout()
TopBar (elsewhere)
└── HeldBillsBadge     → useHeldCarts()                  (same cache as the Held bills page)
```

- `CartLines`, `CartTotals` and `PayDialog` each call `useCart(cartId)`. They all read **the same cached cart**; it is fetched once, not three times, and nothing is passed from `BillingPage` down to them.
- When the cashier adds a product:
  - the `useAddItem()` hook sends the request;
  - the server replies with the whole cart, new totals included;
  - that reply is put straight into the `["cart", id]` cache entry;
  - **every part of the screen that shows the cart updates at once**: lines, totals, the Pay button.
- After checkout, the hook marks related data as stale: held bills, outstanding, and the customer's figures. Those screens refresh themselves the next time they are shown.
- `cartId` itself comes from the URL (`/billing?cart=…`) or the `useOpenCarts()` hook. It is not passed down either.
- **Props are still used where they belong:** a parent giving its direct child the one thing it draws, like `CartLine` getting its `line`. That is normal React, not drilling.

**One rule for Context:** it only holds things that rarely change (the logged-in user and permissions). Fast-changing data such as the cart is never put in Context. Changing a Context value makes every component that uses it draw again, while TanStack Query only updates the components that use that exact cache key. This keeps the billing screen fast.

**All server-data hooks in one place:** `src/api/` has one file per area (`cart.ts`, `bills.ts`, `customers.ts` …). Each file holds its query hooks (`useCart`) and change hooks (`useAddItem`), with the cache keys and "what to refresh afterwards" rules. Pages never call `fetch` themselves. The **TanStack Query Devtools** panel (development only) shows every cached entry, like Redux DevTools would.

### 2.8 Signing out after 2 hours without use (decided)

- **When it signs out:** if nobody uses the app for **2 hours** (no mouse movement, click, key press, scroll or touch), the app:
  - calls `auth/logout/`, so the server ends that session;
  - clears the tokens;
  - shows the login page with "You were signed out after 2 hours without activity."
- **Warning:** **2 minutes before**, a dialog counts down, "Still there? You'll be signed out in 1:59", with a **Stay signed in** button.
- **Several tabs:** activity in any tab of the app counts for all of them (the last-activity time is shared through `localStorage`). Signing out in one tab signs out all of them.
- **Sleep, and a closed browser:** the check compares clock times, not a running timer. So it also runs:
  - when the PC wakes up;
  - when the tab becomes visible again;
  - when the app is opened.
  A browser that was closed for more than 2 hours opens on the login page.
- **Automatic refreshes are not activity.** Refreshing held bills or permissions doesn't count, so a screen left open still signs out. Those refreshes stop once signed out.
- **What is kept:**
  - carts live on the server, so a half-made bill is still in Held/Open bills after signing in again;
  - a half-filled form (e.g. a new customer) is lost, and the warning dialog says so.
- **The setting:** the 2 hours is one value (`IDLE_SIGN_OUT_MINUTES = 120`) in `src/config/`. The server's own limit stays as a backstop: a refresh token lasts 12 hours.

---

## 3. Folder layout

```
bakery/
├── backend/            # Django (built)
└── frontend/
    ├── index.html
    ├── package.json
    ├── vite.config.ts
    ├── tailwind / postcss config
    ├── src/
    │   ├── main.tsx, App.tsx, routes.tsx      # app start and the route table (section 5)
    │   ├── api/            # schema.d.ts (generated), client.ts (tokens, refresh, errors), one file per area
    │   ├── auth/           # AuthProvider, usePermission, <Can>, login / forced-password pages
    │   ├── layout/         # AppShell: sidebar, top bar, mobile menu, offline bar
    │   ├── components/     # shared UI (section 7): Button, Dialog, DataTable, Money, QuantityInput …
    │   ├── charts/         # Recharts wrappers with shared colours and ₹ axes (section 8)
    │   ├── maps/           # MapView, LocationPicker (Leaflet, loaded only where a map is shown; section 10)
    │   ├── print/          # print layouts (receipt, A4) and printDocument() (section 9)
    │   ├── config/         # shop details for printing, idle sign-out time, other constants
    │   ├── pages/          # one folder per area: billing/, bills/, customers/, products/, admin/ …
    │   ├── lib/            # formatMoney, formatQuantity, dates, map link helpers
    │   └── styles/         # Tailwind entry + design tokens
    └── tests/              # Vitest unit/component tests (same layout as src) + Playwright e2e
```

In production the built files are served **by Django itself**: one app on one port, no CORS (backend §14, and section 11 below).

---

## 4. Layout and navigation (the "app shell")

**Shop PC (a normal desktop with keyboard and mouse; designed for 1366×768 and up) and tablets (≥ 1024 px wide):**
- **Left sidebar** with the menu groups below.
- **Top bar** with:
  - the shop date;
  - an online/offline dot;
  - "Held bills (3)";
  - the user menu (My profile, Print settings for this computer, Log out).

The billing screen can **hide the sidebar** to get the full width.

**Phone:** a top bar with a menu button, and a **bottom bar** with the 4 most-used items for the person's role. For a cashier that is Billing, Bills, Outstanding and Customers. For the Owner it is Home, Customers, Outstanding and Billing.

**Menu** (each item appears only with its permission; the default roles are in brackets):

| Group | Item | Needs | Default roles |
|---|---|---|---|
| | Home | logged in | everyone |
| **Billing** | Billing (new bill) | `sales.counter_bill` or `sales.wholesale_invoice` | Owner, Manager, Cashier |
| | Held bills | same | Owner, Manager, Cashier |
| | Bills | `sales.counter_bill`, `sales.wholesale_invoice`, `payments.record` or `sales.view_history` | Owner, Manager, Cashier |
| | Credit notes | same | Owner, Manager, Cashier |
| | Outstanding | `payments.record` or `sales.view_history` | Owner, Manager, Cashier |
| | Bill numbers | `sales.view_history` | Owner, Manager |
| **Customers** | Customers | `customers.view` | Owner, Manager, Cashier |
| **Products** | Products | `catalog.view` | everyone |
| | Categories, Units | `catalog.view` (edit: `catalog.manage`) | everyone (edit: Owner, Manager) |
| **Administration** | Staff | `users.manage` | Owner |
| | Roles & permissions | `roles.manage` | Owner |
| | Audit log | `audit.view` | Owner |
| *Later* | Reports, Inventory, Recipes, Production, Expenses, Settings | their own codes | when those backend features exist |

---

## 5. All pages at a glance

"Backend" says whether the APIs exist today (✅), exist but something small is wanted (🟡, see section 11), or wait for a future backend feature (⏳).

| # | Page | Route | Who (default) | Backend |
|---|---|---|---|---|
| **Sign-in and my account** |||||
| 1 | Login (✅ built, wired) | `/login` | everyone | ✅ |
| 2 | Change password (forced) | `/change-password` | anyone with a temporary password | ✅ |
| 3 | My profile | `/profile` | everyone | ✅ |
| **Home** |||||
| 4 | Dashboard (✅ built, wired) | `/` | everyone (content by role) | ✅ |
| **Billing** |||||
| 5 | Billing screen (counter + wholesale) (✅ built, wired) | `/billing` | Owner, Manager, Cashier | ✅ |
| 6 | Held bills (✅ built, wired) | `/billing/held` | Owner, Manager, Cashier | ✅ |
| 7 | Bills (✅ built, wired) | `/bills` | Owner, Manager, Cashier | ✅ |
| 8 | Bill details (✅ built, wired) | `/bills/:id` | Owner, Manager, Cashier | ✅ |
| 9 | Credit notes (✅ built, wired) | `/credit-notes` | Owner, Manager, Cashier | ✅ |
| 10 | Credit note details (✅ built, wired) | `/credit-notes/:id` | Owner, Manager, Cashier | ✅ |
| 11 | Outstanding (who owes money) (✅ built, wired) | `/outstanding` | Owner, Manager, Cashier | ✅ |
| 12 | Collect payment (one customer) (✅ built, wired) | `/outstanding/:customerId` | Owner, Manager, Cashier | ✅ |
| 13 | Bill numbers (✅ built, wired) | `/bill-numbers` | Owner, Manager | ✅ |
| **Customers** |||||
| 14 | Customers (✅ built, wired) | `/customers` | Owner, Manager, Cashier | ✅ |
| 15 | Add / edit customer (✅ built, wired) | `/customers/new`, `/customers/:id/edit` | Owner, Manager | ✅ |
| 16 | Customer details and account | `/customers/:id` | Owner, Manager, Cashier (account tabs: Owner, Manager) | ✅ |
| 17 | Import customers (CSV) | `/customers/import` | Owner, Manager | ✅ |
| **Products** |||||
| 18 | Products (✅ built, wired) | `/products` | everyone | ✅ |
| 19 | Add / edit product (✅ built, wired) | `/products/new`, `/products/:id/edit` | Owner, Manager | ✅ |
| 20 | Product details (✅ built, wired) | `/products/:id` | everyone | ✅ |
| 21 | Bulk price change | `/products/bulk-price` | Owner, Manager | ✅ |
| 22 | Import products (CSV) | `/products/import` | Owner, Manager | ✅ |
| 23 | Categories (✅ built, wired) | `/categories` | everyone (edit: Owner, Manager) | ✅ |
| 24 | Units (✅ built, wired) | `/units` | everyone (edit: Owner, Manager) | ✅ |
| **Administration** |||||
| 25 | Staff | `/staff` | Owner | ✅ |
| 26 | Add staff member | `/staff/new` | Owner | ✅ |
| 27 | Staff member details | `/staff/:id` | Owner | ✅ |
| 28 | Roles & permissions | `/roles` | Owner | ✅ |
| 29 | Audit log | `/audit-log` | Owner | ✅ |
| **System** |||||
| 30 | Not allowed / Not found | any | everyone | n/a |
| **Printing (from the browser, until the PDF feature)** |||||
| 31 | Print bill / credit note (80 mm receipt or A4) | `/print/bills/:id`, `/print/credit-notes/:id` | Owner, Manager, Cashier | ✅ |
| **Later (when the backend feature exists)** |||||
| 32 | Reports (sales, top sellers, daily collection, receivables) | `/reports/...` | Owner, Manager (+ Cashier: today) | ⏳ reports |
| 33 | Inventory (materials, purchases, stock count) | `/inventory/...` | by permission | ⏳ inventory |
| 34 | Recipes and production | `/recipes`, `/production` | by permission | ⏳ production |
| 35 | Expenses | `/expenses` | Owner (+ Manager ⚙️) | ⏳ expenses |
| 36 | Business settings | `/settings` | Owner | ⏳ business profile |
| **Deliveries (Feature 5)** |||||
| 37–43 | Shop profile, Deliveries, Live map, Trips, Cash from delivery boys, My deliveries (delivery boys' phones) | see [`DELIVERY_PLAN.md`](DELIVERY_PLAN.md), Part B | Owner, Manager, Cashier, Delivery | ⏳ deliveries |

---

## 6. The pages

Each page is described with:
- **Purpose**
- **Who:** the permission needed, with the default roles
- **What's on it**
- **What you can do**
- **Rules and messages**
- **APIs** (all under `/api/v1/`)
- **Charts** and **Phone** notes, where they apply

### 6.1 Sign-in and my account

#### Page 1: Login (`/login`)
- **Purpose:** every person logs in with their own account, so the audit log knows who did what.
- **Who:** everyone (not logged in).
- **What's on it:**
  - shop name and the **animated logo**: on a plain background the letters of BAPU'S fall in one by one, then the rest of the badge appears and the oven rises with a moving fire (the fire keeps moving; people who ask their device for less motion see the finished logo with still flames);
  - username and password (show/hide eye);
  - a "Log in" button.
  The last username used on this device can be filled in.
- **Rules and messages:**
  - wrong username or password → "Wrong username or password" (`INVALID_CREDENTIALS`);
  - locked account → "This account is locked after too many wrong passwords. Try again after 10:45 am or ask the Owner" (`ACCOUNT_LOCKED`);
  - too many tries from this PC → countdown (`THROTTLED`);
  - after an idle sign-out (section 2.8) → "You were signed out after 2 hours without activity."
  There is **no** sign-up link and no "forgot password" email: a note says "Forgot your password? Ask the Owner."
- **After login:**
  - if `must_change_password` → page 2;
  - otherwise → the page they wanted, or Home.
- **APIs:** `POST auth/login/`.

#### Page 2: Change password (forced) (`/change-password`)
- **Purpose:** the Owner creates accounts and resets passwords with a **temporary password**. The person must choose their own before using anything else.
- **Who:** anyone whose account has a temporary password (the only page they can open, besides logging out).
- **What's on it:**
  - current (temporary) password;
  - new password, twice;
  - the password rules (length, not too common, not like the username).
- **Rules:** the server checks the rules and shows field errors. Success returns a fresh token pair and goes to Home.
- **APIs:** `POST auth/change-password/`.

#### Page 3: My profile (`/profile`)
- **Purpose:** see and edit my own details, change my password, see what I'm allowed to do.
- **Who:** everyone.
- **What's on it:**
  - username and role (read only);
  - first name, last name, email, phone (editable);
  - "Change password";
  - "What I can do": my permission codes with their labels, grouped (Sales, Master data …), from the catalogue.
- **What you can do:**
  - save details;
  - change password (asks for the current one);
  - log out.
- **APIs:** `GET/PATCH auth/profile/`, `POST auth/change-password/`, `GET auth/permissions/` (labels), `POST auth/logout/`.

### 6.2 Home

#### Page 4: Dashboard (`/`)
- **Purpose:** the first screen after login. It shows what needs attention today, by role.
- **Who:** everyone. Each card appears only with its permission.
- **What's on it, by card:**

| Card | Needs | Source | Status |
|---|---|---|---|
| **Start a bill** (big button) + **Held bills (n)** | billing | `GET sales/carts/?status=HELD` | ✅ |
| **Money owed:** total outstanding, total overdue, number of customers | `payments.record` or `sales.view_history` | `GET sales/outstanding/` | ✅ |
| **Top 5 who owe**, with overdue in red, each linking to Collect payment | same | `GET sales/outstanding/` | ✅ |
| **Today's sales:** total, number of bills, counter vs wholesale, cash vs UPI vs credit, payments collected today, cancellations | `reports.today` | `reports/today/` | ✅ |
| **Sales by hour today** (bar chart) | `reports.today` | same | ✅ |
| **Last 7 days** (bar chart of daily sales) | `reports.sales` | `reports/sales-by-day/` | ✅ |

- **Employee:** a simple welcome with links to Products (and to Production/Stock later).
- **Charts:**
  - sales by hour: a bar chart, one bar per hour the shop is open;
  - payment mix: a donut (cash / UPI / credit);
  - last 7 days: bars.
- **Phone:** cards stack; charts keep full width.

### 6.3 Billing

#### Page 5: Billing screen (`/billing`), the most important page
- **Purpose:** make a bill quickly: counter (walk-in) bills at retail prices, and wholesale bills at wholesale prices, paid or on credit.
- **Who:**
  - `sales.counter_bill` for walk-in bills;
  - `sales.wholesale_invoice` for wholesale bills.
  Default: Owner, Manager and Cashier.

**Layout on the shop PC** (the sidebar folds away):

```
┌───────────────────────────────────────────────┬──────────────────────────────┐
│ [Search products… (F2)]      Bill 1 | Bill 2 + │ Customer: Walk-in ▾ (F4)     │
│ [Puffs] [Cakes] [Breads] [Snacks]  ← tabs      │ ──────────────────────────── │
│ ┌────────┐ ┌────────┐ ┌────────┐ ┌────────┐     │ Egg Puff      2 pcs   30.00  │
│ │Egg Puff│ │Veg Puff│ │Chicken │ │ ...    │     │ Tea Cake 0.347 kg   124.92  │
│ │ ₹15.00 │ │ ₹12.00 │ │ ₹20.00 │ │        │     │ ...                          │
│ └────────┘ └────────┘ └────────┘ └────────┘     │ ──────────────────────────── │
│ Cakes: Plum Cake ₹480/kg · 250 g ₹130 ·        │ Subtotal            154.92   │
│        500 g ₹250 · 1 kg ₹480                  │ Discount (0.00 %)     0.00   │
│                                                │ TOTAL            ₹154.92     │
│                                                │ [Hold F8] [Clear]  [PAY F9]  │
└───────────────────────────────────────────────┴──────────────────────────────┘
```

**What's on it**
- **Product area:**
  - the category tabs in the shop's order;
  - a product grid with the name, the **price for this bill's customer** and the unit;
  - fixed-weight packs (Plum Cake 250 g / 500 g / 1 kg) shown right after their weighed product;
  - a search box that finds products by name or code as you type.
- **Cart area:**
  - the **customer picker**: Walk-in by default, or a wholesale customer searched by name, phone or code. A wholesale customer shows their credit status badge, outstanding amount, and any hold reason;
  - the lines: product, quantity, price, line discount, line amount;
  - the bill discount;
  - the totals: subtotal, discounts with the **discount % against the 2 % limit**, and a large grand total;
  - any **credit warnings preview** for a wholesale customer.
- **Bill tabs** (Bill 1, Bill 2 …): the counter can keep a few bills open at once (e.g. a customer went to fetch more items). Each tab is one server cart.

**What you can do**
- **Add a product:**
  - click a piece product (PCS) → +1 each click;
  - click a weighed product (KG) → a **weight dialog**: type kg (`0.347`) or grams (`347 g`), and the line amount is shown as the server prices it;
  - click a pack → +1 pack (packs are pieces, never weighed).
  - **From the keyboard:** F2, type part of the name, then Enter. Most bills never need the mouse.
- **Change a line:**
  - +/−, or type a quantity;
  - line discount (% or ₹);
  - remove.
- **Change the customer:** the cart is **re-priced by the server** (retail ↔ wholesale). If some products aren't sold to the new customer, the server lists them (`CART_HAS_UNAVAILABLE_ITEMS`) and the screen asks to remove them first.
- **Bill discount** (% or ₹).
- **Other actions:**
  - **Hold** with a label (e.g. "Blue shirt", "Hotel Sagar order");
  - **Clear** all lines;
  - **Discard** the bill (no number is used).
- **Pay** (Checkout dialog):
  - **Walk-in:** Cash or UPI.
    - Cash: optional "amount given", with quick buttons (exact, ₹200, ₹500, ₹2000), and the **change to return** in large text.
    - UPI: "Payment received" confirmation.
  - **Wholesale:** Paid now (Cash / UPI) **or** On credit (due tomorrow).
  - **On credit with warnings** (overdue, over limit, on hold, cash customer), the server answers `409 CREDIT_WARNINGS_NOT_ACKNOWLEDGED`. The dialog then:
    - lists each warning in plain words, with a tick box for those that need acknowledging;
    - offers **"Bill on credit anyway"**, which sends again with the ticked codes;
    - offers "Back", which leaves the cart unchanged.
    Credit **never blocks**: the cashier decides.
  - **Success panel:**
    - the bill number (`CB260000042` / `WS260000007`), the total and the change;
    - **New bill** (Enter);
    - **View bill**;
    - **Print** (F10, page 31). With "Print automatically after each bill" switched on for this PC, it prints by itself.
- **Keyboard** for the counter PC:

| Key | Action |
|---|---|
| F2 | Search products |
| ↑ ↓ then Enter | Add the highlighted product |
| + / − | Change the selected line's quantity |
| Delete | Remove the selected line |
| F4 | Change the customer |
| F8 | Hold the bill |
| F9 | Pay |
| F10 | Print the bill just made |
| Esc | Close the dialog |

**Rules and messages**
- **The server prices everything:**
  - every change sends one request, and the reply (the whole cart with totals) replaces what is on screen;
  - a small spinner shows while it is saving, and the totals never show a local guess.
- **Discounts:**
  - over 2 % needs `sales.discount_above_limit`: the totals turn red ("Discount 3.10 % is above the 2 % limit") and Pay is disabled for people without it;
  - the server also refuses (`DISCOUNT_ABOVE_LIMIT`).
- **Unavailable lines** (a product deactivated since it was added) are shown in red with the server's reason and must be removed before paying.
- **Walk-in bills** are always paid; the On credit option is not shown.
- **Safe to retry:** paying twice for the same cart returns the same bill, never a second one. If the network drops during Pay, the dialog says "Checking…" and asks again.
- **Surviving a reload:** the open carts' ids are remembered on this PC (`localStorage`), so a browser reload brings them back. A cart that has since been checked out or discarded is dropped.
- **Product list freshness:** it is cached and refreshed when the screen regains focus, so a price change shows on the next bill.
- **No products yet:** a message, with a link to Products for people who can add them.

**APIs**
- `GET catalog/products/screen/?channel=retail|wholesale`
- `GET customers/?search=`, `GET customers/walk-in/`
- `POST sales/carts/`, `GET/PATCH sales/carts/{id}/`
- `POST sales/carts/{id}/items/`, `PATCH/DELETE sales/carts/{id}/items/{item_id}/`
- `POST sales/carts/{id}/clear/`, `discard/`, `checkout/`

**Phone/tablet:**
- Tablet: the same two-column layout.
- Phone: products on one screen and a sticky "Cart (3) ₹154.92" bar that opens the cart. The counter is expected to use the PC.

**As built:**
- The sidebar folds away on this screen; the menu opens from the top bar's menu button.
- A fresh bill has no cart on the server until the first product or customer is chosen, so opening the screen never leaves empty carts behind. Bill tabs: up to 6 per PC.
- Quick presses add up: pressing + three times before the replies come back asks for +3, not +1. + / − / Delete also work from the product search box while it is empty (F2, name, Enter, then + +).
- Resume (Held bills page, Home's held-bills card) and "Bill again" (bill details) add the cart to this PC's tabs, then open the screen.
- If a typed customer search hasn't caught up yet, Enter looks up exactly what was typed before choosing.
- Printing (F10, the Print buttons) says "not set up yet" until page 31 is built.
- Messages (toasts) appear top right, under the top bar, so they never cover Pay or the "Mark paid" bars.

#### Page 6: Held bills (`/billing/held`)
- **Purpose:** find a bill put on hold at any counter and carry on with it.
- **Who:** same as billing.
- **What's on it:** open and held carts, newest first, each showing:
  - label;
  - customer;
  - number of items;
  - total;
  - who made it;
  - how long ago.
  Filters: Held / Open, Mine only.
- **What you can do:**
  - **Resume** (opens it as a tab on the billing screen and sets it back to OPEN);
  - **Discard**, with a confirmation.
- **Also:** the page refreshes every 30 seconds and when the window regains focus. The top bar's "Held bills (n)" badge uses the same data.
- **APIs:** `GET sales/carts/?status=HELD` (and `OPEN`, `mine`), `PATCH sales/carts/{id}/` (`status: OPEN`), `POST sales/carts/{id}/discard/`.

#### Page 7: Bills (`/bills`)
- **Purpose:** find any bill: today's at the counter, or any date for the Owner.
- **Who:**
  - Owner and Manager see **all** bills (`sales.view_history`);
  - a Cashier sees today's bills, all unpaid bills and bills whose payment changed today. A small note says so.
- **What's on it:**
  - a table with: bill number, date and time, customer, channel (Counter / Wholesale), total, a payment badge (**Paid · Cash**, **Paid · UPI**, **Credit · due 23 Nov**, **Overdue**) and a status badge (**Cancelled** in grey);
  - **filters:**
    - date range (default: today, with presets: Today, Yesterday, This week, This month, This financial year, Custom);
    - customer;
    - channel;
    - payment status and mode;
    - cancelled or not;
    - overdue only;
  - search by bill number.
- **What you can do:**
  - open a bill (page 8);
  - tick several **unpaid bills of one customer** → "Mark paid" (same dialog as page 12).
- **APIs:** `GET sales/invoices/` (filters `date_from`, `date_to`, `customer`, `channel`, `payment_status`, `payment_mode`, `status`, `overdue`, `number`, `search`, `ordering`).
- **Phone:** cards with the number, customer, total and badges.

#### Page 8: Bill details (`/bills/:id`)
- **Purpose:** everything about one bill, and the actions on it.
- **Who:** same as Bills. Each action needs its own permission.
- **What's on it:**
  - **header:** bill number, date and time, who made it, channel, and status badges;
  - **customer** as printed on the bill (name, phone, address copied at checkout), with a link to the customer;
  - **lines:** product, quantity with unit, price, amount, line discount, share of the bill discount, net amount;
  - **totals:** subtotal, discounts (with %), grand total;
  - **payment:**
    - status;
    - mode;
    - paid on;
    - amount given and change;
    - who last changed the payment, and when;
    - the due date, and "Overdue by N days" when it applies;
  - **credit warnings** acknowledged at checkout, and the note;
  - **if cancelled:** a grey banner "Cancelled on … by … : reason", with a link to the credit note and the refund (₹ and mode).
- **What you can do** (each button only with its permission, and only when it makes sense):

| Action | When | Dialog | Needs |
|---|---|---|---|
| **Mark paid** | Credit bill, not cancelled | Cash / UPI, paid on (today by default, not before the bill date) | `payments.record` |
| **Undo paid** | Paid wholesale bill, not cancelled | Reason (3–200 characters): "This goes back to credit and is recorded in the audit log" | `payments.void` |
| **Cancel bill** | Not cancelled | Reason. For a paid bill: "Give back ₹154.92 by Cash / UPI" (defaults to how it was paid). For a credit bill: "₹120.00 will no longer be owed". Confirm with the amount shown | `sales.cancel_invoice` |
| **Bill again** | Any | Starts a new cart with the same customer and items (current prices), e.g. to re-make a wrong bill after cancelling it | billing |
| **Print** | Any | Prints the bill again, marked **REPRINT** (page 31); choose receipt or A4 | billing |

- **Messages:**
  - the server's errors (`ALREADY_PAID`, `NOT_PAID`, `INVOICE_CANCELLED`, `INVALID_PAID_DATE`, `REFUND_MODE_REQUIRED`) are shown in the dialog;
  - after a cancel, the page shows the new credit note number.
- **APIs:** `GET sales/invoices/{id}/`, `POST sales/invoices/{id}/mark-paid/`, `undo-paid/`, `cancel/`.

#### Page 9: Credit notes (`/credit-notes`)
- **Purpose:** the list of cancelled bills and money given back. Useful when counting the cash drawer.
- **Who:** same as Bills (a Cashier sees today's).
- **What's on it:** a table with:
  - credit note number (`CN260000003`), date;
  - the cancelled bill's number (link);
  - customer;
  - amount;
  - "was paid / was on credit";
  - refund (₹ and Cash / UPI / nothing);
  - reason;
  - who cancelled it.
  Filters: date range, customer, refund mode, was paid / credit; search by number, bill number or customer.
- **APIs:** `GET sales/credit-notes/`.

#### Page 10: Credit note details (`/credit-notes/:id`)
- **Purpose:** one credit note in full.
- **What's on it:**
  - the header: number, date, who, reason;
  - the customer copy;
  - the lines (copied from the bill);
  - amount, refund mode and refund amount;
  - a link to the cancelled bill.
  Read only: credit notes never change.
- **What you can do:** **Print** (receipt or A4, page 31), e.g. to give the customer proof of the refund.
- **APIs:** `GET sales/credit-notes/{id}/`.

#### Page 11: Outstanding: who owes money (`/outstanding`)
- **Purpose:** the list of wholesale customers with unpaid bills. This is where collection starts each morning.
- **Who:** `payments.record` or `sales.view_history` (Owner, Manager, Cashier).
- **What's on it:**
  - **summary cards:** total outstanding, total overdue, number of customers, the as-of date;
  - **table**, biggest first, one row per customer:
    - customer (name, code), phone with a **tap-to-call** link on phones;
    - outstanding, overdue (red);
    - unpaid bills, overdue bills;
    - oldest due date and "N days overdue";
    - a **Collect** button;
  - "Overdue only" switch and sorting by amount or by oldest due date. These work **on the page**: the server sends the whole list at once (about 35 customers at most), unpaged.
- **Charts:** "Who owes the most": a horizontal bar chart of the top 10 customers. Each bar is split into **overdue** (red) and **not yet due** (amber). Tapping a bar opens Collect payment.
- **APIs:** `GET sales/outstanding/`.

#### Page 12: Collect payment for one customer (`/outstanding/:customerId`)
- **Purpose:** the customer comes in (or is visited) and pays. Mark their bills paid in one go.
- **Who:** `payments.record` (Owner, Manager, Cashier). `sales.view_history` can view the page without the Mark paid action.
- **What's on it:**
  - **customer header:** name, phone, credit status badge, hold reason, and a **Directions** link (section 10);
  - **the unpaid bills, oldest first:** number, date, due date, "overdue N days", total, each with a tick box;
  - **totals:** total owed and overdue;
  - **a sticky footer:** "Selected: 3 bills · ₹1,080.00".
- **What you can do:**
  - tick bills (**all** ticked by default; "Select overdue only" button);
  - choose **Cash or UPI**;
  - set "Paid on" (today by default);
  - press **"Mark 3 bills paid: ₹1,080.00"**;
  - open any bill.
  Afterwards the list refreshes and a green message confirms. Undoing a mistake is on the bill page (page 8).
- **Rules:**
  - bills are paid **in full only**; the page never offers to type a part amount;
  - all the ticked bills must belong to this one customer (the server refuses `MIXED_CUSTOMERS` anyway);
  - all or nothing: if one bill fails (e.g. someone else just marked it paid), nothing is saved and the message names it.
- **APIs:** `GET sales/outstanding/{customer_id}/`, `POST sales/invoices/mark-paid/` (several), `POST sales/invoices/{id}/mark-paid/` (one).

#### Page 13: Bill numbers (`/bill-numbers`)
- **Purpose:** check the numbering: which number comes next, how many bills this financial year, and which numbers were used on given dates.
- **Who:** `sales.view_history` (Owner, Manager).
- **What's on it:**
  - **This financial year:** a small table, one row each for Counter bills (CB), Wholesale bills (WS) and Credit notes (CN), with:
    - financial year (2026-27);
    - numbers used;
    - last number;
    - next number.
    A note says "Numbers restart at 0000001 every 1 April and never have gaps."
  - **Numbers used** (asked for by the Owner): every bill and credit-note number in one list, with **filters**:
    - type: All, Counter bills (CB), Wholesale bills (WS), Credit notes (CN);
    - dates: the same presets as Bills (default: this month) or custom dates;
    - search: part of a number or a customer's name;
    - sort: newest first, oldest first, or by number.
    Above the list, one card per type: how many numbers were used on those dates, and the first and last one (e.g. "36 numbers · CB260000725 → CB260000760"). Each row: number (opens the bill or credit note), type, date and time, customer, amount, and for a cancelled bill "Cancelled by CN…" (for a credit note: "Cancels CB…").
- **APIs:** `GET sales/sequences/`, `GET sales/sequences/documents/` (added for this page).

### 6.4 Customers

#### Page 14: Customers (`/customers`)
- **Purpose:** the list of wholesale customers (the walk-in customer is left out).
- **Who:** `customers.view` (Owner, Manager, Cashier). Add, import and export-template need `customers.manage`.
- **What's on it:**
  - **one row per customer:**
    - code, name, contact person;
    - phone (tap to call);
    - address (first line);
    - a **map pin button**: a pop-up with the small map (section 10) and a **Directions** link;
    - outstanding, credit limit;
    - a **credit status badge** (On hold, Overdue, Over limit, Near limit, Cash customer, OK);
    - active or inactive;
  - **search:** name, phone, code or contact;
  - **filters:** credit status, on hold, active;
  - **sort:** name, outstanding, credit limit, newest.
- **What you can do:**
  - **Add customer** (page 15);
  - **Import** (page 17);
  - **Export CSV**;
  - **Download template**;
  - open a customer (page 16).
- **APIs:** `GET customers/`, `GET customers/export/`, `GET customers/import-template/`.
- **Phone:** cards with name, phone (call), map button, outstanding and badge. This is the page an Owner uses on the road.

#### Page 15: Add / edit customer (`/customers/new`, `/customers/:id/edit`)
- **Purpose:** add a wholesale customer with **name, phone, text address and map location** (all required), or edit one.
- **Who:** `customers.manage` (Owner, Manager).
- **What's on it:**
  1. **Details:**
     - name (must be unique);
     - phone (10 digits; `+91`, spaces and a leading 0 are fine, the server cleans them);
     - alternative phone;
     - contact person;
     - notes.
  2. **Address:** a text box (required).
  3. **Map location** (required), three ways, as separate buttons or tabs:
     - **"Use my current location"**, for standing at the customer's shop with a phone (**the usual way**, as you decided). The browser asks permission, reads the GPS and fills latitude and longitude, with the accuracy shown ("± 12 m"). *This needs HTTPS, and the phone must reach the shop server from outside the shop: see section 11, item 3.*
     - **"Paste a Google Maps link"**: paste the link from the browser's address bar, or the "12.975526, 77.606934" text Google Maps shows when you long-press a place. It is sent as `map_link`; the server reads the coordinates. Short share links (`maps.app.goo.gl/...`) don't contain them: the server's message says how to get them, and the page repeats it next to the box.
     - **"Type the coordinates"**: latitude and longitude boxes.
     Once a location is set, the **small map** (section 10) shows the pin. To correct it, **drag the pin** or click the right spot, and the numbers update. A GPS reading also shows its accuracy circle. This lets the person confirm the place before saving.
  4. **Credit limit** (new customers only; 0 = normally pays cash). Later changes go through "Credit settings" on page 16, which needs a reason.
- **Rules and messages:**
  - field errors from the server go under their fields. Missing location → "A wholesale customer needs a map location …" on the location section. `INVALID_LOCATION` and `MAP_LINK_NO_COORDINATES` also show there;
  - **warnings after saving** (the customer *is* saved):
    - `POSSIBLE_DUPLICATE`: "Another customer has the same phone", with links to them;
    - `LOCATION_OUTSIDE_INDIA`: "This location is outside India. Latitude and longitude swapped?", with an **Edit location** button;
  - **editing** can't clear the address or the location (the server refuses), so the form has no "remove location" option;
  - **the walk-in customer** can only be renamed, so its form shows just the name.
- **APIs:** `POST customers/`, `PATCH customers/{id}/`.
- **Phone:** one column, big inputs, the location buttons at the top of their section.

**As built:**
- Name, phone, address and (for a new customer) the location are checked on the page first, so everything missing is shown at once; every other rule is the server's.
- Until the shop's map file is installed (section 10), the small map is replaced by a preview: the pin's numbers, the GPS accuracy, a **Check on Google Maps** link (a plain link, opened by the person) and, for a place outside India, a **Swap them** button. Dragging the pin comes with the map.
- A pasted link is read on the page too (the same patterns as the server) for the preview; a short `maps.app.goo.gl` link is explained before saving. The link is still sent as `map_link`.
- "Use my current location" needs a secure connection: it works on the shop PC (`localhost`) and over HTTPS (section 11, item 3); elsewhere the page says so and offers the other two ways.
- Editing keeps the saved location unless **Change location** is pressed. The Customers list has an **Edit** button on each row (Owner, Manager) until the customer details page (16) is built.
- Saved with warnings → a "Customer added" panel lists them: the customers with the same phone (links), or **Edit location** for a place outside India.

#### Page 16: Customer details and account (`/customers/:id`)
- **Purpose:** everything about one customer:
  - contact and location;
  - credit;
  - **money owed**;
  - **every item they have bought**;
  - **what they bought on each day**.
- **Who:**
  - Overview and Unpaid bills tabs: `customers.view` (Owner, Manager, Cashier);
  - **Items bought** and **Day by day** tabs: `customers.view` **and** `sales.view_history`, so **Owner and Manager** only. For a cashier these tabs are not shown.
- **Header:**
  - name, code;
  - active badge;
  - credit status badge;
  - phone (call) and alternative phone;
  - address;
  - a **small map** with the customer's pin (section 10), plus a **Directions** link that opens the phone's maps app.
  **Buttons:**
  - **New bill for this customer** (billing with this customer picked);
  - **Collect payment** (page 12);
  - **Edit** (page 15);
  - **Credit settings**;
  - **Deactivate / Activate**.

**Tab 1: Overview** (everyone with `customers.view`)
- Contact details and notes.
- **Credit card:**
  - limit, outstanding, available;
  - a utilisation bar (e.g. 84 %);
  - overdue and oldest overdue date;
  - "Credit bills are due the next day";
  - hold on/off with its reason.
- **Credit settings** dialog (`customers.manage`):
  - new limit and/or hold on/off with a hold reason;
  - a **reason for the change** (required, kept in the audit log);
  - a warning if the new limit is below what they already owe (`LIMIT_BELOW_OUTSTANDING`, allowed).
- **Deactivate** is refused while they owe money (`CUSTOMER_HAS_DUES`, showing the amount).
- **APIs:** `GET customers/{id}/`, `GET/PATCH customers/{id}/credit/`, `POST customers/{id}/deactivate/`, `activate/`.

**Tab 2: Unpaid bills** (`payments.record` or `sales.view_history`)
- The same bills as Collect payment, read-only, with a "Collect payment" button.
- **APIs:** `GET sales/outstanding/{customer_id}/`.

**Tab 3: Items bought** (Owner, Manager)
- **Date filter** at the top, shared with tab 4:
  - presets: This month, Last month, Last 3 months, This financial year, **All time** (default);
  - Custom from / to.
- **Account summary cards:**
  - **Owes now:** ₹1,080.00, with overdue ₹120.00. *Always as of today, whatever dates are chosen*; a small note says so.
  - Unpaid bills and oldest due date.
  - **In this period:**
    - bills;
    - amount bought;
    - of which paid;
    - of which still unpaid;
    - cancelled bills;
    - first and last purchase date.
- **Items table**, one row per product:
  - product name and code;
  - **total quantity** in its own unit ("250 pcs", "18.500 kg"). Plum cake packs have **their own rows**, never added into kg;
  - number of bills;
  - amount (net of discounts);
  - average price;
  - first and last bought.
  Sort: amount (default), quantity, name, last bought.
- **Charts:**
  - **"What they buy"**: a horizontal bar chart of the top 10 products by amount;
  - **"Paid vs unpaid"**: a donut for the period (paid / unpaid amounts).
- **APIs:** `GET customers/{id}/account/?date_from=&date_to=&ordering=`.

**Tab 4: Day by day** (Owner, Manager)
- **Chart: "Purchases per day"**, a bar chart of each day's amount split into paid (green) and unpaid (amber), for the chosen period. Days without bills are shown as gaps at 0, so quiet days are visible.
  - The endpoint gives up to 366 days per page, so periods up to a year are drawn in full.
  - Longer periods draw the latest 366 days, with a note (or monthly bars if the backend adds a monthly summary; see section 11).
- **List of days, newest first.** Each day is a card with:
  - the date;
  - bills count;
  - amount, paid, unpaid;
  - cancelled count.
  Expanding a day shows:
  - **its bills:** number (link), time, total, payment badge. **Cancelled bills are shown in grey, marked "Cancelled", with the credit note number**;
  - **its items:** product, quantity, amount (cancelled bills left out).
- **"Jump to a date"** opens that one day (`?date=`). **"Load older days"** at the bottom follows the `next` link.
- **Totals** for the whole period stay at the top while scrolling.
- **APIs:** `GET customers/{id}/purchases/?date_from=&date_to=&date=&page=&page_size=`.

- **Errors on this page:**
  - the walk-in customer has no account: its page shows only the name, and a note that counter sales are anonymous (the server answers `409 WALK_IN_CUSTOMER`);
  - an unknown id → page 30 (Not found).
- **Phone:**
  - tabs become a scrollable tab bar;
  - the items table becomes cards;
  - charts keep full width.

#### Page 17: Import customers (CSV) (`/customers/import`)
- **Purpose:** load many customers at once from Excel (e.g. the first 30–35 at go-live).
- **Who:** `customers.manage` (Owner, Manager).
- **How it works** (the same 3-step page as Import products):
  1. **Get the template:**
     - download it;
     - it explains the columns: name, phone, address, **latitude, longitude** (or **map_link** when the numbers are blank), credit limit, etc.;
     - Excel's "Save as CSV UTF-8" is fine.
  2. **Check:**
     - choose the file;
     - the server does a **dry run**;
     - the page shows the report: counts (new, updated, unchanged, errors) and a table of rows, each with the line number, what will happen, and **the errors per column** (e.g. line 7: "No coordinates found in this link").
  3. **Import:** enabled only when there are no errors. It saves **all rows or none**, then shows the final counts.
- **APIs:** `GET customers/import-template/`, `POST customers/import/` (multipart, `dry_run` true then false).

### 6.5 Products

#### Page 18: Products (`/products`)
- **Purpose:** all products with both prices: the shop's price list.
- **Who:** `catalog.view` (everyone). Add, bulk price change and import need `catalog.manage` (Owner, Manager).
- **What's on it:**
  - **one row per product:**
    - code, name, category;
    - unit (pcs / kg);
    - retail price, wholesale price;
    - sold at the counter / to wholesale (ticks);
    - a pack badge ("500 g pack of Plum Cake");
    - active or inactive;
  - **search:** name or code;
  - **filters:** category, unit, active, counter / wholesale, packs only, price range;
  - **sort:** name, category, price.
- **What you can do:**
  - **Add product**;
  - **Bulk price change**;
  - **Import**;
  - **Export CSV**, including "**Wholesale rate card**" (only products sold wholesale);
  - **Download template**;
  - open a product.
- **APIs:** `GET catalog/products/`, `GET catalog/products/export/`, `GET catalog/products/import-template/`.
- **Phone:** cards; useful for checking a price.

#### Page 19: Add / edit product (`/products/new`, `/products/:id/edit`)
- **Purpose:** add or change a product or a fixed-weight pack.
- **Who:** `catalog.manage` (Owner, Manager).
- **What's on it:**
  - name (unique);
  - category;
  - **unit** (Pieces / Kg). Weighed products are priced per kg;
  - **sold at the counter** (with retail price) and **sold to wholesale** (with wholesale price). At least one must be on; the price is required for each one that is on;
  - "Made in our kitchen" (vs bought and resold);
  - description;
  - **"This is a fixed-weight pack"** switch, which shows:
    - **pack of** (choose a weighed product, e.g. Plum Cake);
    - **pack weight**, with presets 250 g / 500 g / 1 kg.
    A pack is always sold by the piece.
- **Rules and messages:**
  - the code is given automatically;
  - warning `WHOLESALE_ABOVE_RETAIL` (saved anyway);
  - on edit, the **unit is locked** once the product is on a bill (the server refuses with `UNIT_LOCKED_BY_INVOICES`; the field shows a lock and the reason);
  - price changes are kept in the audit log, and the page says so.
- **APIs:** `POST catalog/products/`, `PATCH catalog/products/{id}/`, `GET catalog/categories/`, `GET catalog/units/`.

#### Page 20: Product details (`/products/:id`)
- **Purpose:** one product in full.
- **Who:** `catalog.view`.
- **What's on it:**
  - all fields, both prices;
  - for a weighed product: **its packs** (250 g / 500 g / 1 kg with their prices), with "Add a pack" (pre-fills page 19);
  - for a pack: a link to its weighed product;
  - "Price history": a link to the audit log filtered to this product (Owner only).
- **What you can do:**
  - **Edit**;
  - **Deactivate / Activate**. Deactivating a weighed product whose packs are still on sale gives the warning `PACKS_STILL_ACTIVE`, with links to them.
- **APIs:** `GET catalog/products/{id}/`, `POST catalog/products/{id}/deactivate/`, `activate/`.

#### Page 21: Bulk price change (`/products/bulk-price`)
- **Purpose:** change many prices at once, e.g. "all cakes +5 % wholesale, rounded to ₹1".
- **Who:** `catalog.manage` (Owner, Manager).
- **What's on it:**
  1. **Which products:** all, one category, or picked products (tick list); include inactive or not.
  2. **Which price:** retail, wholesale or both.
  3. **Change:** by % or by ₹ (negative lowers).
  4. **Round to:** ₹0.01, ₹0.50, ₹1, ₹5 or ₹10.
  5. **Preview** (server dry run): a table of product, which price, old → new, difference. Count at the top.
  6. **Apply:** a confirmation with the count, then the saved result.
- **APIs:** `POST catalog/products/bulk-price-update/` (`dry_run: true`, then `false`).

#### Page 22: Import products (CSV) (`/products/import`)
- **Purpose:** load the shop's paper product list once, and later update prices from Excel.
- **Who:** `catalog.manage`.
- **How it works:** the same three steps as page 17 (template → check with a dry run → import all or nothing). The report shows products and categories that will be created, rows that will change, and errors per column.
- **APIs:** `GET catalog/products/import-template/`, `POST catalog/products/import/`.

#### Page 23: Categories (`/categories`)
- **Purpose:** the category tabs of the billing screen, and their order.
- **Who:** view `catalog.view`; changes `catalog.manage`.
- **What's on it:** categories **in tab order**, with product counts (active / total) and active or inactive.
- **What you can do:**
  - **add** (dialog);
  - **rename** (dialog);
  - **reorder** by dragging (or ↑ ↓ buttons, for keyboard users and phones). The new order is saved in one call;
  - **deactivate** (refused while it has active products, `CATEGORY_IN_USE`, with a link to them) / **activate**.
- **APIs:** `GET/POST catalog/categories/`, `PATCH catalog/categories/{id}/`, `POST catalog/categories/reorder/`, `deactivate/`, `activate/`.

#### Page 24: Units (`/units`)
- **Purpose:** the units of sale (pcs, kg; boxes later).
- **Who:** view `catalog.view`; changes `catalog.manage`.
- **What's on it:**
  - code, name, symbol;
  - whole numbers or decimals (and how many);
  - number of products;
  - active or inactive.
- **What you can do:**
  - add;
  - edit name and symbol. The decimal rules are locked once products use the unit (`UNIT_RULES_LOCKED`);
  - deactivate (refused while active products use it, `UNIT_IN_USE`) / activate.
- **APIs:** `GET/POST catalog/units/`, `PATCH catalog/units/{id}/`, `deactivate/`, `activate/`.

### 6.6 Administration (Owner)

#### Page 25: Staff (`/staff`)
- **Purpose:** everyone who can log in.
- **Who:** `users.manage` (Owner only).
- **What's on it:**
  - **one row per account:**
    - name, username;
    - role badge;
    - phone;
    - active / inactive;
    - **Locked** (too many wrong passwords);
    - **Must change password**;
    - last login;
  - **filters:** role, active, locked, must change password, joined between;
  - search.
- **What you can do:** **Add staff member** (page 26), open one (page 27).
- **APIs:** `GET users/`.

#### Page 26: Add staff member (`/staff/new`)
- **Purpose:** create an account for a new person.
- **Who:** `users.manage` (Owner).
- **What's on it:**
  - username;
  - first name, last name, phone, email;
  - **role** (Employee by default; only an Owner can create another Owner);
  - a **temporary password**, with a "Generate" button and a copy button.
  After saving: "Give this password to Ravi. He will choose his own at first login."
- **APIs:** `POST auth/signup/`.

#### Page 27: Staff member details (`/staff/:id`)
- **Purpose:** see and manage one account.
- **Who:** `users.manage` (Owner).
- **What's on it:**
  - the details and role;
  - status: active, locked until, must change password;
  - last login and date joined;
  - "Recent activity": their latest audit entries, with a link to the audit log filtered to them.
- **What you can do:**
  - **Edit** details and **change role**;
  - **Reset password** (sets a temporary password; ends all their sessions);
  - **Unlock**;
  - **Deactivate** (a reason is required; ends their sessions) / **Activate**.
- **Rules:** the server refuses with `CANNOT_MODIFY_SELF`, `LAST_OWNER` or `OWNER_ONLY`. The page hides those buttons where it can, e.g. no "Deactivate" on your own account, and explains why.
- **APIs:** `GET/PATCH users/{id}/`, `POST auth/forgot-password/` (reset), `POST users/{id}/unlock/`, `deactivate/`, `activate/`.

#### Page 28: Roles & permissions (`/roles`)
- **Purpose:** decide what each role may do, e.g. let cashiers see bill history, or give managers cost access later.
- **Who:** `roles.manage` (Owner).
- **What's on it:**
  - a **grid**: permissions down the side, grouped (Administration, Sales, Master data, Inventory & production, Money insight), and the roles across the top (Owner, Manager, Cashier, Employee);
  - each cell is a **switch**:
    - the Owner column is always on and can't change;
    - Owner-only permissions (🔒) show a lock;
    - switches that differ from the role's default are highlighted ("changed"), with "back to default" per switch and **"Reset role"** per column;
  - each permission shows its plain-language label.
- **Rules:**
  - saving sends only the changed switches;
  - the change applies to those people on their next action (their menus update within minutes, section 2.1);
  - every change is in the audit log.
- **APIs:** `GET roles/`, `PATCH roles/{role}/`, `POST roles/{role}/reset/`, `GET auth/permissions/`.

#### Page 29: Audit log (`/audit-log`)
- **Purpose:** who did what, and when: bills, payments, cancellations, price and credit changes, logins, staff changes.
- **Who:** `audit.view` (Owner).
- **What's on it:**
  - a table, newest first: date and time, **who**, **action** in plain words ("Marked bill WS260000007 paid (UPI)"), what it was done to, success or denied;
  - **filters:**
    - date range;
    - person;
    - area (action prefix: bills, payments, customers, products, users, logins …);
    - action;
    - result;
    - target (e.g. a bill or a customer);
  - search.
- **Details drawer** (click a row):
  - **changes as old → new** (e.g. credit limit ₹5,000.00 → ₹8,000.00);
  - the reason;
  - extra details;
  - IP address and request id.
- **Linked from:** product price history, staff activity, and a bill's history.
- **APIs:** `GET audit-logs/`, `GET audit-logs/{id}/`.

### 6.7 System pages

#### Page 30: Not allowed / Not found
- **Not allowed:** "You don't have permission for this page (needs: *See bills from before today*). Ask the Owner." with a Home button. Shown for routes the person's permissions don't cover, and for a 403 from the server.
- **Not found:** for unknown addresses and records (e.g. a bill id that doesn't exist).
- **Offline bar** (not a page): shown on every page when the server can't be reached (section 2.3).

### 6.8 Printing

#### Page 31: Print bill / credit note (`/print/bills/:id`, `/print/credit-notes/:id`)
- **Purpose:** print a bill at the counter (80 mm receipt) or on A4, straight from the browser, **until the backend's PDF feature replaces it**. Section 9 has the details.
- **Who:** anyone who can see the bill or credit note (Owner, Manager, Cashier).
- **What's on it:** the printable layout only (no menus), in the chosen paper size (`?paper=receipt|a4`), marked REPRINT when printed again (`?copy=reprint`).
- **How it's used:** nobody opens this page by hand. **Print** buttons load it in a hidden frame and open the print dialog:
  - the billing success panel (F10, or automatically);
  - the bill details page;
  - the credit note page.
- **APIs:** `GET sales/invoices/{id}/`, `GET sales/credit-notes/{id}/`.

### 6.9 Later pages (each waits for its backend feature)

These are planned so the navigation and design leave room for them. Each gets its own detailed section when its backend feature is planned.

| # | Page | What it will do | Waits for |
|---|---|---|---|
| 32 | **Reports** (`/reports/...`) | **Sales** by day / week / month / financial year (line and bar charts); **top sellers** by quantity or amount (bar chart, category filter); **daily collection** (cash / UPI / credit given / payments received, for counting the drawer at closing); **receivables ageing** (stacked bars by age); product quantities sold (pcs and kg separate). Profit reports come after production costing | The Reports feature (`reports.today`, `reports.sales`, `reports.profit`) |
| 33 | **Inventory** | Raw materials with stock and reorder level, purchases from suppliers, stock count corrections, low-stock list; stock trend charts | The Inventory feature |
| 34 | **Recipes and production** | Recipes with versions, production batches, product wastage; cost per unit (only with `costs.view`) | The Production feature |
| 35 | **Expenses** | Record shop expenses for profit and loss | The Expenses feature |
| 36 | **Business settings** | Shop name, address, phone and logo for bills and the app header. Until then they are set in one frontend file (`src/config/shop.ts`) | A BusinessProfile in the backend |

---

## 7. Shared components

Built once in `src/components/`, used by every page, all styled with Tailwind:

| Component | Used for |
|---|---|
| `AppShell`, `Sidebar`, `TopBar`, `BottomNav`, `OfflineBar` | Layout and navigation (section 4) |
| `Button`, `IconButton`, `Input`, `Textarea`, `Select`, `Switch`, `Checkbox`, `RadioCards` | Forms (48 px high, easy to hit with a mouse and on phones) |
| `Combobox` (search as you type) | Customer picker, product picker, category picker |
| `Dialog`, `ConfirmDialog`, `Drawer` | Mark paid, cancel, credit settings, audit details |
| `DataTable` + `Pagination` + `FilterBar` + `DateRangePicker` (with presets) | Every list; becomes cards on phones |
| `Badge` with fixed colours | **Paid** green · **Credit** amber · **Overdue** red · **Cancelled** grey · **On hold** purple · credit statuses |
| `Money`, `Quantity`, `DateText` | Consistent ₹ / pcs / kg / date display (section 2.4) |
| `QuantityInput`, `WeightDialog` | Pieces and weights on the billing screen (keyboard first) |
| `MoneyInput`, `DiscountInput` (% / ₹ toggle) | Prices and discounts |
| `LocationInput` (GPS · paste link · type) | Customer location (page 15) |
| `MapView`, `LocationPicker`, `DirectionsLink` | The small map and the draggable pin (section 10) |
| `ReceiptLayout`, `A4Layout`, `PrintSettingsDialog`, `printDocument()` | Printing (section 9) |
| `IdleGuard`, `IdleWarningDialog` | Signing out after 2 hours idle (section 2.8) |
| `WarningList`, `ErrorBox`, `Toast` | Server warnings and errors (section 2.3) |
| `ImportWizard` | CSV import pages 17 and 22 |
| `EmptyState`, `Skeleton`, `Spinner` | Loading and empty lists |
| `Can`, `RequirePermission` | Permission checks (section 2.2) |
| `StatCard` | Dashboard and account summary cards |

**Look and feel:**
- **white mouse pointers** everywhere (arrow, hand on anything clickable, text cursor in boxes, "not allowed"), with a thin dark outline so they show on the cream background;
- the sidebar in a lighter milk-chocolate brown (`--color-sidebar`);
- clean and high-contrast, readable at a busy counter;
- larger text for totals and the grand total;
- colour is never the only signal: badges also have words;
- **English only** (decided): the text is written directly in the components, with no translation library.

---

## 8. Charts (Recharts)

| Page | Chart | Type | Data |
|---|---|---|---|
| 4 Dashboard | Sales by hour today | Bar | `reports/today/` ✅ |
| 4 Dashboard | Payment mix today | Donut (Pie) | `reports/today/` ✅ |
| 4 Dashboard | Last 7 days | Bar | `reports/sales-by-day/` ✅ |
| 11 Outstanding | Who owes the most | Horizontal stacked bar (overdue / not yet due) | `sales/outstanding/` ✅ |
| 16 Customer → Items bought | What they buy (top 10 by amount) | Horizontal bar | `customers/{id}/account/` ✅ |
| 16 Customer → Items bought | Paid vs unpaid in the period | Donut | `customers/{id}/account/` ✅ |
| 16 Customer → Day by day | Purchases per day | Stacked bar (paid / unpaid) | `customers/{id}/purchases/` ✅ |
| 32 Reports (later) | Sales trends, top sellers, collection, ageing | Line, bar, stacked bar | Reports feature (⏳) |

**Chart rules** (in `src/charts/`, so every chart looks and behaves the same):
- `ResponsiveContainer` everywhere, so charts fit phones and the PC.
- **₹ axes** in short Indian form (₹1.2K, ₹1.5L); **tooltips show the exact amount** (₹1,08,000.00), taken from the API's string.
- The API's decimal strings are turned into numbers **only to draw** bars and slices. Every label and total shown as text uses the original string.
- The same colours as the badges: paid green, unpaid/credit amber, overdue red, cancelled grey.
- Every chart has a **"Show as table"** switch (accessible, and easy to read exact figures) and an empty state ("No purchases in this period").
- Quantities are never charted across units: pcs and kg are never added together, like the backend.

---

## 9. Printing (from the browser, until the PDF feature)

**Decided:**
- bills are printed **from the browser now**;
- the backend's PDF feature will replace this later (you said you'll change it soon);
- all printing goes through **one function**, `printDocument()`, so that change touches one file.

**How it works**
1. A **Print** button calls `printDocument({ kind: "bill", id, paper: "receipt", copy: "original" })`.
2. The function loads the print page (page 31) in a **hidden frame**. The page shows the bill in a plain layout with print CSS, and opens the browser's print dialog for that frame only. The billing screen stays as it is.
3. When the PDF feature exists, `printDocument()` fetches the PDF from the backend instead. The buttons and pages don't change.

The data comes from the normal bill and credit-note APIs. Everything printed was copied onto the bill at checkout, so **a reprint is identical to the original**, apart from the REPRINT mark.

**Paper sizes**

| Paper | Used for | Layout |
|---|---|---|
| **80 mm thermal receipt** (72 mm printable) | Counter bills; the default at the counter | One narrow column, 12 px text, figures right-aligned; `@page { size: 80mm auto; margin: 0 }` |
| **A4** | Wholesale bills (customer copy, shop file), credit notes | The logo and shop details at the top, a table of lines, a totals box, "Received by" signature line |
| 58 mm receipt | Only if your thermal printer is 58 mm | Same as 80 mm, narrower |

**What a receipt looks like**

```
          BAPU'S OVEN
     12 Main Road, Mysuru
        Ph: 98450 12345
--------------------------------
BILL            CB260000042
22 Nov 2026        10:17 am
Cashier: Ravi
--------------------------------
Egg Puff
  2 pcs x 15.00          30.00
Tea Cake
  0.347 kg x 360.00     124.92
--------------------------------
Subtotal                154.92
Discount                  0.00
TOTAL               ₹ 154.92
Paid: Cash        Given 200.00
Change                   45.08
--------------------------------
    Thank you! Visit again.
```

**Rules**
- **Title:**
  - "BILL", not "Tax invoice" (the shop is not GST-registered);
  - credit bills say **"CREDIT BILL: due 23 Nov 2026"**;
  - cancelled bills print **"CANCELLED: see CN260000003"** across the top.
- **Amounts** are printed exactly as the server sends them (2 decimals, never rounded).
- **Wholesale bills** show the customer's name, code, phone and address (the copy saved on the bill).
- **REPRINT:**
  - printing from the bill details page marks the copy **"REPRINT"**, with the print date and time;
  - printing from the success panel right after checkout is the original.
- **No outstanding balance on the bill.** It changes over time, and a reprint must match the original. It can go on a customer statement later.
- **Logo:**
  - A4 prints the logo;
  - receipts print the shop name in large bold letters, because the coloured logo prints poorly on thermal paper. A black-and-white receipt logo can be made later.
- **Shop details** (name, address, phone, footer line) come from `src/config/shop.ts` until the backend's BusinessProfile exists (question 4).

**Print settings for this computer** (a dialog from the user menu, saved on this PC):
- the paper for counter bills (receipt / A4) and for wholesale bills (A4 / receipt);
- **Print automatically after each bill**: on or off;
- copies: 1 or 2 (e.g. a shop copy and a customer copy of wholesale bills).

**One-click printing at the counter** (a setup step, no code):
- Chrome normally shows the print dialog every time.
- Starting Chrome on the counter PC with the `--kiosk-printing` option (a desktop shortcut) **prints straight to the default printer**, i.e. the thermal printer.
- In the printer's driver, set the paper to 80 mm and the margins to none.

**Limits:** browser printing depends on the printer driver. Some thermal printers add blank paper at the end, or need their "cut" setting changed. We'll test on your printer (question 3). The PDF feature will later give exact control.

---

## 10. Maps (self-hosted, no Google)

**Decided:**
- a **small map inside the customer pages**;
- **no Google map APIs**;
- the map pictures (**tiles**) are made by you with **TileMill, MapTiler Desktop or QGIS** and served by the shop's own server.

Nothing is sent to any map company, and the map works without the internet.

**Where the map appears**

| Page | What the map does | Size |
|---|---|---|
| 16 Customer details | Shows the customer's pin (zoom 16), with zoom buttons and **Full screen** | Full width × 240 px |
| 15 Add / edit customer | **Location picker:** shows the pin from the GPS, a pasted link or typed numbers; **drag the pin or click** to correct it; shows the GPS accuracy circle | Full width × 300 px |
| 14 Customers list | The map pin button opens a pop-up with the small map | Dialog |
| *Later* | All customers on one map (e.g. for delivery rounds) | Full page |

**How the pieces fit**

```
Your tool (TileMill / MapTiler Desktop / QGIS)
   └─ exports ONE file: bakery-map.mbtiles            → copied to backend/data/map/
Shop server (Django)
   ├─ GET /tiles/{z}/{x}/{y}.png   reads one map tile from the .mbtiles file
   └─ GET /tiles/tiles.json        the map's area, zoom levels and credits (from the file)
Browser (Leaflet)
   └─ draws the tiles and puts the pin at the customer's latitude/longitude (from the API)
```

**Tech stack for the map**

| Part | Choice | Why |
|---|---|---|
| Map library | **Leaflet 1.9** with **react-leaflet 5** (made for React 19) | Small (about 40 KB), simple and well known. It is made for **raster tiles**, which is what all three tools produce by default. BSD licence; no account or key |
| *Only if your tiles are vector tiles (`.pbf`)* | **MapLibre GL JS** (with react-map-gl) instead of Leaflet | Vector tiles are smaller and sharp at every zoom. They also need a map style, fonts and icons, all hosted on the shop server: more setup |
| Tile file | **MBTiles**: the whole map in one SQLite file | All three tools export it. One file to copy and back up, instead of hundreds of thousands of small files |
| Serving tiles | A small read-only Django view using Python's built-in `sqlite3` | No extra program or port. Works offline. The browser keeps tiles in its cache |
| Pin | Our own pin in the bakery colours (SVG) | Leaflet's default pin images break with modern build tools; ours matches the design |
| Loading | The map code loads **only on pages that show a map** | The billing screen stays fast |

**What each tool gives**

| Tool | Output | Works with |
|---|---|---|
| TileMill | Raster PNG tiles in MBTiles | Leaflet ✅. TileMill is old and no longer updated, but its MBTiles files work fine |
| MapTiler Desktop (now "MapTiler Engine") | Raster tiles in MBTiles, GeoPackage or a folder; some editions also make vector tiles | Leaflet ✅ for raster; MapLibre for vector |
| QGIS | "Generate XYZ tiles (MBTiles)" gives raster tiles; QGIS can also write vector tiles | Leaflet ✅ for raster; MapLibre for vector |

**Recommendation:** **raster tiles (PNG, or JPEG/WebP for smaller files) in one MBTiles file, shown with Leaflet.** If you later hand over vector tiles instead, only the `maps/` folder changes.

**How big the file gets.** Each zoom level has 4× the tiles of the one before. Rough sizes for a 50 km × 50 km area:

| Zoom levels | Shows | Rough size |
|---|---|---|
| 5–12 | The whole state, towns and main roads | 20–50 MB (whole state) |
| 13–14 | Town streets | about 10 MB |
| 15–16 | Every street, with names | 100–250 MB |
| 17 | Shop-level detail (good for a pin) | 300–800 MB |
| 18 | Building level | 1–3 GB (not needed) |

Suggested: zooms 5–12 for the region, and **13–17 only for the areas where your wholesale customers are**. That stays under about 1 GB. Leaflet can enlarge zoom-17 tiles for one or two extra zoom steps when someone zooms right in.

**Rules and behaviour**
- **Credits:** if your map is drawn from **OpenStreetMap** data (most are), its licence requires "© OpenStreetMap contributors" on the map. The credit text is read from the MBTiles file and shown in the map's corner.
- **No login for tiles:** the tiles are just map pictures with no customer data, so `/tiles/` doesn't need a login. (The browser loads them as images, which can't carry the login token.) Customer locations still come only from the logged-in API.
- **Map area:** the map stays inside the area and zoom levels in the file. A customer outside it gets the message "This location is outside the shop's map area", with the coordinates and the Directions link.
- **No map file yet:** the map box says "Map not installed yet". Everything else keeps working: address, coordinates, Directions. Customer pages can therefore be built before the tiles are ready.
- **Scrolling:** the mouse wheel doesn't zoom the map until it's clicked, so scrolling the page doesn't get stuck on the map. Phones pinch to zoom.
- **Directions:** a plain link that opens **the phone's own maps app** for turn-by-turn directions. No API is used:
  - on Android it's a `geo:` link, so any installed maps app (Google Maps, OsmAnd, Organic Maps) can answer;
  - on a PC it opens the `map_url` the backend already gives (question 5).
- **Updating the map:** export a new `.mbtiles` file and replace the old one; no restart is needed. The tile addresses include the file's date, so browsers fetch the new tiles.

---

## 11. Small backend additions the frontend needs

| # | Addition | Why | Size |
|---|---|---|---|
| 1 | **Serve the built frontend from Django**: WhiteNoise for the files and a catch-all route returning `index.html` for app URLs (not `/api/`, `/admin/`) | One app on one port on the shop PC; no CORS in production (backend §14) | Small |
| 2 | ✅ **Built:** `GET reports/today/` (`reports.today`) and `GET reports/sales-by-day/` (`reports.sales`), in the new backend app `apps/reports` (BACKEND_PLAN.md → REPORTS) | Dashboard cards and charts without adding up paged lists | Done |
| 3 | **HTTPS and a private connection for phones**: recommended **Tailscale** (free for small personal use), installed on the shop PC and the Owner's and Managers' phones. The app gets a private HTTPS address such as `https://bakery-pc.<name>.ts.net`, nothing is opened to the public internet, and it works on mobile data. The backend settings `DJANGO_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `USE_HTTPS` get that address. *Alternatives:* Cloudflare Tunnel (a public address, so the login page would face the internet: not recommended now); shop Wi-Fi with a local certificate (GPS would only work inside the shop, which doesn't help) | **Now needed**, because you'll add customers from a phone at their shop. The phone must **reach the shop server from outside the shop** (on mobile data), and browsers allow GPS **only over HTTPS**. *Fallback at any time:* paste coordinates or a link later | Setup + 3 settings |
| 4 | **Map tiles**: `GET /tiles/{z}/{x}/{y}.png` (or `.jpg` / `.webp`) and `GET /tiles/tiles.json`, read from the MBTiles file named in a new setting `MAP_TILES_FILE`. MBTiles stores rows bottom-up, so the view flips the row number. The content type comes from the file. Tiles are sent with long cache headers; a missing tile answers 404 | The small map on the customer pages, from your own tile file with no map company involved (section 10) | Small |
| 5 | *(Optional)* monthly totals for a customer's purchases | "Purchases per day" chart for periods longer than a year | Small |
| 6 | *(Later)* BusinessProfile: shop name, address, phone, logo | Bill printouts and the app header. Until then: `src/config/shop.ts` in the frontend | With the PDF feature |
| 7 | ✅ **Built:** `GET sales/sequences/documents/` (`sales.view_history`): the numbers used, bills and credit notes in one list, filtered by series, dates and search, with a count and the first/last number per series | The Bill numbers page's filter (page 13) | Done |
| 8 | 🟡 **Undo paid on a bill paid at the counter**: a wholesale bill paid at checkout has no due date; after "Undo paid" it is on credit but still has no due date, so it can never become overdue (the `undo_paid` docstring says it should be due the day after the bill). Fixing it means allowing `due_date` to change in the invoice lock (model list **and** the SQLite trigger, so a migration) | Outstanding and overdue figures stay right after a correction | Small + migration |

---

## 12. Testing plan

1. **Unit tests (Vitest):**
   - `formatMoney` (Indian grouping, no floating point);
   - quantity and weight parsing ("347 g" → 0.347);
   - date presets (financial year starts 1 April);
   - permission helpers;
   - map helpers (Directions link, tile area checks);
   - the idle timer: warning at 1 h 58 min, sign-out at 2 h, shared between tabs, after the PC sleeps (fake clock).
2. **Component tests (React Testing Library + MSW** fake server answers built from the OpenAPI examples):
   - forms show the server's field errors under the right fields;
   - warnings are shown but don't block;
   - buttons are hidden without permission;
   - the billing screen shows the server's totals, not its own.
3. **Flow tests (Playwright,** against a real backend started with a throwaway test database):
   - log in → forced password change;
   - **counter bill, cash with change**;
   - **wholesale bill on credit with warnings acknowledged**;
   - hold and resume from another browser window;
   - collect payment for 3 bills;
   - undo paid;
   - cancel a paid bill → credit note;
   - add a customer with a pasted Google Maps link;
   - customer account with a date filter;
   - cashier can't open the account tabs;
   - bulk price preview → apply;
   - CSV import with an error, then fixed;
   - **print** a counter bill (receipt) and a wholesale bill (A4): the print page's layout is compared with a saved reference image;
   - **map:** a customer's pin shows on a test MBTiles file; dragging the pin changes the coordinates; with no tile file, the "Map not installed yet" message.
4. **Type check:**
   - `tsc --noEmit` must pass;
   - the generated API types must match `backend/docs/openapi.yaml`.
5. **Accessibility:** keyboard-only use of the billing screen, labels on every input, colour contrast (axe checks in Playwright).
6. **Devices:**
   - the billing screen on the shop desktop at 1366×768 and 1920×1080, keyboard and mouse;
   - the customer pages, GPS and map on a phone (Chrome on Android) over the HTTPS address;
   - a test print on your thermal and A4 printers.

---

## 13. Build order (each phase ends with something usable)

| Phase | Pages | Done when |
|---|---|---|
| **F0. Foundation** | Project setup (Vite, TypeScript, Tailwind, Router, Query, API types), app shell, **idle sign-out**, pages 1 (design ✅ built), 2, 3, 30 | Staff can log in on the shop PC and see a menu that matches their role; the app signs out after 2 hours idle |
| **F1. Staff and access** | 25, 26, 27, 28 | The Owner creates the cashier accounts and sets the permission switches without Swagger |
| **F2. Products and customers** | 18–24, 14, 15, 17 (map boxes show "Map not installed yet" until the tiles arrive) | The shop's products, prices and wholesale customers (with addresses and map locations) are loaded |
| **F2b. Map** | Backend tile view, `MapView`, `LocationPicker` on pages 14–16, plus HTTPS/Tailscale setup for phones | As soon as you hand over the tile file: the Owner adds a customer at their shop with the phone's GPS and sees the pin on the map |
| **F3. Billing** ⭐ | 5, 6, 7, 8, 9, 10, **31 (printing)** | **Counter and wholesale bills are made and printed on the shop printer.** Handwritten bills stop |
| **F4. Payments and outstanding** | 11, 12, 13, plus Overview and Unpaid bills tabs of page 16 | Morning collection is done from the Outstanding page; the credit notebook stops |
| **F5. Customer account** | Items bought and Day by day tabs of page 16 (with charts) | The Owner sees what each customer owes, what they buy and when |
| **F6. Home and audit** | 4 (with backend addition 2), 29 | The Owner's dashboard shows today and who owes; the audit log can be searched |
| **Later** | 32–36, and PDFs replacing browser printing | Each when its backend feature is built |

F0–F3 give a usable billing system. Backend addition 1 (serving from Django) is needed before the first real use on the shop PC; additions 3 and 4 come with F2b.

---

## 14. Decisions and questions

**Your answers** (already reflected in the plan above):

| Question | Decision | Where |
|---|---|---|
| Adding customers from a phone | **Yes**: wholesale customer locations are added from a phone, with its GPS | Page 15; section 11, item 3 |
| Customer login | **No.** Wholesale customers don't log in for now; the app is for staff only | Section 0 |
| Counter hardware | A **normal desktop PC** (keyboard and mouse, no touch screen): keyboard-first billing, no number pad | Page 5, section 4 |
| Printing before PDFs | **Print from the browser now** (80 mm receipt and A4); PDFs will replace it soon | Section 9, page 31 |
| Idle sign-out | **Sign out after 2 hours** without activity | Section 2.8 |
| Language | **English only** | Sections 0, 7 |
| Map | A **small map inside the customer pages**, **no Google map APIs**, tiles from TileMill / MapTiler Desktop / QGIS | Section 10 |

**Open questions** (none blocks the next pages):
1. **Reaching the shop server from the phone:** is **Tailscale** (section 11, item 3) fine for the Owner's and Managers' phones? Without some private connection, "Use my current location" only works inside the shop.
2. **Map tiles:**
   - which tool you'll use;
   - raster or vector tiles;
   - which areas (towns) and zoom levels. My suggestion: zooms 5–12 for the region, and 13–17 for the areas with customers, raster, in one MBTiles file.
3. **Printers:**
   - the model and paper width of the counter printer (80 mm or 58 mm thermal?);
   - is there an A4 printer;
   - may Chrome on the counter PC be started with one-click printing (`--kiosk-printing`)?
4. **Shop details for the bill:**
   - address and phone number;
   - any footer line (e.g. "Thank you! Visit again");
   - should the cashier's name be printed?
5. **Directions link:** the map itself uses no Google service. Is it fine to keep a **Directions** link that opens the phone's maps app? On most Android phones that is the Google Maps app, but it's only a link: no API, no key.
