import { Navigate, Outlet, useLocation } from 'react-router'

import NotAllowedPage from '../pages/system/NotAllowedPage.tsx'
import ServerUnreachablePage from '../pages/system/ServerUnreachablePage.tsx'
import Splash from '../pages/system/Splash.tsx'
import type { Requirement } from './permissions.ts'
import { useAuth, usePermission } from './useAuth.ts'

const CHANGE_PASSWORD = '/change-password'

/**
 * Route guard for every signed-in page:
 *   checking a saved session → splash; server unreachable → "can't reach" page;
 *   signed out → /login (and back here afterwards, unless they pressed Sign out);
 *   temporary password → /change-password first (the server refuses everything else).
 */
export function RequireAuth() {
  const { status, user, endedBy } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <Splash />
  if (status === 'offline') return <ServerUnreachablePage />
  if (!user) {
    // After "Sign out" the next person starts at Home; after an expired session,
    // signing in again returns to this page.
    const from = endedBy === 'user' ? undefined : location.pathname + location.search
    return <Navigate to="/login" replace state={from ? { from } : undefined} />
  }
  const onChangePassword = location.pathname === CHANGE_PASSWORD
  if (user.mustChangePassword && !onChangePassword) return <Navigate to={CHANGE_PASSWORD} replace />
  if (!user.mustChangePassword && onChangePassword) return <Navigate to="/" replace />
  return <Outlet />
}

/** Route guard for one page: without the permission, the "Not allowed" page. */
export function RequirePermission({ need }: { need: Requirement }) {
  return usePermission(need) ? <Outlet /> : <NotAllowedPage />
}
