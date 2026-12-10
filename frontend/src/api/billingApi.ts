/**
 * Billing calls to the backend (apps/sales/views.py and the catalogue's
 * billing-screen call; FRONTEND_PLAN.md §6.3, pages 5–13).
 * Ready, but not used while SAMPLE_DATA.billing is on.
 */
import type {
  CancelInput,
  Cart,
  CartBrief,
  CartChanges,
  CartQuery,
  CheckoutInput,
  CreditNoteDetail,
  CreditNoteListItem,
  CreditNoteQuery,
  CustomerOutstanding,
  DocumentRegister,
  InvoiceDetail,
  InvoiceListItem,
  InvoiceQuery,
  ItemChanges,
  MarkPaidInput,
  NewItem,
  OutstandingSummary,
  RegisterQuery,
  ScreenProducts,
  SequenceInfo,
} from './billingTypes.ts'
import { apiFetch, type Page } from './client.ts'

/** Everything the billing pages need from the server. */
export interface BillingApi {
  /** Categories and products for a billing screen, with that channel's prices. */
  screenProducts(channel: 'retail' | 'wholesale', signal?: AbortSignal): Promise<ScreenProducts>

  listCarts(query: CartQuery, signal?: AbortSignal): Promise<Page<CartBrief>>
  getCart(id: string, signal?: AbortSignal): Promise<Cart>
  /** Start a cart (no customer = the walk-in customer). */
  createCart(input: { customer?: number | null; label?: string; note?: string }): Promise<Cart>
  updateCart(id: string, changes: CartChanges): Promise<Cart>
  addItem(id: string, item: NewItem): Promise<Cart>
  updateItem(id: string, itemId: number, changes: ItemChanges): Promise<Cart>
  removeItem(id: string, itemId: number): Promise<Cart>
  clearCart(id: string): Promise<Cart>
  discardCart(id: string): Promise<Cart>
  /** Make the bill. Safe to repeat: a cart already checked out answers with the same bill. */
  checkout(id: string, input: CheckoutInput): Promise<InvoiceDetail>

  listInvoices(query: InvoiceQuery, signal?: AbortSignal): Promise<Page<InvoiceListItem>>
  getInvoice(id: number, signal?: AbortSignal): Promise<InvoiceDetail>
  markPaid(id: number, input: MarkPaidInput): Promise<InvoiceDetail>
  /** Several bills of one customer, all or nothing. */
  markPaidBulk(ids: number[], input: MarkPaidInput): Promise<InvoiceListItem[]>
  undoPaid(id: number, reason: string): Promise<InvoiceDetail>
  /** Cancel the whole bill; the reply is the new credit note. */
  cancelInvoice(id: number, input: CancelInput): Promise<CreditNoteDetail>

  listCreditNotes(query: CreditNoteQuery, signal?: AbortSignal): Promise<Page<CreditNoteListItem>>
  getCreditNote(id: number, signal?: AbortSignal): Promise<CreditNoteDetail>

  outstanding(signal?: AbortSignal): Promise<OutstandingSummary>
  customerOutstanding(customerId: number, signal?: AbortSignal): Promise<CustomerOutstanding>
  sequences(signal?: AbortSignal): Promise<SequenceInfo[]>
  /** The numbers used (bills and credit notes), filtered by series and dates, with a summary per series. */
  numbersUsed(query: RegisterQuery, signal?: AbortSignal): Promise<DocumentRegister>
}

const post = <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'POST', body })

export const serverBillingApi: BillingApi = {
  screenProducts: (channel, signal) => apiFetch('/catalog/products/screen/', { params: { channel }, signal }),

  listCarts: (query, signal) => apiFetch('/sales/carts/', { params: { ...query }, signal }),
  getCart: (id, signal) => apiFetch(`/sales/carts/${id}/`, { signal }),
  createCart: (input) => post('/sales/carts/', input),
  updateCart: (id, changes) => apiFetch(`/sales/carts/${id}/`, { method: 'PATCH', body: changes }),
  addItem: (id, item) => post(`/sales/carts/${id}/items/`, item),
  updateItem: (id, itemId, changes) =>
    apiFetch(`/sales/carts/${id}/items/${itemId}/`, { method: 'PATCH', body: changes }),
  removeItem: (id, itemId) => apiFetch(`/sales/carts/${id}/items/${itemId}/`, { method: 'DELETE' }),
  clearCart: (id) => post(`/sales/carts/${id}/clear/`),
  discardCart: (id) => post(`/sales/carts/${id}/discard/`),
  checkout: (id, input) => post(`/sales/carts/${id}/checkout/`, input),

  listInvoices: (query, signal) => apiFetch('/sales/invoices/', { params: { ...query }, signal }),
  getInvoice: (id, signal) => apiFetch(`/sales/invoices/${id}/`, { signal }),
  markPaid: (id, input) => post(`/sales/invoices/${id}/mark-paid/`, input),
  markPaidBulk: (ids, input) => post('/sales/invoices/mark-paid/', { invoice_ids: ids, ...input }),
  undoPaid: (id, reason) => post(`/sales/invoices/${id}/undo-paid/`, { reason }),
  cancelInvoice: (id, input) => post(`/sales/invoices/${id}/cancel/`, input),

  listCreditNotes: (query, signal) => apiFetch('/sales/credit-notes/', { params: { ...query }, signal }),
  getCreditNote: (id, signal) => apiFetch(`/sales/credit-notes/${id}/`, { signal }),

  outstanding: (signal) => apiFetch('/sales/outstanding/', { signal }),
  customerOutstanding: (customerId, signal) => apiFetch(`/sales/outstanding/${customerId}/`, { signal }),
  sequences: (signal) => apiFetch('/sales/sequences/', { signal }),
  numbersUsed: (query, signal) => apiFetch('/sales/sequences/documents/', { params: { ...query }, signal }),
}
