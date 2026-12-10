import { useState, type ReactNode } from 'react'
import { ArrowLeft, Ban, CheckCheck, FileMinus, Printer, Repeat2, Undo2 } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'

import { useBillAgain, useCancelInvoice, useCreditNote, useInvoice, useUndoPaid } from '../../api/billing.ts'
import type { InvoiceDetail, RefundMode } from '../../api/billingTypes.ts'
import { ApiError } from '../../api/client.ts'
import { NEEDS } from '../../auth/permissions.ts'
import { usePermission } from '../../auth/useAuth.ts'
import { CancelledBadge, ChannelBadge, PaymentBadge } from '../../components/billing/BillBadges.tsx'
import MarkPaidDialog from '../../components/billing/MarkPaidDialog.tsx'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Card from '../../components/ui/Card.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import Textarea from '../../components/ui/Textarea.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatQuantity, PAYMENT_MODE_LABEL, REFUND_MODE_LABEL } from '../../lib/billingFormat.ts'
import { daysBetween, shopToday } from '../../lib/dates.ts'
import { fromPaise, toPaise } from '../../lib/decimal.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'
import { formatDate, formatDateTime, formatMoney, plural } from '../../lib/format.ts'
import { addOpenBill } from './useOpenBills.ts'

/** Credit warnings accepted at checkout, in words. */
const WARNING_WORDS: Record<string, string> = {
  CREDIT_ON_HOLD: 'Their credit was on hold',
  CREDIT_OVERDUE: 'They had bills past their due date',
  CREDIT_CASH_CUSTOMER: 'They normally pay cash (no credit limit)',
  CREDIT_LIMIT_EXCEEDED: 'The bill took them over their credit limit',
}

type Action = 'mark-paid' | 'undo-paid' | 'cancel' | null

/**
 * Page 8: one bill in full (FRONTEND_PLAN.md §6.3): header, the customer as
 * printed, the lines, totals, payment, and the actions each person may take.
 * A bill never changes; only its payment and "cancelled" do.
 */
export default function BillDetailPage() {
  const id = Number(useParams().id)
  const { data: bill, isPending, isError, error, refetch } = useInvoice(id)
  const [action, setAction] = useState<Action>(null)
  const toast = useToast()

  if (isPending) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  }
  if (isError) {
    return (
      <div className="mx-auto max-w-5xl space-y-4">
        <BackLink />
        {error instanceof ApiError && error.status === 404 ? (
          <EmptyState icon={<FileMinus />} title="Bill not found">
            It doesn’t exist, or it isn’t one you can see.
          </EmptyState>
        ) : (
          <LoadError what="the bill" error={error} onRetry={() => void refetch()} />
        )}
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        back={<BackLink />}
        title={<span className="font-mono">{bill.number}</span>}
        subtitle={
          <span className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <span>
              {formatDateTime(bill.created_at)} · by {bill.finalized_by}
            </span>
            <ChannelBadge channel={bill.channel} />
            <PaymentBadge bill={bill} />
            <CancelledBadge status={bill.status} />
          </span>
        }
        actions={<Actions bill={bill} onAction={setAction} />}
      />
      {bill.status === 'CANCELLED' && bill.credit_note && <CancelledBanner bill={bill} />}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Card title={plural(bill.lines.length, 'item')}>
          <Lines bill={bill} />
          <Totals bill={bill} />
        </Card>
        <div className="space-y-6">
          <Card title="Customer">
            {bill.channel === 'RETAIL' ? (
              <p className="text-cocoa-800">Walk-in customer (counter bill)</p>
            ) : (
              <div className="space-y-1 text-sm">
                <Link to={`/customers/${bill.customer}`} className="font-semibold text-cocoa-900 hover:underline">
                  {bill.customer_name}
                </Link>
                <p className="text-cocoa-600">{bill.customer_code}</p>
                {bill.customer_phone && <p className="text-cocoa-800">{bill.customer_phone}</p>}
                {bill.customer_address && <p className="text-cocoa-700">{bill.customer_address}</p>}
                <p className="pt-1 text-xs text-cocoa-500">As printed on the bill.</p>
              </div>
            )}
          </Card>
          <PaymentCard bill={bill} />
          {(bill.acknowledged_warnings.length > 0 || bill.note) && (
            <Card title="Notes">
              {bill.acknowledged_warnings.length > 0 && (
                <div className="text-sm">
                  <p className="font-medium text-cocoa-800">Credit warnings accepted at checkout:</p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-5 text-cocoa-700">
                    {bill.acknowledged_warnings.map((code) => (
                      <li key={code}>{WARNING_WORDS[code] ?? code}</li>
                    ))}
                  </ul>
                </div>
              )}
              {bill.note && <p className="mt-3 text-sm text-cocoa-800">{bill.note}</p>}
            </Card>
          )}
        </div>
      </div>

      {action === 'mark-paid' && (
        <MarkPaidDialog
          bills={[bill]}
          onClose={() => setAction(null)}
          onDone={(_, total, mode) => {
            setAction(null)
            toast.show({ title: `${bill.number} marked paid`, message: `${formatMoney(total)} by ${PAYMENT_MODE_LABEL[mode]}.` })
          }}
        />
      )}
      {action === 'undo-paid' && <UndoPaidDialog bill={bill} onClose={() => setAction(null)} />}
      {action === 'cancel' && <CancelDialog bill={bill} onClose={() => setAction(null)} />}
    </div>
  )
}

function BackLink() {
  return (
    <Link to="/bills" className="inline-flex items-center gap-1.5 text-sm font-medium text-gold-600 hover:text-gold-500">
      <ArrowLeft aria-hidden className="size-4" /> Bills
    </Link>
  )
}

/** The buttons, each only with its permission and only when it makes sense. */
function Actions({ bill, onAction }: { bill: InvoiceDetail; onAction: (action: Action) => void }) {
  const canRecord = usePermission('payments.record')
  const canUndo = usePermission('payments.void')
  const canCancel = usePermission('sales.cancel_invoice')
  const canBill = usePermission(NEEDS.billing)
  const billAgain = useBillAgain()
  const navigate = useNavigate()
  const toast = useToast()
  const live = bill.status === 'FINALIZED'
  const button = 'inline-flex h-11 items-center gap-2 rounded-xl px-4 text-sm font-semibold ring-1 ring-inset [&>svg]:size-4'
  const plain = `${button} bg-white text-cocoa-900 ring-cocoa-900/15 hover:bg-cream-100`

  return (
    <>
      {live && bill.payment_status === 'CREDIT' && canRecord && (
        <button type="button" onClick={() => onAction('mark-paid')} className={`${button} bg-cocoa-900 text-cream-50 ring-cocoa-900 hover:bg-cocoa-800`}>
          <CheckCheck aria-hidden /> Mark paid
        </button>
      )}
      {live && bill.payment_status === 'PAID' && bill.channel === 'WHOLESALE' && canUndo && (
        <button type="button" onClick={() => onAction('undo-paid')} className={plain}>
          <Undo2 aria-hidden /> Undo paid
        </button>
      )}
      {canBill && (
        <button
          type="button"
          disabled={billAgain.isPending}
          onClick={() =>
            billAgain.mutate(bill.id, {
              onSuccess: ({ cart, skipped }) => {
                if (!addOpenBill(cart.id)) {
                  toast.show({ tone: 'info', title: 'New bill made', message: 'Too many bills are open on this PC: find it in Held bills (Open).' })
                  return
                }
                if (skipped.length) toast.show({ tone: 'warning', title: 'Some items were left out', message: `Not sold any more: ${skipped.join(', ')}.` })
                void navigate('/billing')
              },
              onError: (e) => toast.show({ tone: 'error', title: 'Couldn’t start the bill', message: errorMessage(e) }),
            })
          }
          className={plain}
        >
          <Repeat2 aria-hidden /> {billAgain.isPending ? 'Starting…' : 'Bill again'}
        </button>
      )}
      {canBill && (
        <button
          type="button"
          onClick={() => toast.show({ tone: 'info', title: 'Printing isn’t set up yet', message: 'Reprints (marked REPRINT) come with the printing page (plan page 31).' })}
          className={plain}
        >
          <Printer aria-hidden /> Print
        </button>
      )}
      {live && canCancel && (
        <button type="button" onClick={() => onAction('cancel')} className={`${button} bg-white text-red-700 ring-red-200 hover:bg-red-50`}>
          <Ban aria-hidden /> Cancel bill
        </button>
      )}
    </>
  )
}

function CancelledBanner({ bill }: { bill: InvoiceDetail }) {
  const note = bill.credit_note
  const { data: full } = useCreditNote(note?.id)
  if (!note) return null
  return (
    <div className="flex flex-wrap items-start gap-3 rounded-2xl bg-stone-100 px-5 py-4 text-sm text-stone-800 ring-1 ring-stone-200">
      <Ban aria-hidden className="mt-0.5 size-5 shrink-0 text-cancelled" />
      <div className="min-w-0 flex-1">
        <p className="font-semibold">
          Cancelled on {formatDate(note.note_date)}
          {full?.created_by ? ` by ${full.created_by}` : ''}: {note.reason}
        </p>
        <p className="mt-0.5">
          Credit note{' '}
          <Link to={`/credit-notes/${note.id}`} className="font-mono font-semibold underline">
            {note.number}
          </Link>
          {' · '}
          {note.refund_mode === 'NONE' ? (
            'it was on credit, so nothing was given back'
          ) : (
            <>
              {formatMoney(note.refund_amount)} given back by {REFUND_MODE_LABEL[note.refund_mode]}
            </>
          )}
        </p>
      </div>
    </div>
  )
}

function Lines({ bill }: { bill: InvoiceDetail }) {
  const showDiscounts = bill.lines.some((l) => toPaise(l.discount_amount) > 0 || toPaise(l.bill_discount_share) > 0)
  return (
    <>
      <div className="-mx-5 hidden overflow-x-auto sm:block">
        <table className="w-full text-sm">
          <thead className="border-y border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
            <tr>
              <th className="px-5 py-2.5 font-medium">Product</th>
              <th className="px-3 py-2.5 text-right font-medium">Quantity</th>
              <th className="px-3 py-2.5 text-right font-medium">Price</th>
              {showDiscounts && <th className="px-3 py-2.5 text-right font-medium">Amount</th>}
              {showDiscounts && <th className="px-3 py-2.5 text-right font-medium">Discounts</th>}
              <th className="px-5 py-2.5 text-right font-medium">Net</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-cocoa-900/8">
            {bill.lines.map((line) => {
              const off = toPaise(line.discount_amount) + toPaise(line.bill_discount_share)
              return (
                <tr key={line.line_no}>
                  <td className="px-5 py-2.5">
                    <p className="font-medium text-cocoa-900">{line.product_name}</p>
                    <p className="text-xs text-cocoa-500">{line.product_code}</p>
                  </td>
                  <td className="px-3 py-2.5 text-right whitespace-nowrap tabular-nums">{formatQuantity(line.quantity, line.unit_symbol)}</td>
                  <td className="px-3 py-2.5 text-right whitespace-nowrap">
                    <Money value={line.unit_price} />
                  </td>
                  {showDiscounts && (
                    <td className="px-3 py-2.5 text-right whitespace-nowrap">
                      <Money value={line.gross_amount} />
                    </td>
                  )}
                  {showDiscounts && (
                    <td className="px-3 py-2.5 text-right text-xs whitespace-nowrap text-cocoa-600">
                      {off > 0 ? (
                        <>
                          {toPaise(line.discount_amount) > 0 && <span className="block">line −{formatMoney(line.discount_amount)}</span>}
                          {toPaise(line.bill_discount_share) > 0 && <span className="block">bill −{formatMoney(line.bill_discount_share)}</span>}
                        </>
                      ) : (
                        '–'
                      )}
                    </td>
                  )}
                  <td className="px-5 py-2.5 text-right font-semibold whitespace-nowrap text-cocoa-900">
                    <Money value={line.net_amount} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-cocoa-900/8 sm:hidden">
        {bill.lines.map((line) => (
          <li key={line.line_no} className="flex items-start justify-between gap-3 py-2.5 text-sm">
            <span>
              <span className="block font-medium text-cocoa-900">{line.product_name}</span>
              <span className="block text-xs text-cocoa-600">
                {formatQuantity(line.quantity, line.unit_symbol)} × {formatMoney(line.unit_price)}
                {toPaise(line.discount_amount) + toPaise(line.bill_discount_share) > 0 &&
                  ` · −${formatMoney(fromPaise(toPaise(line.discount_amount) + toPaise(line.bill_discount_share)))}`}
              </span>
            </span>
            <span className="font-semibold text-cocoa-900">
              <Money value={line.net_amount} />
            </span>
          </li>
        ))}
      </ul>
    </>
  )
}

function Totals({ bill }: { bill: InvoiceDetail }) {
  const row = (label: ReactNode, value: ReactNode) => (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-cocoa-700">{label}</dt>
      <dd className="text-cocoa-900 tabular-nums">{value}</dd>
    </div>
  )
  return (
    <dl className="mt-4 ml-auto max-w-sm space-y-1.5 border-t border-cocoa-900/10 pt-4 text-sm">
      {row('Subtotal', formatMoney(bill.subtotal_gross))}
      {toPaise(bill.line_discount_total) > 0 && row('Line discounts', `−${formatMoney(bill.line_discount_total)}`)}
      {toPaise(bill.bill_discount_amount) > 0 &&
        row(
          `Bill discount${bill.bill_discount_type === 'PERCENT' ? ` (${Number(bill.bill_discount_value)} %)` : ''}`,
          `−${formatMoney(bill.bill_discount_amount)}`,
        )}
      {toPaise(bill.discount_total) > 0 && row('Discount in all', `${bill.discount_pct} %`)}
      <div className="flex items-baseline justify-between gap-3 pt-1">
        <dt className="text-base font-semibold text-cocoa-900">Total</dt>
        <dd className="text-2xl font-bold text-cocoa-900 tabular-nums">{formatMoney(bill.grand_total)}</dd>
      </div>
    </dl>
  )
}

function PaymentCard({ bill }: { bill: InvoiceDetail }) {
  const today = shopToday()
  const overdueDays = bill.is_overdue && bill.due_date ? daysBetween(bill.due_date, today) : 0
  const item = (label: string, value: ReactNode) => (
    <div className="flex justify-between gap-3">
      <dt className="text-cocoa-600">{label}</dt>
      <dd className="text-right text-cocoa-900">{value}</dd>
    </div>
  )
  return (
    <Card title="Payment">
      <dl className="space-y-2 text-sm">
        {item('Status', <PaymentBadge bill={bill} />)}
        {bill.payment_mode && item('Paid by', PAYMENT_MODE_LABEL[bill.payment_mode])}
        {bill.paid_on && item('Paid on', formatDate(bill.paid_on))}
        {bill.amount_tendered && item('Amount given', formatMoney(bill.amount_tendered))}
        {bill.change_returned && item('Change given', formatMoney(bill.change_returned))}
        {bill.payment_status === 'CREDIT' && bill.due_date && item('Due', formatDate(bill.due_date))}
        {overdueDays > 0 && item('Overdue by', <span className="font-semibold text-overdue">{plural(overdueDays, 'day')}</span>)}
        {bill.payment_updated_by &&
          bill.payment_updated_at &&
          item('Last changed', `${bill.payment_updated_by}, ${formatDateTime(bill.payment_updated_at)}`)}
      </dl>
    </Card>
  )
}

function UndoPaidDialog({ bill, onClose }: { bill: InvoiceDetail; onClose: () => void }) {
  const [reason, setReason] = useState('')
  const undo = useUndoPaid()
  const toast = useToast()
  const fieldError = fieldErrorsFrom(undo.error).reason
  return (
    <Dialog open onClose={onClose} title={`Undo “paid” on ${bill.number}?`} description={`${bill.customer_name} · ${formatMoney(bill.grand_total)}`} size="sm">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          undo.mutate(
            { id: bill.id, reason },
            {
              onSuccess: () => {
                toast.show({ title: `${bill.number} is back on credit`, message: `${formatMoney(bill.grand_total)} is owed again.` })
                onClose()
              },
            },
          )
        }}
        className="space-y-4"
      >
        <p className="text-sm text-cocoa-700">The bill goes back to credit and this is recorded in the audit log.</p>
        <Textarea
          label="Reason"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={200}
          rows={2}
          placeholder="e.g. Marked paid by mistake"
          error={fieldError}
          hint="3 to 200 characters."
          data-autofocus
        />
        {undo.error != null && !fieldError && <Alert>{errorMessage(undo.error)}</Alert>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Back
          </Button>
          <Button type="submit" size="md" loading={undo.isPending} disabled={reason.trim().length < 3}>
            Undo paid
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function CancelDialog({ bill, onClose }: { bill: InvoiceDetail; onClose: () => void }) {
  const paid = bill.payment_status === 'PAID'
  const [reason, setReason] = useState('')
  const [refund, setRefund] = useState<RefundMode>(bill.payment_mode ?? 'CASH')
  const cancel = useCancelInvoice()
  const toast = useToast()
  const fieldErrors = fieldErrorsFrom(cancel.error)
  return (
    <Dialog open onClose={onClose} title={`Cancel ${bill.number}?`} description={`${bill.channel === 'RETAIL' ? 'Walk-in customer' : bill.customer_name} · ${formatMoney(bill.grand_total)}`}>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          cancel.mutate(
            { id: bill.id, input: { reason, refund_mode: paid ? refund : null } },
            {
              onSuccess: (note) => {
                toast.show({ title: `${bill.number} cancelled`, message: `Credit note ${note.number}.` })
                onClose()
              },
            },
          )
        }}
        className="space-y-4"
      >
        <p className="text-sm text-cocoa-700">
          The whole bill is cancelled with a credit note (no part returns). The bill keeps its number, marked cancelled.
        </p>
        {paid ? (
          <fieldset>
            <legend className="mb-1.5 text-sm font-medium text-cocoa-800">Give back {formatMoney(bill.grand_total)} by</legend>
            <div className="grid grid-cols-2 gap-2">
              {(['CASH', 'UPI'] as const).map((mode) => (
                <label
                  key={mode}
                  className={`clickable flex h-12 items-center justify-center rounded-xl text-sm font-semibold ring-1 ring-inset has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-gold-500 ${refund === mode ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
                >
                  <input type="radio" name="refund" className="sr-only" checked={refund === mode} onChange={() => setRefund(mode)} />
                  {PAYMENT_MODE_LABEL[mode]}
                  {mode === bill.payment_mode && <span className="ml-1.5 text-xs font-normal opacity-80">(how it was paid)</span>}
                </label>
              ))}
            </div>
            {fieldErrors.refund_mode && <p className="mt-1.5 text-sm font-medium text-red-700">{fieldErrors.refund_mode}</p>}
          </fieldset>
        ) : (
          <p className="rounded-xl bg-cream-100 px-4 py-3 text-sm text-cocoa-800 ring-1 ring-gold-300 ring-inset">
            It was on credit: {formatMoney(bill.grand_total)} will no longer be owed by {bill.customer_name}. Nothing is given back.
          </p>
        )}
        <Textarea
          label="Reason"
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          maxLength={200}
          rows={2}
          placeholder="e.g. Wrong items billed"
          error={fieldErrors.reason}
          hint="3 to 200 characters. Kept with the credit note and in the audit log."
          data-autofocus
        />
        {cancel.error != null && !fieldErrors.reason && !fieldErrors.refund_mode && <Alert>{errorMessage(cancel.error)}</Alert>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Back
          </Button>
          <Button type="submit" variant="danger" size="md" loading={cancel.isPending} disabled={reason.trim().length < 3}>
            Cancel bill · {formatMoney(bill.grand_total)}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
