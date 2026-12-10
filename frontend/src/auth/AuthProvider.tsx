import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import { fetchMe, login, logout, meKey, toCurrentUser } from '../api/auth.ts'
import { onSessionEnded, SessionEndedError } from '../api/client.ts'
import { AuthContext, type AuthStatus, type AuthValue } from './authContext.ts'
import { tokenStore } from './tokenStore.ts'

/** How often the profile (and so the permissions) is re-read while signed in. */
const PROFILE_REFRESH_MS = 5 * 60_000

/**
 * Knows who is signed in (FRONTEND_PLAN.md §2.1, §2.7).
 *
 * The user lives in the TanStack Query cache under `['auth', 'me']`:
 *   - after sign-in, the login reply's user is put there directly;
 *   - after a page reload, a saved refresh token means "probably signed in", and
 *     GET auth/profile/ confirms it (the API client gets a new access token first);
 *   - it is re-read every 5 minutes and when the window regains focus, so when the
 *     Owner changes a role's permissions, menus follow without a new sign-in.
 * Only rarely-changing things go through this context, so it rarely redraws.
 */
export default function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [hasSession, setHasSession] = useState(() => tokenStore.getRefresh() !== null)
  const [endedBy, setEndedBy] = useState<'user' | 'session' | null>(null)

  const me = useQuery({
    queryKey: meKey,
    queryFn: ({ signal }) => fetchMe(signal),
    enabled: hasSession,
    staleTime: 60_000,
    refetchInterval: PROFILE_REFRESH_MS,
    retry: false,
  })

  /** Forget everything about this session, in this tab. */
  const forget = useCallback(
    (why: 'user' | 'session' = 'session') => {
      tokenStore.clear()
      queryClient.clear() // the next person must not see the previous person's data
      setEndedBy(why)
      setHasSession(false)
    },
    [queryClient],
  )

  // The session can also end without a click: the server refused the refresh
  // token (expired, password changed, account deactivated), or the person
  // signed out in another tab.
  useEffect(() => {
    const ended = () => forget('session')
    onSessionEnded(ended)
    const stop = tokenStore.onSignedOutElsewhere(ended)
    return () => {
      onSessionEnded(null)
      stop()
    }
  }, [forget])

  const signIn = useCallback(
    async (username: string, password: string) => {
      const reply = await login(username, password)
      tokenStore.setTokens({ access: reply.access, refresh: reply.refresh })
      const user = toCurrentUser(reply.user)
      queryClient.setQueryData(meKey, user)
      setEndedBy(null)
      setHasSession(true)
      return user
    },
    [queryClient],
  )

  const signOut = useCallback(async () => {
    const refresh = tokenStore.getRefresh()
    try {
      if (refresh) await logout(refresh)
    } catch {
      // Offline or already ended: signing out here still works; the server
      // session runs out on its own.
    }
    forget('user')
  }, [forget])

  const retry = useCallback(() => void me.refetch(), [me])

  const user = hasSession ? (me.data ?? null) : null
  let status: AuthStatus = 'signed-out'
  if (hasSession) {
    if (user) status = 'signed-in'
    else if (me.isError && !(me.error instanceof SessionEndedError)) status = 'offline'
    else if (!me.isError) status = 'loading'
  }

  const value = useMemo<AuthValue>(
    () => ({
      status,
      user,
      permissions: new Set(user?.permissions ?? []),
      signIn,
      signOut,
      retry,
      endedBy,
    }),
    [status, user, signIn, signOut, retry, endedBy],
  )

  return <AuthContext value={value}>{children}</AuthContext>
}
