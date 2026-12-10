/** Customer data as the backend sends it (apps/parties/serializers.py). */

export const CREDIT_STATUSES = ['ON_HOLD', 'OVERDUE', 'OVER_LIMIT', 'NEAR_LIMIT', 'CASH_CUSTOMER', 'OK'] as const
export type CreditStatus = (typeof CREDIT_STATUSES)[number]

/** One row of GET customers/ (wholesale customers; the walk-in customer is left out). */
export interface CustomerListItem {
  id: number
  code: string
  name: string
  contact_person: string
  phone: string
  address: string
  latitude: string | null
  longitude: string | null
  /** Opens the location in Google Maps (a plain link; no Google service is used). */
  map_url: string | null
  credit_limit: string
  credit_hold: boolean
  outstanding_balance: string
  credit_status: CreditStatus | null
  is_walk_in: boolean
  is_active: boolean
}

/** A wholesale customer's credit picture (GET customers/{id}/ → credit). */
export interface CreditInfo {
  status: CreditStatus
  credit_limit: string
  outstanding: string
  /** limit − outstanding, never below 0. */
  available: string
  /** outstanding as % of the limit (1 decimal); null when the limit is 0. */
  utilisation_pct: string | null
  overdue: string
  oldest_overdue_date: string | null
  overdue_bills: number
  credit_hold: boolean
  credit_hold_reason: string
  /** Credit bills are due this many days after the bill (1). */
  due_days: number
}

/** GET customers/{id}/: one customer in full. */
export interface CustomerDetail extends CustomerListItem {
  alt_phone: string
  notes: string
  credit_hold_reason: string
  /** null for the walk-in customer. */
  credit: CreditInfo | null
  created_at: string
  updated_at: string
}

/** GET customers/ query. */
export interface CustomerQuery {
  search?: string
  is_active?: boolean
  credit_status?: CreditStatus
  credit_hold?: boolean
  /** name, code, outstanding_balance, credit_limit, created_at (prefix - for descending). */
  ordering?: string
  page?: number
  page_size?: number
}

/**
 * POST customers/ and PATCH customers/{id}/. Send only what changes when editing.
 * The location: EITHER latitude + longitude (e.g. the phone's GPS) OR map_link
 * (a pasted Google Maps link or "12.975526, 77.606934"); the server reads it.
 */
export interface CustomerInput {
  name?: string
  phone?: string
  contact_person?: string
  alt_phone?: string
  address?: string
  notes?: string
  /** New customers only (later: the credit settings, with a reason). */
  credit_limit?: string
  latitude?: string
  longitude?: string
  map_link?: string
}
