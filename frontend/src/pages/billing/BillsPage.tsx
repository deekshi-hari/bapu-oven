import { useCallback, useState } from 'react'
import { CheckCheck, FileText, Info, X } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { BILLS_PAGE_SIZE, useInvoices } from '../../api/billing.ts'
import type { InvoiceListItem } from '../../api/billingTypes.ts'
import { useCustomers } from '../../api/customers.ts'
import { usePermission } from '../../auth/useAuth.ts'
import { CancelledBadge, ChannelBadge, PaymentBadge } from '../../components/billing/BillBadges.tsx'
import DateRangeFilter from '../../components/billing/DateRangeFilter.tsx'
import MarkPaidDialog from '../../components/billing/MarkPaidDialog.tsx'
import ButtonLink from '../../components/ui/ButtonLink.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Pagination from '../../components/ui/Pagination.tsx'
import SearchInput from '../../components/ui/SearchInput.tsx'
import Select from '../../components/ui/Select.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { billsTotal, PAYMENT_MODE_LABEL } from '../../lib/billingFormat.ts'
import { DATE_PRESET_LABEL } from '../../lib/dateRanges.ts'
import { formatDateTime, formatMoney, plural } from '../../lib/format.ts'
import { useBackToFirstPageIfGone } from '../../lib/usePageParam.ts'
import { BILL_SORTS, PAYMENT_FILTERS, useBillFilters } from './useBillFilters.ts'

/** Can this bill be ticked for "Mark paid"? Unpaid and not cancelled. */
const unpaid = (b: InvoiceListItem) => b.payment_status === 'CREDIT' && b.status === 'FINALIZED'

/**
 * Page 7: Bills (FRONTEND_PLAN.md §6.3). Every bill for the Owner and
 * Manager; a cashier sees today's bills, unpaid bills and bills whose payment
 * changed today. Tick unpaid bills of one customer to mark them paid together.
 */
export default function BillsPage() {
  const { filters, query, update, filtered } = useBillFilters()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useInvoices(query)
  const goToPage = useCallback((page: number) => update({ page }), [update])
  useBackToFirstPageIfGone(error, filters.page, goToPage)
  const seesAll = usePermission('sales.view_history')
  const canRecord = usePermission('payments.record')
  const [picked, setPicked] = useState<InvoiceListItem[]>([])
  const [marking, setMarking] = useState(false)
  const toast = useToast()

  // A new list (other filters or page): start the ticking again.
  const listKey = JSON.stringify(query)
  const [pickedFor, setPickedFor] = useState(listKey)
  if (pickedFor !== listKey) {
    setPickedFor(listKey)
    setPicked([])
  }

  const toggle = (bill: InvoiceListItem) =>
    setPicked((list) => (list.some((b) => b.id === bill.id) ? list.filter((b) => b.id !== bill.id) : [...list, bill]))
  const tickable = (bill: InvoiceListItem) => canRecord && unpaid(bill) && (picked.length === 0 || picked[0].customer === bill.customer)

  return (
    <div className="mx-auto max-w-7xl space-y-6 pb-16">
      <PageHeader
        title="Bills"
        subtitle={data ? `${plural(data.count, 'bill')} · ${filters.preset === 'custom' ? 'chosen dates' : DATE_PRESET_LABEL[filters.preset].toLowerCase()}` : 'Every bill made'}
        actions={
          <ButtonLink to="/billing" variant="primary">
            New bill
          </ButtonLink>
        }
      />
      {!seesAll && (
        <p className="flex items-start gap-2 text-sm text-cocoa-700">
          <Info aria-hidden className="mt-0.5 size-4 shrink-0 text-gold-600" />
          You see today’s bills, every unpaid bill, and bills whose payment changed today.
        </p>
      )}

      <Filters />

      {isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the bills" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<FileText />} title="No bills match">
          {filtered || filters.preset !== 'today' ? (
            <button
              type="button"
              className="font-medium text-gold-600 hover:underline"
              onClick={() => update({ preset: 'today', from: '', to: '', customer: null, channel: '', payment: '', status: '', search: '' })}
            >
              Show today’s bills
            </button>
          ) : (
            'Bills made today show here.'
          )}
        </EmptyState>
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <BillTable bills={data.results} picked={picked} tickable={tickable} onToggle={toggle} showTicks={canRecord && data.results.some(unpaid)} />
          <BillCards bills={data.results} picked={picked} tickable={tickable} onToggle={toggle} showTicks={canRecord} />
          <Pagination page={filters.page} pageSize={BILLS_PAGE_SIZE} count={data.count} onPage={goToPage} />
        </div>
      )}

      {picked.length > 0 && (
        <div className="fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-30 mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3 rounded-2xl bg-cocoa-900 px-4 py-3 text-cream-50 shadow-xl lg:bottom-6 lg:left-[calc(16rem+1.5rem)]">
          <p className="text-sm">
            <span className="font-semibold">{plural(picked.length, 'bill')}</span> of {picked[0].customer_name} ·{' '}
            <span className="font-semibold tabular-nums">{formatMoney(billsTotal(picked))}</span>
          </p>
          <div className="flex gap-2">
            <button type="button" onClick={() => setPicked([])} className="inline-flex h-10 items-center gap-1 rounded-xl px-3 text-sm font-medium text-cream-100 hover:bg-white/10">
              <X aria-hidden className="size-4" /> Clear
            </button>
            <button
              type="button"
              onClick={() => setMarking(true)}
              className="inline-flex h-10 items-center gap-1.5 rounded-xl bg-cream-50 px-4 text-sm font-semibold text-cocoa-900 hover:bg-cream-100"
            >
              <CheckCheck aria-hidden className="size-4" /> Mark paid
            </button>
          </div>
        </div>
      )}
      {marking && (
        <MarkPaidDialog
          bills={picked}
          onClose={() => setMarking(false)}
          onDone={(count, total, mode) => {
            setMarking(false)
            setPicked([])
            toast.show({ title: `${plural(count, 'bill')} marked paid`, message: `${formatMoney(total)} by ${PAYMENT_MODE_LABEL[mode]}.` })
          }}
        />
      )}
    </div>
  )
}

function Filters() {
  const { filters, update } = useBillFilters()
  const { data: customers } = useCustomers({ page_size: 200, ordering: 'name' })
  return (
    <div className="space-y-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.4fr)_repeat(3,minmax(0,1fr))]">
        <div className="sm:col-span-2 lg:col-span-1">
          <SearchInput label="Search bills" placeholder="Bill number or customer" value={filters.search} onChange={(search) => update({ search })} />
        </div>
        <Select label="Customer" hideLabel value={filters.customer ?? ''} onChange={(e) => update({ customer: Number(e.target.value) || null })}>
          <option value="">All customers</option>
          {(customers?.results ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </Select>
        <Select label="Payment" hideLabel value={filters.payment} onChange={(e) => update({ payment: e.target.value as typeof filters.payment })}>
          {PAYMENT_FILTERS.map((p) => (
            <option key={p.value} value={p.value}>
              {p.label}
            </option>
          ))}
        </Select>
        <Select label="Sort by" hideLabel value={filters.sort} onChange={(e) => update({ sort: e.target.value })}>
          {BILL_SORTS.map((s) => (
            <option key={s.value} value={s.value}>
              Sort: {s.label}
            </option>
          ))}
        </Select>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <DateRangeFilter preset={filters.preset} from={filters.from} to={filters.to} onChange={update} />
        <Select label="Counter or wholesale" hideLabel value={filters.channel} onChange={(e) => update({ channel: e.target.value as typeof filters.channel })}>
          <option value="">Counter and wholesale</option>
          <option value="RETAIL">Counter bills</option>
          <option value="WHOLESALE">Wholesale bills</option>
        </Select>
        <Select label="Cancelled" hideLabel value={filters.status} onChange={(e) => update({ status: e.target.value as typeof filters.status })}>
          <option value="">Cancelled or not</option>
          <option value="FINALIZED">Not cancelled</option>
          <option value="CANCELLED">Cancelled only</option>
        </Select>
      </div>
    </div>
  )
}

interface ListProps {
  bills: InvoiceListItem[]
  picked: InvoiceListItem[]
  tickable: (bill: InvoiceListItem) => boolean
  onToggle: (bill: InvoiceListItem) => void
  showTicks: boolean
}

function Tick({ bill, picked, tickable, onToggle }: Omit<ListProps, 'bills' | 'showTicks'> & { bill: InvoiceListItem }) {
  if (!unpaid(bill)) return null
  const on = picked.some((b) => b.id === bill.id)
  const allowed = on || tickable(bill)
  return (
    <input
      type="checkbox"
      checked={on}
      disabled={!allowed}
      onChange={() => onToggle(bill)}
      onClick={(e) => e.stopPropagation()}
      aria-label={`Tick ${bill.number} to mark paid`}
      title={allowed ? 'Tick to mark paid' : 'Only bills of one customer can be marked paid together'}
      className="size-5 accent-cocoa-900 disabled:opacity-30"
    />
  )
}

function BillTable({ bills, picked, tickable, onToggle, showTicks }: ListProps) {
  const navigate = useNavigate()
  return (
    <div className="hidden overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8 md:block">
      <table className="w-full text-sm">
        <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
          <tr>
            {showTicks && <th className="w-10 px-4 py-3"><span className="sr-only">Tick</span></th>}
            <th className="px-4 py-3 font-medium">Bill</th>
            <th className="px-4 py-3 font-medium">Customer</th>
            <th className="px-4 py-3 text-right font-medium">Total</th>
            <th className="px-4 py-3 font-medium">Payment</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-cocoa-900/8">
          {bills.map((bill) => (
            <tr
              key={bill.id}
              onClick={() => navigate(`/bills/${bill.id}`)}
              className={`clickable hover:bg-cream-50 ${bill.status === 'CANCELLED' ? 'text-cocoa-500' : ''} ${picked.some((b) => b.id === bill.id) ? 'bg-cream-100' : ''}`}
            >
              {showTicks && (
                <td className="px-4 py-3">
                  <Tick bill={bill} picked={picked} tickable={tickable} onToggle={onToggle} />
                </td>
              )}
              <td className="px-4 py-3">
                <Link to={`/bills/${bill.id}`} onClick={(e) => e.stopPropagation()} className={`font-mono font-semibold hover:underline ${bill.status === 'CANCELLED' ? 'text-cocoa-500 line-through' : 'text-cocoa-900'}`}>
                  {bill.number}
                </Link>
                <p className="mt-0.5 text-xs text-cocoa-500">{formatDateTime(bill.created_at)}</p>
              </td>
              <td className="px-4 py-3">
                <p className="font-medium text-cocoa-900">{bill.channel === 'RETAIL' ? 'Walk-in customer' : bill.customer_name}</p>
                <p className="mt-0.5">
                  <ChannelBadge channel={bill.channel} />
                </p>
              </td>
              <td className="px-4 py-3 text-right font-semibold whitespace-nowrap text-cocoa-900">
                <Money value={bill.grand_total} />
              </td>
              <td className="px-4 py-3">
                <span className="flex flex-wrap gap-1.5">
                  <PaymentBadge bill={bill} />
                  <CancelledBadge status={bill.status} />
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function BillCards({ bills, picked, tickable, onToggle, showTicks }: ListProps) {
  return (
    <ul className="space-y-2 md:hidden">
      {bills.map((bill) => (
        <li key={bill.id} className="flex items-start gap-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
          {showTicks && unpaid(bill) && (
            <span className="pt-0.5">
              <Tick bill={bill} picked={picked} tickable={tickable} onToggle={onToggle} />
            </span>
          )}
          <Link to={`/bills/${bill.id}`} className="min-w-0 flex-1">
            <span className="flex items-start justify-between gap-3">
              <span className="min-w-0">
                <span className={`block font-mono font-semibold ${bill.status === 'CANCELLED' ? 'text-cocoa-500 line-through' : 'text-cocoa-900'}`}>{bill.number}</span>
                <span className="block truncate text-sm text-cocoa-700">{bill.channel === 'RETAIL' ? 'Walk-in customer' : bill.customer_name}</span>
                <span className="block text-xs text-cocoa-500">{formatDateTime(bill.created_at)}</span>
              </span>
              <span className="shrink-0 font-semibold text-cocoa-900">
                <Money value={bill.grand_total} />
              </span>
            </span>
            <span className="mt-2 flex flex-wrap gap-1.5">
              <ChannelBadge channel={bill.channel} />
              <PaymentBadge bill={bill} />
              <CancelledBadge status={bill.status} />
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
