import { useCallback, useMemo } from 'react'

import { BILLS_PAGE_SIZE } from '../../api/billing.ts'
import type { Channel, InvoiceQuery, InvoiceStatus } from '../../api/billingTypes.ts'
import { DATE_PRESETS, presetRange, type DatePreset } from '../../lib/dateRanges.ts'
import { shopToday } from '../../lib/dates.ts'
import { useUrlParams } from '../../lib/useUrlParams.ts'

export const PAYMENT_FILTERS = [
  { value: '', label: 'Any payment' },
  { value: 'CASH', label: 'Paid · Cash' },
  { value: 'UPI', label: 'Paid · UPI' },
  { value: 'CREDIT', label: 'Credit (not paid)' },
  { value: 'OVERDUE', label: 'Overdue' },
] as const
export type PaymentFilter = (typeof PAYMENT_FILTERS)[number]['value']

export const BILL_SORTS = [
  { value: '', label: 'Newest first' },
  { value: 'invoice_date,created_at', label: 'Oldest first' },
  { value: '-grand_total', label: 'Biggest total' },
  { value: 'number', label: 'Bill number' },
]

export interface BillFilters {
  preset: DatePreset
  from: string
  to: string
  customer: number | null
  channel: Channel | ''
  payment: PaymentFilter
  status: InvoiceStatus | ''
  search: string
  sort: string
  page: number
}

/**
 * The bill list's filters, kept in the address (/bills?when=month&pay=OVERDUE …)
 * so the back button and a reload keep them. Default: today's bills.
 * Any change except the page goes back to page 1.
 */
export function useBillFilters() {
  const [params, changeParams] = useUrlParams()

  const filters = useMemo<BillFilters>(() => {
    const preset = params.get('when') as DatePreset | null
    const payment = params.get('pay') ?? ''
    return {
      preset: preset && DATE_PRESETS.includes(preset) ? preset : 'today',
      from: params.get('from') ?? '',
      to: params.get('to') ?? '',
      customer: Number(params.get('customer')) || null,
      channel: (['RETAIL', 'WHOLESALE'].includes(params.get('channel') ?? '') ? params.get('channel') : '') as Channel | '',
      payment: (PAYMENT_FILTERS.some((p) => p.value === payment) ? payment : '') as PaymentFilter,
      status: (['FINALIZED', 'CANCELLED'].includes(params.get('status') ?? '') ? params.get('status') : '') as InvoiceStatus | '',
      search: params.get('q') ?? '',
      sort: params.get('sort') ?? '',
      page: Math.max(1, Number(params.get('page')) || 1),
    }
  }, [params])

  const query = useMemo<InvoiceQuery>(() => {
    const q: InvoiceQuery = { page: filters.page, page_size: BILLS_PAGE_SIZE }
    const range = filters.preset === 'custom' ? { from: filters.from, to: filters.to } : presetRange(filters.preset, shopToday())
    if (range.from) q.date_from = range.from
    if (range.to) q.date_to = range.to
    if (filters.customer) q.customer = filters.customer
    if (filters.channel) q.channel = filters.channel
    if (filters.payment === 'CASH' || filters.payment === 'UPI') {
      q.payment_status = 'PAID'
      q.payment_mode = filters.payment
    } else if (filters.payment === 'CREDIT') q.payment_status = 'CREDIT'
    else if (filters.payment === 'OVERDUE') q.overdue = true
    if (filters.status) q.status = filters.status
    if (filters.search) q.search = filters.search
    if (filters.sort) q.ordering = filters.sort
    return q
  }, [filters])

  const update = useCallback(
    (changes: Partial<BillFilters>) =>
      changeParams(
        (next) => {
          const set = (key: string, value: string | number | null | undefined, fallback = '') =>
            value !== null && value !== undefined && String(value) !== fallback && String(value) !== '' ? next.set(key, String(value)) : next.delete(key)
          if (changes.preset !== undefined) set('when', changes.preset, 'today')
          if (changes.from !== undefined) set('from', changes.from)
          if (changes.to !== undefined) set('to', changes.to)
          if (changes.customer !== undefined) set('customer', changes.customer)
          if (changes.channel !== undefined) set('channel', changes.channel)
          if (changes.payment !== undefined) set('pay', changes.payment)
          if (changes.status !== undefined) set('status', changes.status)
          if (changes.search !== undefined) set('q', changes.search)
          if (changes.sort !== undefined) set('sort', changes.sort)
          if (changes.page !== undefined) set('page', changes.page, '1')
          else next.delete('page')
        },
        { replace: changes.search !== undefined },
      ),
    [changeParams],
  )

  const filtered = Boolean(filters.customer || filters.channel || filters.payment || filters.status || filters.search)
  return { filters, query, update, filtered }
}
