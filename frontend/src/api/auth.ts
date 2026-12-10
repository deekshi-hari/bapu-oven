/**
 * Login, profile and logout calls (backend: apps/accounts, FRONTEND_PLAN.md §2.1),
 * and turning the server's user into the app's `CurrentUser`.
 */
import type { CurrentUser } from '../auth/authContext.ts'
import type { PermissionCode, Role } from '../auth/permissions.ts'
import { apiFetch } from './client.ts'

/** The profile as the backend sends it (GET auth/profile/, and `user` in the login reply). */
export interface MeReply {
  id: number
  username: string
  first_name: string
  last_name: string
  full_name: string
  email: string
  phone: string
  role: Role
  role_label: string
  must_change_password: boolean
  permissions: PermissionCode[]
  last_login: string | null
}

export interface LoginReply {
  access: string
  refresh: string
  user: MeReply
}

export const meKey = ['auth', 'me'] as const

export function toCurrentUser(me: MeReply): CurrentUser {
  return {
    id: me.id,
    username: me.username,
    fullName: me.full_name || me.username,
    role: me.role,
    roleLabel: me.role_label,
    permissions: me.permissions,
    mustChangePassword: me.must_change_password,
  }
}

export function login(username: string, password: string): Promise<LoginReply> {
  return apiFetch<LoginReply>('/auth/login/', {
    method: 'POST',
    body: { username, password },
    anonymous: true,
  })
}

export function fetchMe(signal?: AbortSignal): Promise<CurrentUser> {
  return apiFetch<MeReply>('/auth/profile/', { signal }).then(toCurrentUser)
}

/** Ask the server to end this session (blacklists the refresh token). */
export function logout(refresh: string): Promise<void> {
  return apiFetch<void>('/auth/logout/', { method: 'POST', body: { refresh } })
}
