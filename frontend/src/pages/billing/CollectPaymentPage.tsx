import { useState } from 'react'
import { ArrowLeft, CalendarDays, CheckCheck, HandCoins, Navigation, Phone, TriangleAlert } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useCustomerOutstanding } from '../../api/billing.ts'
import type { InvoiceListItem } from '../../api/billingTypes.ts'
import { ApiError } from '../../api/client.ts'
import { useCustomer } from '../../api/customers.ts'
import { usePermission } from '../../auth/useAuth.ts'
import MarkPaidDialog from '../../components/billing/MarkPaidDialog.tsx'
import CreditStatusBadge from '../../components/customers/CreditStatusBadge.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { billsTotal, PAYMENT_MODE_LABEL } from '../../lib/billingFormat.ts'
import { daysBetween } from '../../lib/dates.ts'
import { formatDate, formatMoney, formatShortDate, plural } from '../../lib/format.ts'
import { directionsUrl } from '../../lib/maps.ts'

/**
 * Page 12: collect payment from one customer (FRONTEND_PLAN.md §6.3). Their
 * unpaid bills, oldest first, all ticked; choose Cash or UPI and the date, and
 * mark them paid in one go (in full only; all or nothing). People with
 * `sales.view_history` but not `payments.record` can look without marking.
 */
export default function CollectPaymentPage() {
  const customerId = Number(useParams().customerId)
  const { data, isPending, isError, error, refetch } = useCustomerOutstanding(customerId)
  const { data: customer } = useCustomer(customerId)
  const canRecord = usePermission('payments.record')
  const [unticked, setUnticked] = useState<number[]>([])
  const [marking, setMarking] = useState(false)
  const toast = useToast()

  const back = (
    <Link to="/outstanding" className="inline-flex items-center gap-1.5 text-sm font-medium text-gold-600 hover:text-gold-500">
      <ArrowLeft aria-hidden className="size-4" /> Outstanding
    </Link>
  )

  if (isPending) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-72 w-full" />
      </div>
    )
  }
  if (isError) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        {back}
        {error instanceof ApiError && error.status === 404 ? (
          <EmptyState icon={<HandCoins />} title="Customer not found">
            Only wholesale customers have bills to collect.
          </EmptyState>
        ) : (
          <LoadError what="the unpaid bills" error={error} onRetry={() => void refetch()} />
        )}
      </div>
    )
  }

  const bills = data.invoices
  const picked = bills.filter((b) => !unticked.includes(b.id))
  const credit = customer?.credit
  const total = billsTotal(picked)

  return (
    <div className="mx-auto max-w-4xl space-y-6 pb-40 md:pb-28">
      <PageHeader
        back={back}
        title={data.customer.name}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-sm">
            <span>{data.customer.code}</span>
            {data.customer.phone && (
              <a href={`tel:+91${data.customer.phone}`} className="inline-flex items-center gap-1 font-medium text-cocoa-800 hover:underline">
                <Phone aria-hidden className="size-3.5" /> {data.customer.phone}
              </a>
            )}
            {credit && <CreditStatusBadge status={credit.status} />}
          </span>
        }
        actions={
          customer?.latitude && customer.longitude ? (
            <a
              href={directionsUrl(customer.latitude, customer.longitude, customer.name, customer.map_url)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100"
            >
              <Navigation aria-hidden className="size-4" /> Directions
            </a>
          ) : undefined
        }
      />
      {credit?.credit_hold && (
        <p className="flex items-start gap-2 rounded-xl bg-purple-50 px-4 py-3 text-sm text-purple-900 ring-1 ring-purple-200">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" /> Credit on hold{credit.credit_hold_reason ? `: ${credit.credit_hold_reason}` : '.'}
        </p>
      )}

      <dl className="grid grid-cols-2 gap-3 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-cocoa-900/8 sm:grid-cols-3">
        <div>
          <dt className="text-sm text-cocoa-600">Owes</dt>
          <dd className="mt-1 text-2xl font-semibold text-cocoa-900">
            <Money value={data.outstanding} />
          </dd>
          <dd className="text-xs text-cocoa-500">{plural(data.unpaid_bills, 'unpaid bill')}</dd>
        </div>
        <div>
          <dt className="text-sm text-cocoa-600">Overdue</dt>
          <dd className={`mt-1 text-2xl font-semibold ${data.overdue_bills ? 'text-overdue' : 'text-cocoa-900'}`}>
            <Money value={data.overdue} />
          </dd>
          <dd className="text-xs text-cocoa-500">{plural(data.overdue_bills, 'bill')} past the due date</dd>
        </div>
        <div className="col-span-2 sm:col-span-1">
          <dt className="text-sm text-cocoa-600">As of</dt>
          <dd className="mt-1 text-lg font-semibold text-cocoa-900">{formatDate(data.as_of)}</dd>
          {credit && Number(credit.credit_limit) > 0 && (
            <dd className="text-xs text-cocoa-500">
              Credit limit <Money value={credit.credit_limit} />
            </dd>
          )}
        </div>
      </dl>

      {bills.length === 0 ? (
        <EmptyState icon={<CheckCheck />} title={`${data.customer.name} owes nothing`}>
          Every bill is paid.
        </EmptyState>
      ) : (
        <section aria-label="Unpaid bills" className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-cocoa-900">Unpaid bills, oldest first</h2>
            {canRecord && (
              <div className="flex gap-2 text-sm">
                <button type="button" onClick={() => setUnticked([])} className="rounded-lg px-2.5 py-1.5 font-medium text-gold-600 hover:bg-cream-100">
                  Select all
                </button>
                {data.overdue_bills > 0 && (
                  <button
                    type="button"
                    onClick={() => setUnticked(bills.filter((b) => !b.is_overdue).map((b) => b.id))}
                    className="rounded-lg px-2.5 py-1.5 font-medium text-gold-600 hover:bg-cream-100"
                  >
                    Select overdue only
                  </button>
                )}
              </div>
            )}
          </div>
          <ul className="divide-y divide-cocoa-900/8 overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8">
            {bills.map((bill) => (
              <BillRow
                key={bill.id}
                bill={bill}
                asOf={data.as_of}
                ticked={!unticked.includes(bill.id)}
                canTick={canRecord}
                onToggle={() => setUnticked((list) => (list.includes(bill.id) ? list.filter((id) => id !== bill.id) : [...list, bill.id]))}
              />
            ))}
          </ul>
        </section>
      )}

      {canRecord && bills.length > 0 && (
        <div className="fixed inset-x-3 bottom-[calc(4.5rem+env(safe-area-inset-bottom))] z-30 mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3 rounded-2xl bg-cocoa-900 px-4 py-3 text-cream-50 shadow-xl lg:bottom-6 lg:left-[calc(16rem+1.5rem)]">
          <p className="text-sm">
            Selected: <span className="font-semibold">{plural(picked.length, 'bill')}</span> ·{' '}
            <span className="font-semibold tabular-nums">{formatMoney(total)}</span>
          </p>
          <button
            type="button"
            disabled={picked.length === 0}
            onClick={() => setMarking(true)}
            className="inline-flex h-11 items-center gap-1.5 rounded-xl bg-cream-50 px-4 text-sm font-semibold text-cocoa-900 hover:bg-cream-100 disabled:opacity-50"
          >
            <CheckCheck aria-hidden className="size-4" /> Mark {plural(picked.length, 'bill')} paid: {formatMoney(total)}
          </button>
        </div>
      )}
      {marking && (
        <MarkPaidDialog
          bills={picked}
          onClose={() => setMarking(false)}
          onDone={(count, paid, mode) => {
            setMarking(false)
            setUnticked([])
            toast.show({ title: `${plural(count, 'bill')} marked paid`, message: `${formatMoney(paid)} from ${data.customer.name} by ${PAYMENT_MODE_LABEL[mode]}.` })
          }}
        />
      )}
    </div>
  )
}

function BillRow({
  bill,
  asOf,
  ticked,
  canTick,
  onToggle,
}: {
  bill: InvoiceListItem
  asOf: string
  ticked: boolean
  canTick: boolean
  onToggle: () => void
}) {
  const late = bill.is_overdue && bill.due_date ? daysBetween(bill.due_date, asOf) : 0
  return (
    <li className={`flex items-center gap-3 px-4 py-3 ${ticked && canTick ? 'bg-cream-50' : ''}`}>
      {canTick && (
        <input
          type="checkbox"
          checked={ticked}
          onChange={onToggle}
          aria-label={`Include ${bill.number}`}
          className="size-5 shrink-0 accent-cocoa-900"
        />
      )}
      <div className="min-w-0 flex-1">
        <Link to={`/bills/${bill.id}`} className="font-mono font-semibold text-cocoa-900 hover:underline">
          {bill.number}
        </Link>
        <p className="text-xs text-cocoa-600">
          {formatDate(bill.invoice_date)}
          {bill.due_date && ` · due ${formatShortDate(bill.due_date)}`}
        </p>
        {late > 0 && (
          <p className="inline-flex items-center gap-1 text-xs font-semibold text-overdue">
            <CalendarDays aria-hidden className="size-3.5" /> Overdue {plural(late, 'day')}
          </p>
        )}
      </div>
      <p className="font-semibold text-cocoa-900">
        <Money value={bill.grand_total} />
      </p>
    </li>
  )
}
