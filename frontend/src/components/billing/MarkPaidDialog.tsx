import { useState, type ReactNode } from 'react'
import { Banknote, CalendarDays, QrCode } from 'lucide-react'

import { useMarkPaid } from '../../api/billing.ts'
import type { InvoiceListItem, PaymentMode } from '../../api/billingTypes.ts'
import { shopToday } from '../../lib/dates.ts'
import { billsTotal } from '../../lib/billingFormat.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'
import { formatMoney, plural } from '../../lib/format.ts'
import Alert from '../ui/Alert.tsx'
import Button from '../ui/Button.tsx'
import Dialog from '../ui/Dialog.tsx'
import TextField from '../ui/TextField.tsx'

/**
 * Mark one or several credit bills of ONE customer paid, in full, by Cash or
 * UPI, on a date (today by default; not before the latest bill's date). All or
 * nothing: if one can't be marked, nothing is saved and the server's message
 * names it (FRONTEND_PLAN.md pages 7, 8 and 12).
 */
export default function MarkPaidDialog({
  bills,
  onClose,
  onDone,
}: {
  bills: InvoiceListItem[]
  onClose: () => void
  onDone: (count: number, total: string, mode: PaymentMode) => void
}) {
  const today = shopToday()
  const earliest = bills.reduce((latest, b) => (b.invoice_date > latest ? b.invoice_date : latest), bills[0]?.invoice_date ?? today)
  const [mode, setMode] = useState<PaymentMode>('CASH')
  const [paidOn, setPaidOn] = useState(today)
  const markPaid = useMarkPaid()
  const total = billsTotal(bills)
  const fieldErrors = fieldErrorsFrom(markPaid.error)
  const customer = bills[0]?.customer_name ?? ''

  return (
    <Dialog
      open
      onClose={onClose}
      title={bills.length === 1 ? `Mark ${bills[0].number} paid` : `Mark ${plural(bills.length, 'bill')} paid`}
      description={`${customer} · ${formatMoney(total)} in full`}
      size="sm"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          markPaid.mutate(
            { ids: bills.map((b) => b.id), input: { payment_mode: mode, paid_on: paidOn || null } },
            { onSuccess: () => onDone(bills.length, total, mode) },
          )
        }}
        className="space-y-4"
      >
        <fieldset>
          <legend className="mb-1.5 text-sm font-medium text-cocoa-800">Paid by</legend>
          <div className="grid grid-cols-2 gap-2">
            {(
              [
                ['CASH', 'Cash', <Banknote key="c" aria-hidden className="size-5" />],
                ['UPI', 'UPI', <QrCode key="u" aria-hidden className="size-5" />],
              ] as [PaymentMode, string, ReactNode][]
            ).map(([value, label, icon]) => (
              <label
                key={value}
                className={`clickable flex h-12 items-center justify-center gap-2 rounded-xl text-sm font-semibold ring-1 ring-inset has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-gold-500 ${mode === value ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
              >
                <input type="radio" name="paid-by" className="sr-only" checked={mode === value} onChange={() => setMode(value)} />
                {icon}
                {label}
              </label>
            ))}
          </div>
        </fieldset>
        <TextField
          label="Paid on"
          type="date"
          icon={<CalendarDays />}
          value={paidOn}
          min={earliest}
          max={today}
          onChange={(e) => setPaidOn(e.target.value)}
          error={fieldErrors.paid_on}
          hint={earliest === today ? 'Today.' : 'Today, or the day the money came in.'}
        />
        {markPaid.error != null && !fieldErrors.paid_on && <Alert>{errorMessage(markPaid.error)}</Alert>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Back
          </Button>
          <Button type="submit" size="md" loading={markPaid.isPending} data-autofocus>
            {bills.length === 1 ? `Mark paid: ${formatMoney(total)}` : `Mark ${plural(bills.length, 'bill')} paid: ${formatMoney(total)}`}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
