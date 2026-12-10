/**
 * Where the login tokens live (FRONTEND_PLAN.md §2.1).
 *
 *   access token  - in MEMORY only (this module's variable). Sent with every API
 *                   request. Lives 30 minutes; gone on reload (a new one is fetched).
 *   refresh token - in localStorage, so reloading the page or reopening the browser
 *                   doesn't sign the cashier out. Lives 12 hours; the server swaps it
 *                   for a new one on every refresh and blacklists the old one.
 *
 * Only the API client (src/api/client.ts) and the auth provider use this module.
 * Components never touch tokens: they ask `useAuth()` whether someone is signed in.
 */

export const REFRESH_TOKEN_KEY = 'bakery.refreshToken'

let accessToken: string | null = null
const signOutListeners = new Set<() => void>()

export interface TokenPair {
  access: string
  refresh: string
}

export const tokenStore = {
  getAccess(): string | null {
    return accessToken
  },

  /** Always read fresh from storage: another tab may have just swapped it. */
  getRefresh(): string | null {
    try {
      return localStorage.getItem(REFRESH_TOKEN_KEY)
    } catch {
      return null
    }
  },

  setTokens({ access, refresh }: TokenPair): void {
    accessToken = access
    try {
      localStorage.setItem(REFRESH_TOKEN_KEY, refresh)
    } catch {
      // Storage blocked: the session then lasts only while the page is open.
    }
  },

  /** Forget both tokens (sign-out). Other tabs notice through the storage event. */
  clear(): void {
    accessToken = null
    try {
      localStorage.removeItem(REFRESH_TOKEN_KEY)
    } catch {
      // nothing to remove
    }
  },

  /** Called when ANOTHER tab signs out (its refresh token disappears). */
  onSignedOutElsewhere(listener: () => void): () => void {
    signOutListeners.add(listener)
    return () => signOutListeners.delete(listener)
  },
}

// Another tab removed the refresh token → this tab is signed out too.
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (event) => {
    if (event.key === REFRESH_TOKEN_KEY && event.newValue === null) {
      accessToken = null
      signOutListeners.forEach((listener) => listener())
    }
  })
}

/**
 * Seconds until a JWT expires (negative = already expired), read from its
 * payload. The signature isn't checked here: the server does that.
 */
export function secondsUntilExpiry(token: string, now: number = Date.now()): number {
  try {
    const payload = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/')
    const { exp } = JSON.parse(atob(payload)) as { exp?: number }
    return typeof exp === 'number' ? exp - now / 1000 : -1
  } catch {
    return -1
  }
}
