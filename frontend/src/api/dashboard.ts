/**
 * Data for the Home page (FRONTEND_PLAN.md §6.2, page 4), as TanStack Query hooks.
 *
 * Any component calls the hook it needs: `useTodaySummary()`, `useOutstanding()` …
 * TanStack Query fetches once and shares the cached reply with every component
 * that uses the same key (e.g. the top bar's "Held bills" badge and the Home
 * page's held-bills card read the same cache). No props are passed down.
 */
import { useQuery } from '@tanstack/react-query'

import { NEEDS } from '../auth/permissions.ts'
import { usePermission } from '../auth/useAuth.ts'
import { billingApi } from './billing.ts'
import { apiFetch } from './client.ts'

// --- reply shapes (as the backend sends them: snake_case, money as text) ---------
export interface MoneyAndBills {
  total: string
  bills: number
}

/** GET reports/today/ (backend apps/reports). */
export interface TodaySummary {
  date: string
  sales_total: string
  bills: number
  counter: MoneyAndBills
  wholesale: MoneyAndBills
  /** Today's sales that are paid now, by mode. */
  paid: { cash: string; upi: string }
  /** Today's sales still on credit (due tomorrow). */
  credit_given: MoneyAndBills
  /** Money taken today, from any bill (today's sales and earlier credit bills). */
  received: { cash: string; upi: string; total: string }
  /** The part of `received` from earlier days' credit bills. */
  collected: { cash: string; upi: string; total: string; bills: number }
  /** Bills cancelled today and the money given back. */
  refunds: { cash: string; upi: string; total: string; cancelled_bills: number }
  /** received − refunds per mode, worked out by the SERVER (the frontend never adds money up). */
  drawer: { cash: string; upi: string }
  by_hour: { hour: number; total: string; bills: number }[]
}

/** GET sales/outstanding/ (billingTypes.ts). */
export type { OutstandingSummary } from './billingTypes.ts'

/** One row of GET sales/carts/?status=HELD. */
export type { CartBrief as HeldCart } from './billingTypes.ts'

/** GET reports/sales-by-day/. */
export interface SalesByDay {
  date_from: string
  date_to: string
  total: string
  bills: number
  days: { date: string; total: string; bills: number }[]
}

// --- cache keys: one place, so "refresh after checkout" rules can name them ------
export const dashboardKeys = {
  today: ['reports', 'today'] as const,
  outstanding: ['sales', 'outstanding'] as const,
  heldCarts: ['sales', 'carts', { status: 'HELD' }] as const,
  lastSevenDays: ['reports', 'sales-by-day', { days: 7 }] as const,
}

// --- hooks -----------------------------------------------------------------------
/** Today's figures (`reports.today`). */
export function useTodaySummary() {
  const allowed = usePermission('reports.today')
  return useQuery({
    queryKey: dashboardKeys.today,
    queryFn: ({ signal }) => apiFetch<TodaySummary>('/reports/today/', { signal }),
    enabled: allowed,
    refetchInterval: 60_000, // keeps the counter's numbers current
  })
}

/** Who owes money (`payments.record` or `sales.view_history`). */
export function useOutstanding() {
  const allowed = usePermission(NEEDS.outstanding)
  return useQuery({
    queryKey: dashboardKeys.outstanding,
    queryFn: ({ signal }) => billingApi.outstanding(signal),
    enabled: allowed,
  })
}

/** Bills on hold at any counter (billing permissions). */
export function useHeldCarts() {
  const allowed = usePermission(NEEDS.billing)
  return useQuery({
    queryKey: dashboardKeys.heldCarts,
    queryFn: ({ signal }) => billingApi.listCarts({ status: 'HELD', page_size: 50 }, signal).then((page) => page.results),
    enabled: allowed,
    refetchInterval: 30_000, // held bills can come from another counter
  })
}

/** Sales for the last 7 days (`reports.sales`). */
export function useLastSevenDays() {
  const allowed = usePermission('reports.sales')
  return useQuery({
    queryKey: dashboardKeys.lastSevenDays,
    queryFn: ({ signal }) => apiFetch<SalesByDay>('/reports/sales-by-day/', { signal }).then((r) => r.days),
    enabled: allowed,
  })
}
