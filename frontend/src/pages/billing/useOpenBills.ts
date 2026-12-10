import { useCallback, useEffect, useState } from 'react'

/**
 * The bill tabs open on this PC (FRONTEND_PLAN.md page 5, "Surviving a
 * reload"): the ids of the server carts, kept in localStorage so a reload
 * brings them back. `active` is a cart id, or "new" for a fresh bill that has
 * no cart on the server yet (one is made on the first product or customer).
 */
const KEY = 'bakery.openBills'
export const MAX_TABS = 6

export interface OpenBills {
  tabs: string[]
  active: string
}

function load(): OpenBills {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) ?? 'null') as Partial<OpenBills> | null
    const tabs = Array.isArray(saved?.tabs) ? saved.tabs.filter((t): t is string => typeof t === 'string').slice(0, MAX_TABS) : []
    const active = typeof saved?.active === 'string' && (saved.active === 'new' || tabs.includes(saved.active)) ? saved.active : (tabs[0] ?? 'new')
    return { tabs, active }
  } catch {
    return { tabs: [], active: 'new' }
  }
}

/**
 * Add a cart to this PC's open bills and make it the active one, before going
 * to the billing screen (Resume, Bill again). False if MAX_TABS are open already.
 */
export function addOpenBill(id: string): boolean {
  const { tabs } = load()
  if (!tabs.includes(id) && tabs.length >= MAX_TABS) return false
  localStorage.setItem(KEY, JSON.stringify({ tabs: tabs.includes(id) ? tabs : [...tabs, id], active: id }))
  return true
}

export function useOpenBills() {
  const [state, setState] = useState<OpenBills>(load)

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(state))
  }, [state])

  /** Show a cart as a tab (added if needed) and switch to it. */
  const open = useCallback((id: string) => {
    setState((s) => ({ tabs: s.tabs.includes(id) ? s.tabs : [...s.tabs, id], active: id }))
  }, [])

  /** Take a tab away (held, paid, discarded or gone); the next one to the left becomes active. */
  const close = useCallback((id: string) => {
    setState((s) => {
      const index = s.tabs.indexOf(id)
      if (index === -1) return s
      const tabs = s.tabs.filter((t) => t !== id)
      const active = s.active === id ? (tabs[Math.max(0, index - 1)] ?? 'new') : s.active
      return { tabs, active }
    })
  }, [])

  /** Switch to a tab, or to a fresh bill ("new"). */
  const show = useCallback((active: string) => setState((s) => ({ ...s, active })), [])

  return { ...state, open, close, show }
}
