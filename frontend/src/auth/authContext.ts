import { createContext } from 'react'

import type { PermissionCode, Role } from './permissions.ts'

/** The signed-in person, as `GET auth/profile/` (and the login reply) describe them. */
export interface CurrentUser {
  id: number
  username: string
  fullName: string
  role: Role
  roleLabel: string
  permissions: readonly PermissionCode[]
  /** Signed in with a temporary password: must choose their own first. */
  mustChangePassword: boolean
}

/**
 * loading   - a saved session is being checked (after a reload)
 * signed-in - `user` is set
 * signed-out
 * offline   - a saved session exists but the server can't be reached right now
 */
export type AuthStatus = 'loading' | 'signed-in' | 'signed-out' | 'offline'

export interface AuthValue {
  status: AuthStatus
  user: CurrentUser | null
  /** The user's permission codes, for quick checks (empty when signed out). */
  permissions: ReadonlySet<string>
  /** Sign in with the server. Throws ApiError (wrong password, locked, throttled, offline). */
  signIn: (username: string, password: string) => Promise<CurrentUser>
  /** End the session on the server and here. */
  signOut: () => Promise<void>
  /** Try again after `offline`. */
  retry: () => void
  /**
   * Why the last session ended: 'user' = someone pressed Sign out (the next
   * person starts at Home), 'session' = it expired or was ended elsewhere (after
   * signing in again, go back to the page they were on). null while signed in.
   */
  endedBy: 'user' | 'session' | null
}

export const AuthContext = createContext<AuthValue | null>(null)
