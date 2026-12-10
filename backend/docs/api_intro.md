REST API for the bakery: billing, wholesale credit, inventory, production costing and reports.
Built so far: **Feature 1** (authentication, roles, audit log), **Feature 2** (products with retail and wholesale prices, fixed-weight packs, the walk-in and wholesale customers, one-day credit that only ever warns), **Feature 3** (billing: carts, gap-free bill numbers like `CB260000001` / `WS260000001`, bills that never change, credit notes, paid/credit status, outstanding balances) and **Feature 4** (every wholesale customer has a text address and a map location with a ready `map_url`; each customer's account: money owed, every item bought, and purchases day by day, for the Owner and Manager).

## Trying it out here
1. Open **auth → POST /api/v1/auth/login/**, click *Try it out*, enter a username and password, *Execute*.
2. Copy the `access` value from the reply.
3. Click **Authorize** (top right), paste the token (without "Bearer"), *Authorize*.
   Swagger remembers it until you log out or the token expires (30 minutes).
4. When it expires, use **POST /api/v1/auth/token/refresh/** with the `refresh` value, or log in again.

## Accounts and roles
* Roles: **OWNER**, **MANAGER**, **CASHIER**, **EMPLOYEE** (default for new accounts).
* What a role may do is a set of **permission codes** (`GET /api/v1/auth/permissions/`). Your own codes are in
  `GET /api/v1/auth/profile/`. The Owner can switch codes on/off per role (`/api/v1/roles/`).
* There is no public sign-up and no email reset: the Owner creates accounts (`auth/signup/`) and resets forgotten
  passwords (`auth/forgot-password/`). Both set a **temporary password**: the person can log in, but every endpoint
  except `profile`, `change-password` and `logout` answers `403 PASSWORD_CHANGE_REQUIRED` until they change it.
* Changing or resetting a password **ends every session** of that user (refresh tokens blacklisted, old access
  tokens refused).

## Errors
Every error has the same shape (schema `ErrorResponse`):
```json
{"error": {"code": "PERMISSION_DENIED", "message": "You don't have permission to do this.",
           "details": {"required": "users.manage"}}}
```
Use `code` in the frontend; `message` can be shown to the user; `details` holds field errors and extra data.

## Rate limits
Login 5/min per IP · change/forgot password 10/hour per user · other requests 60/min per IP (logged out) or
600/min per user. An account locks for 15 minutes after 10 wrong passwords in a row.
Over a limit: `429 THROTTLED` with `details.retry_after` (seconds) and a `Retry-After` header.

## Conventions
Dates `YYYY-MM-DD`, times ISO 8601 in shop time (Asia/Kolkata). Lists are paginated:
`?page=2&page_size=100` (max 200) → `{count, next, previous, results}`; most lists accept `?search=` and
`?ordering=` (prefix `-` for descending).
