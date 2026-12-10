/**
 * Billing data as the backend sends it (apps/sales/serializers.py and the
 * billing screen's catalogue call): snake_case, money as text with 2 decimals
 * ("154.92"), quantities with 3 ("0.347").
 */

export type Channel = 'RETAIL' | 'WHOLESALE'
export type DiscountType = 'NONE' | 'PERCENT' | 'AMOUNT'
export type CartStatus = 'OPEN' | 'HELD' | 'CHECKED_OUT' | 'DISCARDED'
export type PaymentStatus = 'PAID' | 'CREDIT'
export type PaymentMode = 'CASH' | 'UPI'
export type InvoiceStatus = 'FINALIZED' | 'CANCELLED'
export type RefundMode = 'CASH' | 'UPI' | 'NONE'
export type Series = 'COUNTER_BILL' | 'WHOLESALE_BILL' | 'CREDIT_NOTE'

// --- the billing screen's products (GET catalog/products/screen/?channel=) ------
export interface ScreenUnit {
  id: number
  code: string
  symbol: string
  allow_decimal: boolean
  decimal_places: number
}

export interface ScreenProduct {
  id: number
  code: string
  name: string
  /** The price for the screen's channel, per piece or per unit of weight. */
  price: string
  unit: ScreenUnit
  is_pack: boolean
  /** The weighed product this is a fixed-weight pack of (id), or null. */
  pack_of: number | null
  pack_weight: string | null
}

export interface ScreenCategory {
  id: number
  name: string
  products: ScreenProduct[]
}

export interface ScreenProducts {
  channel: 'retail' | 'wholesale'
  categories: ScreenCategory[]
}

// --- carts -------------------------------------------------------------------------
export interface CustomerBrief {
  id: number
  code: string
  name: string
  phone: string
  is_walk_in: boolean
}

export interface LineUnit {
  code: string
  symbol: string
  allow_decimal: boolean
  decimal_places: number
}

export interface CartLine {
  /** The cart item id (used to change or remove the line). */
  id: number
  product: number
  product_code: string
  product_name: string
  unit: LineUnit
  quantity: string
  /** Today's price for this cart's customer; null when the line can't be billed. */
  unit_price: string | null
  gross_amount: string
  discount_type: DiscountType
  discount_value: string
  discount_amount: string
  bill_discount_share: string
  /** After the line discount and its share of the bill discount. */
  net_amount: string
  position: number
  available: boolean
  /** Why the line can't be billed (e.g. PRODUCT_INACTIVE), or null. */
  problem: string | null
  problem_message: string
}

export interface CartTotals {
  subtotal_gross: string
  line_discount_total: string
  subtotal: string
  bill_discount_amount: string
  discount_total: string
  grand_total: string
  discount_pct: string
  discount_limit_pct: string
  above_discount_limit: boolean
  bill_discount_capped: boolean
}

export interface UnavailableItem {
  item_id: number | null
  product_id: number
  product_name: string
  code: string
  message: string
}

export type CreditWarningCode =
  | 'CREDIT_ON_HOLD'
  | 'CREDIT_OVERDUE'
  | 'CREDIT_CASH_CUSTOMER'
  | 'CREDIT_LIMIT_EXCEEDED'
  | 'CREDIT_NEAR_LIMIT'

export interface CreditWarning {
  code: CreditWarningCode
  message: string
  details: Record<string, unknown>
  /** True: the cashier must tick it before billing on credit. False: information only. */
  requires_acknowledgement: boolean
}

/** The whole cart with live prices: the reply to every cart call. */
export interface Cart {
  id: string
  status: CartStatus
  channel: Channel
  customer: CustomerBrief
  label: string
  note: string
  bill_discount_type: DiscountType
  bill_discount_value: string
  items: CartLine[]
  totals: CartTotals
  unavailable_items: UnavailableItem[]
  /** What a credit checkout would warn about right now (wholesale only). */
  credit_warnings: CreditWarning[]
  invoice: { id: number; number: string } | null
  created_by: string | null
  created_at: string
  updated_at: string
}

/** One row of GET sales/carts/ (held and open bills). */
export interface CartBrief {
  id: string
  status: CartStatus
  channel: Channel
  customer: CustomerBrief
  label: string
  item_count: number
  grand_total: string
  created_by: string | null
  updated_at: string
}

export interface CartQuery {
  /** Default: OPEN and HELD. */
  status?: CartStatus
  customer?: number
  /** Only carts I started. */
  mine?: boolean
  page?: number
  page_size?: number
}

export interface CartChanges {
  /** null = the walk-in customer. */
  customer?: number | null
  label?: string
  note?: string
  status?: 'OPEN' | 'HELD'
  bill_discount_type?: DiscountType
  bill_discount_value?: string
}

export interface NewItem {
  product: number
  quantity: string
  discount_type?: DiscountType
  discount_value?: string
}

export interface ItemChanges {
  quantity?: string
  discount_type?: DiscountType
  discount_value?: string
}

export interface CheckoutInput {
  payment_status: PaymentStatus
  payment_mode?: PaymentMode | null
  amount_tendered?: string | null
  acknowledged_warnings?: string[]
}

// --- bills -------------------------------------------------------------------------
export interface InvoiceListItem {
  id: number
  number: string
  invoice_date: string
  channel: Channel
  customer: number
  customer_code: string
  customer_name: string
  discount_total: string
  grand_total: string
  payment_status: PaymentStatus
  payment_mode: PaymentMode | null
  paid_on: string | null
  due_date: string | null
  is_overdue: boolean
  status: InvoiceStatus
  finalized_by: string
  created_at: string
}

export interface InvoiceLine {
  line_no: number
  product: number
  product_code: string
  product_name: string
  unit_code: string
  unit_symbol: string
  pack_of: number | null
  pack_weight: string | null
  quantity: string
  unit_price: string
  gross_amount: string
  discount_type: DiscountType
  discount_value: string
  discount_amount: string
  bill_discount_share: string
  net_amount: string
}

export interface CreditNoteBrief {
  id: number
  number: string
  note_date: string
  refund_mode: RefundMode
  refund_amount: string
  reason: string
}

export interface InvoiceDetail extends InvoiceListItem {
  series: Series
  customer_phone: string
  customer_address: string
  subtotal_gross: string
  line_discount_total: string
  bill_discount_type: DiscountType
  bill_discount_value: string
  bill_discount_amount: string
  discount_pct: string
  amount_tendered: string | null
  change_returned: string | null
  payment_updated_by: string | null
  payment_updated_at: string | null
  acknowledged_warnings: string[]
  note: string
  lines: InvoiceLine[]
  credit_note: CreditNoteBrief | null
}

export interface InvoiceQuery {
  date_from?: string
  date_to?: string
  customer?: number
  channel?: Channel
  payment_status?: PaymentStatus
  payment_mode?: PaymentMode
  status?: InvoiceStatus
  overdue?: boolean
  number?: string
  /** Bill number, customer name or code. */
  search?: string
  /** invoice_date, number, grand_total, created_at (prefix - for descending). */
  ordering?: string
  page?: number
  page_size?: number
}

export interface MarkPaidInput {
  payment_mode: PaymentMode
  /** "YYYY-MM-DD"; default today (not before the bill date, not in the future). */
  paid_on?: string | null
}

export interface CancelInput {
  reason: string
  /** Paid bills: how the money was given back (default: how it was paid). Credit bills: leave out. */
  refund_mode?: RefundMode | null
}

// --- credit notes ------------------------------------------------------------------
export interface CreditNoteListItem {
  id: number
  number: string
  note_date: string
  invoice: number
  invoice_number: string
  customer: number
  customer_name: string
  amount: string
  invoice_was: PaymentStatus
  refund_mode: RefundMode
  refund_amount: string
  reason: string
  created_by: string | null
  created_at: string
}

export interface CreditNoteLine {
  line_no: number
  product: number
  product_code: string
  product_name: string
  unit_code: string
  unit_symbol: string
  quantity: string
  unit_price: string
  gross_amount: string
  discount_amount: string
  bill_discount_share: string
  net_amount: string
}

export interface CreditNoteDetail extends CreditNoteListItem {
  customer_code: string
  customer_phone: string
  customer_address: string
  lines: CreditNoteLine[]
}

export interface CreditNoteQuery {
  date_from?: string
  date_to?: string
  customer?: number
  refund_mode?: RefundMode
  invoice_was?: PaymentStatus
  search?: string
  ordering?: string
  page?: number
  page_size?: number
}

// --- outstanding and numbering -----------------------------------------------------
export interface OutstandingCustomer {
  customer_id: number
  code: string
  name: string
  phone: string
  outstanding: string
  unpaid_bills: number
  overdue: string
  overdue_bills: number
  oldest_due_date: string | null
}

export interface OutstandingSummary {
  as_of: string
  total_outstanding: string
  total_overdue: string
  /** Biggest first; the whole list (not paged). */
  customers: OutstandingCustomer[]
}

export interface CustomerOutstanding {
  as_of: string
  customer: CustomerBrief
  outstanding: string
  overdue: string
  unpaid_bills: number
  overdue_bills: number
  /** Unpaid bills, oldest first. */
  invoices: InvoiceListItem[]
}

export interface SequenceInfo {
  series: Series
  prefix: string
  fy_start_year: number
  financial_year: string
  used: number
  last_number: string | null
  next_number: string
}

/** GET sales/sequences/documents/: one number used (a bill or a credit note). */
export interface RegisterRow {
  series: Series
  number: string
  /** The bill's or credit note's date. */
  date: string
  created_at: string
  customer_name: string
  /** Bill total, or the credit note's amount. */
  amount: string
  /** Bills only: cancelled by a credit note. */
  cancelled: boolean
  /** The bill (for a credit note: the bill it cancelled). */
  invoice: number
  /** The credit note (for a cancelled bill: its credit note), or null. */
  credit_note: number | null
  /** The other document's number: a cancelled bill's credit note, or a credit note's bill. */
  related_number: string | null
}

export interface RegisterSummary {
  series: Series
  prefix: string
  /** How many numbers were used on the chosen dates. */
  documents: number
  first_number: string | null
  last_number: string | null
}

export interface DocumentRegister {
  count: number
  next: string | null
  previous: string | null
  period: { date_from: string | null; date_to: string | null }
  /** Per series, for the whole filter (not just this page). */
  summary: RegisterSummary[]
  results: RegisterRow[]
}

export interface RegisterQuery {
  series?: Series
  date_from?: string
  date_to?: string
  /** Part of the number or the customer's name. */
  search?: string
  /** -created_at (default), created_at, number, -number */
  ordering?: string
  page?: number
  page_size?: number
}
