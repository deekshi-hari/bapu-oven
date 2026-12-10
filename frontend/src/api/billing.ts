/**
 * Billing data hooks (FRONTEND_PLAN.md §6.3, pages 5–13). Components call
 * these; they never call the API themselves. They talk to the backend
 * (apps/sales) through billingApi.ts.
 *
 * Cart changes: every change sends one request and the reply (the whole cart,
 * priced by the server) replaces what is on screen; the screen never guesses
 * totals. All cart changes share one queue ("scope"), so quick clicks are sent
 * one after the other and a late reply can't overwrite a newer one.
 */
import {
  keepPreviousData,
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryClient,
} from '@tanstack/react-query'

import { NEEDS } from '../auth/permissions.ts'
import { usePermission } from '../auth/useAuth.ts'
import { serverBillingApi } from './billingApi.ts'
import type {
  CancelInput,
  Cart,
  CartChanges,
  CartQuery,
  CheckoutInput,
  CreditNoteQuery,
  InvoiceQuery,
  ItemChanges,
  MarkPaidInput,
  NewItem,
  RegisterQuery,
} from './billingTypes.ts'

export const billingApi = serverBillingApi

/** Rows per page on the bill and credit-note lists. */
export const BILLS_PAGE_SIZE = 20

export const billingKeys = {
  all: ['billing'] as const,
  screen: (channel: 'retail' | 'wholesale') => ['billing', 'screen', channel] as const,
  carts: ['billing', 'carts'] as const,
  cartList: (query: CartQuery) => ['billing', 'carts', query] as const,
  cart: (id: string) => ['billing', 'cart', id] as const,
  invoices: ['billing', 'invoices'] as const,
  invoiceList: (query: InvoiceQuery) => ['billing', 'invoices', 'list', query] as const,
  invoice: (id: number) => ['billing', 'invoices', 'detail', id] as const,
  creditNotes: ['billing', 'credit-notes'] as const,
  creditNoteList: (query: CreditNoteQuery) => ['billing', 'credit-notes', 'list', query] as const,
  creditNote: (id: number) => ['billing', 'credit-notes', 'detail', id] as const,
  outstanding: ['billing', 'outstanding'] as const,
  customerOutstanding: (id: number) => ['billing', 'outstanding', id] as const,
  sequences: ['billing', 'sequences'] as const,
  numbersUsed: (query: RegisterQuery) => ['billing', 'sequences', 'documents', query] as const,
}

/** After a bill is made, paid, un-paid or cancelled: everything showing money must refresh. */
function refreshMoney(queryClient: QueryClient) {
  for (const key of [billingKeys.invoices, billingKeys.creditNotes, billingKeys.outstanding, billingKeys.sequences]) {
    void queryClient.invalidateQueries({ queryKey: key })
  }
  void queryClient.invalidateQueries({ queryKey: ['customers'] }) // what they owe, credit status
  void queryClient.invalidateQueries({ queryKey: ['reports'] }) // Home's figures
  void queryClient.invalidateQueries({ queryKey: ['sales'] })
}

// ===========================================================================
// Billing screen
// ===========================================================================
/** Categories and products with this channel's prices. Cached; refreshed when the screen regains focus. */
export function useScreenProducts(channel: 'retail' | 'wholesale') {
  return useQuery({
    queryKey: billingKeys.screen(channel),
    queryFn: ({ signal }) => billingApi.screenProducts(channel, signal),
    placeholderData: keepPreviousData,
  })
}

/** One cart, with live prices. */
export function useCart(id: string | null) {
  return useQuery({
    queryKey: billingKeys.cart(id ?? ''),
    queryFn: ({ signal }) => billingApi.getCart(id as string, signal),
    enabled: id !== null,
    staleTime: 10_000,
  })
}

/** Open and held carts (Held bills page, top bar badge). */
export function useCarts(query: CartQuery, { refetchInterval }: { refetchInterval?: number } = {}) {
  const allowed = usePermission(NEEDS.billing)
  return useQuery({
    queryKey: billingKeys.cartList(query),
    queryFn: ({ signal }) => billingApi.listCarts(query, signal),
    enabled: allowed,
    placeholderData: keepPreviousData,
    refetchInterval,
  })
}

const CART_SCOPE = { id: 'billing-cart' }
export const cartChangeKey = ['billing', 'cart-change'] as const

/** True while a change to any cart is being saved (the screen shows a small spinner). */
export function useCartSaving(): boolean {
  return useIsMutating({ mutationKey: cartChangeKey }) > 0
}

type CartCall =
  | { kind: 'create'; customer?: number | null; label?: string }
  | { kind: 'update'; cartId: string; changes: CartChanges }
  | { kind: 'add'; cartId: string; item: NewItem }
  | { kind: 'item'; cartId: string; itemId: number; changes: ItemChanges }
  | { kind: 'remove'; cartId: string; itemId: number }
  | { kind: 'clear'; cartId: string }
  | { kind: 'discard'; cartId: string }

function callCart(call: CartCall): Promise<Cart> {
  switch (call.kind) {
    case 'create':
      return billingApi.createCart({ customer: call.customer, label: call.label })
    case 'update':
      return billingApi.updateCart(call.cartId, call.changes)
    case 'add':
      return billingApi.addItem(call.cartId, call.item)
    case 'item':
      return billingApi.updateItem(call.cartId, call.itemId, call.changes)
    case 'remove':
      return billingApi.removeItem(call.cartId, call.itemId)
    case 'clear':
      return billingApi.clearCart(call.cartId)
    case 'discard':
      return billingApi.discardCart(call.cartId)
  }
}

/**
 * Every change to a cart. The server's reply (the whole cart) goes straight
 * into the cache, so the screen shows exactly what the server priced.
 */
export function useCartChange() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationKey: cartChangeKey,
    scope: CART_SCOPE,
    mutationFn: callCart,
    onSuccess: (cart, call) => {
      queryClient.setQueryData(billingKeys.cart(cart.id), cart)
      const listChanges = call.kind === 'create' || call.kind === 'discard' || (call.kind === 'update' && call.changes.status)
      if (listChanges || call.kind === 'update') void queryClient.invalidateQueries({ queryKey: billingKeys.carts })
      if (listChanges) void queryClient.invalidateQueries({ queryKey: ['sales', 'carts'] })
    },
  })
}

/** Make the bill. Safe to repeat: a cart already checked out answers with the same bill. */
export function useCheckout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationKey: cartChangeKey,
    scope: CART_SCOPE,
    mutationFn: ({ cartId, input }: { cartId: string; input: CheckoutInput }) => billingApi.checkout(cartId, input),
    onSuccess: (bill, { cartId }) => {
      queryClient.setQueryData(billingKeys.invoice(bill.id), bill)
      void queryClient.invalidateQueries({ queryKey: billingKeys.cart(cartId) })
      void queryClient.invalidateQueries({ queryKey: billingKeys.carts })
      refreshMoney(queryClient)
    },
  })
}

/**
 * "Bill again": a new cart with the same customer and items at today's prices.
 * Items that can't be sold any more are skipped and reported.
 */
export function useBillAgain() {
  const queryClient = useQueryClient()
  return useMutation({
    scope: CART_SCOPE,
    mutationFn: async (billId: number) => {
      const bill = await billingApi.getInvoice(billId)
      let cart = await billingApi.createCart({ customer: bill.channel === 'RETAIL' ? null : bill.customer })
      const skipped: string[] = []
      for (const line of bill.lines) {
        try {
          cart = await billingApi.addItem(cart.id, { product: line.product, quantity: line.quantity })
        } catch {
          skipped.push(line.product_name)
        }
      }
      return { cart, skipped }
    },
    onSuccess: ({ cart }) => {
      queryClient.setQueryData(billingKeys.cart(cart.id), cart)
      void queryClient.invalidateQueries({ queryKey: billingKeys.carts })
    },
  })
}

// ===========================================================================
// Bills
// ===========================================================================
export function useInvoices(query: InvoiceQuery) {
  return useQuery({
    queryKey: billingKeys.invoiceList(query),
    queryFn: ({ signal }) => billingApi.listInvoices(query, signal),
    placeholderData: keepPreviousData,
  })
}

export function useInvoice(id: number) {
  return useQuery({
    queryKey: billingKeys.invoice(id),
    queryFn: ({ signal }) => billingApi.getInvoice(id, signal),
  })
}

export function useMarkPaid() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ ids, input }: { ids: number[]; input: MarkPaidInput }) =>
      ids.length === 1 ? billingApi.markPaid(ids[0], input).then(() => undefined) : billingApi.markPaidBulk(ids, input).then(() => undefined),
    onSettled: () => refreshMoney(queryClient),
  })
}

export function useUndoPaid() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) => billingApi.undoPaid(id, reason),
    onSuccess: (bill) => queryClient.setQueryData(billingKeys.invoice(bill.id), bill),
    onSettled: () => refreshMoney(queryClient),
  })
}

export function useCancelInvoice() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: CancelInput }) => billingApi.cancelInvoice(id, input),
    onSuccess: (note) => queryClient.setQueryData(billingKeys.creditNote(note.id), note),
    onSettled: () => refreshMoney(queryClient),
  })
}

// ===========================================================================
// Credit notes, outstanding, numbering
// ===========================================================================
export function useCreditNotes(query: CreditNoteQuery) {
  return useQuery({
    queryKey: billingKeys.creditNoteList(query),
    queryFn: ({ signal }) => billingApi.listCreditNotes(query, signal),
    placeholderData: keepPreviousData,
  })
}

export function useCreditNote(id: number | undefined) {
  return useQuery({
    queryKey: billingKeys.creditNote(id ?? 0),
    queryFn: ({ signal }) => billingApi.getCreditNote(id ?? 0, signal),
    enabled: id !== undefined,
  })
}

/** Who owes money (the whole list; sorting and "overdue only" happen on the page). */
export function useOutstandingSummary() {
  const allowed = usePermission(NEEDS.outstanding)
  return useQuery({
    queryKey: billingKeys.outstanding,
    queryFn: ({ signal }) => billingApi.outstanding(signal),
    enabled: allowed,
  })
}

export function useCustomerOutstanding(customerId: number) {
  return useQuery({
    queryKey: billingKeys.customerOutstanding(customerId),
    queryFn: ({ signal }) => billingApi.customerOutstanding(customerId, signal),
  })
}

export function useSequences() {
  return useQuery({ queryKey: billingKeys.sequences, queryFn: ({ signal }) => billingApi.sequences(signal) })
}

/** The numbers used, filtered (Bill numbers page). */
export function useNumbersUsed(query: RegisterQuery) {
  return useQuery({
    queryKey: billingKeys.numbersUsed(query),
    queryFn: ({ signal }) => billingApi.numbersUsed(query, signal),
    placeholderData: keepPreviousData,
  })
}
