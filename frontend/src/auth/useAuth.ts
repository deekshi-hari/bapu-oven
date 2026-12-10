import { useContext } from 'react'

import { AuthContext, type AuthValue } from './authContext.ts'
import { meets, type PermissionCode, type Requirement } from './permissions.ts'

/** Who is signed in, and sign-in/out actions. Works anywhere below <AuthProvider>. */
export function useAuth(): AuthValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth() must be used inside <AuthProvider>.')
  return value
}

/** True if the signed-in person has the permission (a code) or meets the requirement. */
export function usePermission(need: PermissionCode | Requirement): boolean {
  const { permissions } = useAuth()
  return meets(permissions, typeof need === 'string' ? { all: [need] } : need)
}
