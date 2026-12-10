# Bapu's Oven: Frontend

React · TypeScript · Tailwind CSS · Recharts. The plan is in [`../FRONTEND_PLAN.md`](../FRONTEND_PLAN.md).

**Status:**
- The **Login** and **Home** pages (with the sidebar, top bar and phone menu) are built and **connected to the backend**.
- **Products** (list, details, add/edit, CSV exports), **Categories** and **Units** are built and **connected to the backend**.
- **Customers** (the list, and add / edit a customer with the map location from the phone's GPS, a pasted Google Maps link or typed numbers) is built and **connected to the backend**.
- **Billing** is built and **connected to the backend**: the billing screen (keyboard: F2 search, F4 customer, F8 hold, F9 pay, F10 print, + / − / Delete for the selected line), held bills, bills and bill details (mark paid, undo paid, cancel, bill again), credit notes, outstanding, collect payment and bill numbers (with the numbers used, filtered by type and date). Printing (page 31) isn't built yet.
- Other menu items open a "planned" page for now.

```bash
npm install        # once
npm run dev        # http://localhost:5173  (the backend must run on port 8000)
npm test           # unit tests (Vitest)
npm run lint       # oxlint
npm run build      # type check + production build into dist/
```

**Talking to the backend in development:**
- The dev server passes every `/api/...` request on to Django at `http://127.0.0.1:8000`, so start the backend first (`python manage.py runserver` in `../backend`).
- To use another backend, start with `VITE_API_TARGET=http://127.0.0.1:8001 npm run dev`.
- Sign in with a backend account (e.g. the Owner made with `createsuperuser`).

**Code splitting:** each page is its own download (`lazy` routes in `src/routes.tsx`). The login screen doesn't wait for the charts library, which is only fetched with the Home page.

## How the code is organised

| Path | What |
|---|---|
| `src/main.tsx` | Providers: TanStack Query cache → `AuthProvider` → router |
| `src/routes.tsx` | Every address; pages not built yet show a "planned" page |
| `src/auth/` | `tokenStore.ts` (where tokens live), `AuthProvider` + `useAuth()` / `usePermission()` / `<Can>`, route guards, permission codes |
| `src/api/client.ts` | `apiFetch()`: adds the token, refreshes it once when needed (single-flight, one tab at a time), turns errors into `ApiError` |
| `src/api/auth.ts`, `src/api/dashboard.ts` | Login / profile / logout calls; the Home page's data hooks (`useTodaySummary`, `useOutstanding`, `useHeldCarts`, `useLastSevenDays`) |
| `src/layout/` | App shell: sidebar, top bar, user menu, phone drawer and bottom bar; `navigation.ts` is the one menu list |
| `src/pages/` | `auth/` (login; a placeholder for the forced password change), `home/` (dashboard cards), `billing/` (billing screen and its dialogs, held bills, bills, bill details, credit notes, outstanding, collect payment, bill numbers), `catalog/` (products, categories, units), `customers/` (the customer list and its map pop-up, the add / edit form with its location picker), `system/` (splash, server unreachable, not allowed, not found, planned) |
| `src/api/catalog.ts`, `catalogApi.ts` | Catalogue hooks and the server calls |
| `src/api/customers.ts`, `customersApi.ts` | Customer hooks and the server calls |
| `src/api/billing.ts`, `billingApi.ts`, `billingTypes.ts` | Billing hooks (every cart change goes through one queue, and the server's whole-cart reply replaces the screen); the server calls; the reply shapes |
| `public/cursors/` | The white mouse pointers (set in `src/index.css`) |
| `src/components/brand/AnimatedLogo.tsx` | The login page's animated logo: the letters of BAPU'S fall in on a plain background, then the badge and the oven appear; the fire keeps moving. Layers in `src/assets/brand/logo-anim/`, made by `scripts/logo/` |
| `src/components/ui/`, `src/charts/` | Shared pieces: Button, TextField, Alert, Card, StatCard, Money …; chart card with "Show as table" |
| `src/lib/` | Money and date formatting (shop time), exact paise arithmetic for previews (`decimal.ts`), typed weights ("347 g"), date-range presets, small hooks |
| `tests/` | Vitest tests, same layout as `src/` |

**No prop drilling:**
- Each card gets its data from a hook (cards that need the same data share one cached request).
- Who is signed in comes from `useAuth()`.
- Menu permissions come from `usePermission()`.
- Props are only used for a parent's direct child, e.g. a card's `className`.
