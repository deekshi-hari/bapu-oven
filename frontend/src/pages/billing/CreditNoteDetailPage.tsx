import { ArrowLeft, FileMinus, Printer } from 'lucide-react'
import { Link, useParams } from 'react-router'

import { useCreditNote } from '../../api/billing.ts'
import { ApiError } from '../../api/client.ts'
import Badge from '../../components/ui/Badge.tsx'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatQuantity, PAYMENT_MODE_LABEL } from '../../lib/billingFormat.ts'
import { formatDate, formatDateTime, formatMoney, plural } from '../../lib/format.ts'

/** Page 10: one credit note in full (FRONTEND_PLAN.md §6.3). Read only: credit notes never change. */
export default function CreditNoteDetailPage() {
  const id = Number(useParams().id)
  const { data: note, isPending, isError, error, refetch } = useCreditNote(id)
  const toast = useToast()
  const back = (
    <Link to="/credit-notes" className="inline-flex items-center gap-1.5 text-sm font-medium text-gold-600 hover:text-gold-500">
      <ArrowLeft aria-hidden className="size-4" /> Credit notes
    </Link>
  )

  if (isPending) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }
  if (isError) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        {back}
        {error instanceof ApiError && error.status === 404 ? (
          <EmptyState icon={<FileMinus />} title="Credit note not found">
            It doesn’t exist, or it isn’t one you can see.
          </EmptyState>
        ) : (
          <LoadError what="the credit note" error={error} onRetry={() => void refetch()} />
        )}
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        back={back}
        title={<span className="font-mono">{note.number}</span>}
        subtitle={`${formatDateTime(note.created_at)}${note.created_by ? ` · by ${note.created_by}` : ''}`}
        actions={
          <button
            type="button"
            onClick={() => toast.show({ tone: 'info', title: 'Printing isn’t set up yet', message: 'Credit notes print with the printing page (plan page 31).' })}
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100"
          >
            <Printer aria-hidden className="size-4" /> Print
          </button>
        }
      />

      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Cancelled bill">
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between gap-3">
              <dt className="text-cocoa-600">Bill</dt>
              <dd>
                <Link to={`/bills/${note.invoice}`} className="font-mono font-semibold text-cocoa-900 underline">
                  {note.invoice_number}
                </Link>
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-cocoa-600">The bill was</dt>
              <dd>{note.invoice_was === 'PAID' ? <Badge tone="success">Paid</Badge> : <Badge tone="warning">On credit</Badge>}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-cocoa-600">Reason</dt>
              <dd className="text-right text-cocoa-900">{note.reason}</dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-cocoa-600">Date</dt>
              <dd className="text-cocoa-900">{formatDate(note.note_date)}</dd>
            </div>
          </dl>
        </Card>
        <Card title="Money">
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between gap-3">
              <dt className="text-cocoa-600">Amount of the bill</dt>
              <dd className="font-semibold text-cocoa-900">
                <Money value={note.amount} />
              </dd>
            </div>
            <div className="flex justify-between gap-3">
              <dt className="text-cocoa-600">Given back</dt>
              <dd className="text-right text-cocoa-900">
                {note.refund_mode === 'NONE' ? (
                  'Nothing: it was on credit, so it is no longer owed'
                ) : (
                  <>
                    <Money value={note.refund_amount} className="font-semibold" /> by {PAYMENT_MODE_LABEL[note.refund_mode]}
                  </>
                )}
              </dd>
            </div>
          </dl>
        </Card>
      </div>

      <Card title="Customer">
        {!note.customer_phone && !note.customer_address ? (
          <p className="text-sm text-cocoa-800">{note.customer_name}</p>
        ) : (
          <div className="space-y-0.5 text-sm">
            <p className="font-semibold text-cocoa-900">{note.customer_name}</p>
            <p className="text-cocoa-600">{note.customer_code}</p>
            <p className="text-cocoa-800">{note.customer_phone}</p>
            {note.customer_address && <p className="text-cocoa-700">{note.customer_address}</p>}
          </div>
        )}
      </Card>

      <Card title={plural(note.lines.length, 'item')}>
        <ul className="divide-y divide-cocoa-900/8 text-sm">
          {note.lines.map((line) => (
            <li key={line.line_no} className="flex items-start justify-between gap-3 py-2.5">
              <span>
                <span className="block font-medium text-cocoa-900">{line.product_name}</span>
                <span className="block text-xs text-cocoa-600">
                  {formatQuantity(line.quantity, line.unit_symbol)} × {formatMoney(line.unit_price)}
                </span>
              </span>
              <span className="font-semibold text-cocoa-900">
                <Money value={line.net_amount} />
              </span>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex items-baseline justify-between border-t border-cocoa-900/10 pt-3">
          <span className="font-semibold text-cocoa-900">Total</span>
          <span className="text-xl font-bold text-cocoa-900">
            <Money value={note.amount} />
          </span>
        </div>
      </Card>
    </div>
  )
}
