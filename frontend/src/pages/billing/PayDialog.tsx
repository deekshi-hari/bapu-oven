import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Banknote, CircleCheck, FileText, IndianRupee, Info, LoaderCircle, Printer, QrCode, ReceiptText, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router'

import { useCheckout } from '../../api/billing.ts'
import type { Cart, CheckoutInput, CreditWarning, InvoiceDetail, PaymentMode } from '../../api/billingTypes.ts'
import { ApiError } from '../../api/client.ts'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import Money from '../../components/ui/Money.tsx'
import { addDays } from '../../lib/dateRanges.ts'
import { shopToday } from '../../lib/dates.ts'
import { fromPaise, isDecimal, toPaise } from '../../lib/decimal.ts'
import { errorMessage } from '../../lib/errors.ts'
import { formatMoney, formatShortDate, plural } from '../../lib/format.ts'

type Step = 'form' | 'warnings' | 'checking' | 'done'
const RETRIES = 5

/** Network trouble or a server error: we can't know if the bill was saved, so ask again (safe: never billed twice). */
function outcomeUnknown(error: unknown): boolean {
  return error instanceof ApiError && (error.status === 0 || error.status >= 500)
}

/**
 * Checkout (FRONTEND_PLAN.md page 5, "Pay"):
 *  - walk-in: Cash (optional amount given → change) or UPI;
 *  - wholesale: paid now (Cash / UPI) or on credit (due tomorrow). Credit with
 *    warnings → the server answers 409 CREDIT_WARNINGS_NOT_ACKNOWLEDGED; the
 *    cashier ticks each warning and bills anyway, or goes back. Never blocked.
 *  - then the success panel: bill number, total, change; New bill (Enter), View, Print (F10).
 */
export default function PayDialog({
  cart,
  onClose,
  onPaid,
  onNewBill,
  onPrint,
}: {
  cart: Cart
  onClose: () => void
  onPaid: (bill: InvoiceDetail) => void
  onNewBill: () => void
  onPrint: (bill: InvoiceDetail) => void
}) {
  const walkIn = cart.customer.is_walk_in
  const total = cart.totals.grand_total
  const [status, setStatus] = useState<'PAID' | 'CREDIT'>('PAID')
  const [mode, setMode] = useState<PaymentMode>('CASH')
  const [given, setGiven] = useState('')
  const [step, setStep] = useState<Step>('form')
  const [warnings, setWarnings] = useState<CreditWarning[]>([])
  const [ticked, setTicked] = useState<string[]>([])
  const [bill, setBill] = useState<InvoiceDetail | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [attempt, setAttempt] = useState(0)
  const checkout = useCheckout()
  const lastInput = useRef<CheckoutInput | null>(null)
  const retryTimer = useRef<number | undefined>(undefined)
  const givenRef = useRef<HTMLInputElement>(null)
  /** A quick amount: fill it in and go back to the box, so Enter saves the bill. */
  const quick = (amount: string) => {
    setGiven(amount)
    givenRef.current?.focus()
  }
  const dueDate = addDays(shopToday(), 1)

  useEffect(() => () => window.clearTimeout(retryTimer.current), [])

  // F10 prints the bill just made (while the success panel is open).
  useEffect(() => {
    if (step !== 'done' || !bill) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'F10') {
        e.preventDefault()
        onPrint(bill)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [step, bill, onPrint])

  const givenOk = !given.trim() || isDecimal(given, 2)
  const givenPaise = given.trim() && givenOk ? toPaise(given) : null
  const short = givenPaise !== null && givenPaise < toPaise(total)
  const change = givenPaise !== null && !short ? fromPaise(givenPaise - toPaise(total)) : null
  const cashNotes = [10000, 20000, 50000, 200000].filter((n) => n > toPaise(total)).slice(0, 3)

  function send(input: CheckoutInput, tries = 0) {
    lastInput.current = input
    setError(null)
    checkout.mutate(
      { cartId: cart.id, input },
      {
        onSuccess: (made) => {
          setBill(made)
          setStep('done')
          onPaid(made)
        },
        onError: (e) => {
          if (e instanceof ApiError && e.code === 'CREDIT_WARNINGS_NOT_ACKNOWLEDGED') {
            const list = (e.details.warnings as CreditWarning[] | undefined) ?? []
            setWarnings(list)
            setTicked((input.acknowledged_warnings ?? []).filter((code) => list.some((w) => w.code === code)))
            setStep('warnings')
          } else if (outcomeUnknown(e) && tries < RETRIES) {
            setStep('checking')
            setAttempt(tries + 1)
            retryTimer.current = window.setTimeout(() => send(input, tries + 1), 2000)
          } else {
            // Retries used up: stay on "Checking…" with a Try again button. Any other answer: back to the form.
            setError(e)
            if (!outcomeUnknown(e)) setStep((s) => (s === 'checking' ? 'form' : s))
          }
        },
      },
    )
  }

  function submit() {
    if (status === 'CREDIT') {
      send({ payment_status: 'CREDIT', acknowledged_warnings: ticked })
      return
    }
    if (!givenOk || short) return
    send({ payment_status: 'PAID', payment_mode: mode, amount_tendered: mode === 'CASH' && given.trim() ? given.trim() : null })
  }

  const needed = warnings.filter((w) => w.requires_acknowledgement)
  const allTicked = needed.every((w) => ticked.includes(w.code))
  const busy = checkout.isPending

  if (step === 'done' && bill) {
    return (
      <Dialog key="done" open onClose={onClose} title="Bill saved" size="sm">
        <div className="flex flex-col items-center text-center">
          <CircleCheck aria-hidden className="size-14 text-paid" />
          <p className="mt-3 font-mono text-2xl font-bold tracking-wide text-cocoa-900">{bill.number}</p>
          <p className="mt-1 text-cocoa-700">
            <Money value={bill.grand_total} className="text-lg font-semibold text-cocoa-900" />{' '}
            {bill.payment_status === 'PAID'
              ? `paid by ${bill.payment_mode === 'UPI' ? 'UPI' : 'cash'}`
              : `on credit, due ${bill.due_date ? formatShortDate(bill.due_date) : 'tomorrow'}`}
          </p>
          {bill.change_returned && toPaise(bill.change_returned) > 0 && (
            <div className="mt-4 w-full rounded-2xl bg-green-50 px-4 py-3 ring-1 ring-green-200">
              <p className="text-sm font-medium text-paid">Change to give back</p>
              <p className="text-4xl font-bold text-paid tabular-nums">{formatMoney(bill.change_returned)}</p>
            </div>
          )}
        </div>
        <div className="mt-6 space-y-2">
          <Button fullWidth onClick={onNewBill} data-autofocus icon={<ReceiptText aria-hidden className="size-5" />}>
            New bill <kbd className="ml-1 hidden text-xs font-medium text-cream-200/80 md:inline">Enter</kbd>
          </Button>
          <div className="grid grid-cols-2 gap-2">
            <Button variant="secondary" size="md" icon={<Printer aria-hidden className="size-4" />} onClick={() => onPrint(bill)}>
              Print <kbd className="hidden text-xs font-medium text-cocoa-500 md:inline">F10</kbd>
            </Button>
            <Link
              to={`/bills/${bill.id}`}
              className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-cream-50 px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset hover:bg-cream-200"
            >
              <FileText aria-hidden className="size-4" /> View bill
            </Link>
          </div>
        </div>
      </Dialog>
    )
  }

  if (step === 'checking') {
    return (
      <Dialog key="checking" open onClose={onClose} title="Checking…" size="sm">
        {error ? (
          <div className="space-y-4">
            <Alert title="Still can’t reach the shop server">
              The bill may or may not have been saved. Try again when the connection is back: it will never be billed twice.
            </Alert>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" size="md" onClick={onClose}>
                Close
              </Button>
              <Button size="md" loading={busy} onClick={() => lastInput.current && send(lastInput.current)}>
                Try again
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-3 text-cocoa-800" role="status">
            <LoaderCircle aria-hidden className="size-6 animate-spin text-gold-600" />
            <p>
              The connection dropped while saving. Asking the server whether the bill was made… ({attempt} of {RETRIES})
            </p>
          </div>
        )}
      </Dialog>
    )
  }

  if (step === 'warnings') {
    return (
      <Dialog
        key="warnings"
        open
        onClose={onClose}
        title="Bill on credit?"
        description={`${cart.customer.name} · ${formatMoney(total)} on credit, due ${formatShortDate(dueDate)}`}
        footer={
          <>
            <Button variant="secondary" size="md" onClick={() => setStep('form')}>
              Back
            </Button>
            <Button size="md" loading={busy} disabled={!allTicked} onClick={() => send({ payment_status: 'CREDIT', acknowledged_warnings: ticked })}>
              Bill on credit anyway
            </Button>
          </>
        }
      >
        <p className="text-sm text-cocoa-700">Credit never blocks a bill: you decide. Tick each warning to show you have seen it.</p>
        <ul className="mt-4 space-y-2">
          {warnings.map((w) => (
            <li key={w.code} className={`rounded-xl px-3.5 py-3 text-sm ring-1 ring-inset ${w.requires_acknowledgement ? 'bg-amber-50 ring-amber-200' : 'bg-cream-100 ring-gold-300'}`}>
              {w.requires_acknowledgement ? (
                <label className="clickable flex items-start gap-3">
                  <input
                    type="checkbox"
                    checked={ticked.includes(w.code)}
                    onChange={(e) => setTicked((t) => (e.target.checked ? [...t, w.code] : t.filter((c) => c !== w.code)))}
                    className="mt-0.5 size-5 shrink-0 accent-cocoa-900"
                  />
                  <span className="text-amber-950">{w.message}</span>
                </label>
              ) : (
                <p className="flex items-start gap-3 text-cocoa-800">
                  <Info aria-hidden className="mt-0.5 size-5 shrink-0 text-gold-600" /> {w.message}
                </p>
              )}
            </li>
          ))}
        </ul>
        {error != null && (
          <div className="mt-4">
            <Alert>{errorMessage(error)}</Alert>
          </div>
        )}
      </Dialog>
    )
  }

  const saveLabel =
    status === 'CREDIT' ? `Bill on credit · ${formatMoney(total)}` : `${mode === 'CASH' ? 'Cash' : 'UPI'} received · save bill`
  return (
    <Dialog
      key="form"
      open
      onClose={onClose}
      title={`Pay ${formatMoney(total)}`}
      description={`${walkIn ? 'Walk-in customer' : cart.customer.name} · ${plural(cart.items.length, 'item')}`}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
        className="space-y-5"
      >
        {!walkIn && (
          <Segmented
            label="How is it paid?"
            value={status}
            onChange={setStatus}
            options={[
              { value: 'PAID', label: 'Paid now' },
              { value: 'CREDIT', label: `On credit · due ${formatShortDate(dueDate)}` },
            ]}
          />
        )}
        {status === 'PAID' ? (
          <>
            <Segmented
              label="Paid by"
              value={mode}
              onChange={setMode}
              options={[
                { value: 'CASH', label: 'Cash', icon: <Banknote aria-hidden className="size-5" /> },
                { value: 'UPI', label: 'UPI', icon: <QrCode aria-hidden className="size-5" /> },
              ]}
            />
            {mode === 'CASH' ? (
              <div className="space-y-3">
                <div>
                  <label htmlFor="amount-given" className="mb-1.5 block text-sm font-medium text-cocoa-800">
                    Amount given <span className="font-normal text-cocoa-600">(optional, to work out the change)</span>
                  </label>
                  <div className={`flex h-12 items-center gap-2 rounded-xl bg-white px-3.5 ring-1 ring-inset focus-within:ring-2 ${givenOk && !short ? 'ring-cocoa-900/20 focus-within:ring-gold-500' : 'ring-red-600'}`}>
                    <IndianRupee aria-hidden className="size-5 text-cocoa-500" />
                    <input
                      ref={givenRef}
                      id="amount-given"
                      value={given}
                      onChange={(e) => setGiven(e.target.value)}
                      inputMode="decimal"
                      autoComplete="off"
                      data-autofocus
                      placeholder={total}
                      className="h-full min-w-0 flex-1 bg-transparent text-lg text-cocoa-900 outline-none tabular-nums placeholder:text-cocoa-500/60"
                    />
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <QuickButton onClick={() => quick(total)}>Exact</QuickButton>
                  {cashNotes.map((n) => (
                    <QuickButton key={n} onClick={() => quick(fromPaise(n))}>
                      {formatMoney(fromPaise(n)).replace('.00', '')}
                    </QuickButton>
                  ))}
                </div>
                <div aria-live="polite" className="min-h-[4.5rem]">
                  {!givenOk ? (
                    <p className="text-sm font-medium text-red-700">Type an amount in rupees, e.g. 200 or 200.50.</p>
                  ) : short && givenPaise !== null ? (
                    <p className="rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-800 ring-1 ring-red-200">
                      {formatMoney(fromPaise(toPaise(total) - givenPaise))} short: the whole bill must be paid.
                    </p>
                  ) : change !== null ? (
                    <div className="rounded-2xl bg-green-50 px-4 py-2.5 ring-1 ring-green-200">
                      <p className="text-sm font-medium text-paid">Change to give back</p>
                      <p className="text-3xl font-bold text-paid tabular-nums">{formatMoney(change)}</p>
                    </div>
                  ) : null}
                </div>
              </div>
            ) : (
              <p className="flex gap-3 rounded-xl bg-blue-50 px-4 py-3 text-sm text-blue-950 ring-1 ring-blue-200">
                <Info aria-hidden className="mt-0.5 size-5 shrink-0 text-upi" />
                Check that {formatMoney(total)} has arrived on the shop’s UPI before saving.
              </p>
            )}
          </>
        ) : (
          <div className="space-y-2">
            <p className="text-sm text-cocoa-700">
              Added to what {cart.customer.name} owes, due {formatShortDate(dueDate)}.
            </p>
            {cart.credit_warnings.map((w) => (
              <p key={w.code} className="flex gap-2 rounded-xl bg-amber-50 px-3.5 py-2.5 text-sm text-amber-950 ring-1 ring-amber-200">
                <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-credit" /> {w.message}
              </p>
            ))}
          </div>
        )}

        {error != null && <Alert>{errorMessage(error)}</Alert>}

        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Back to the bill
          </Button>
          <Button type="submit" size="lg" loading={busy} loadingText="Saving…" disabled={!givenOk || short}>
            {saveLabel}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}

function QuickButton({ onClick, children }: { onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="h-10 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-800 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100 tabular-nums"
    >
      {children}
    </button>
  )
}

function Segmented<T extends string>({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: T
  onChange: (value: T) => void
  options: { value: T; label: string; icon?: ReactNode }[]
}) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-sm font-medium text-cocoa-800">{label}</legend>
      <div className="grid grid-cols-2 gap-2">
        {options.map((o) => {
          const on = o.value === value
          return (
            <label
              key={o.value}
              className={`clickable flex h-12 items-center justify-center gap-2 rounded-xl px-3 text-center text-sm font-semibold ring-1 ring-inset transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-gold-500 ${on ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
            >
              <input type="radio" name={label} value={o.value} checked={on} onChange={() => onChange(o.value)} className="sr-only" />
              {o.icon}
              {o.label}
            </label>
          )
        })}
      </div>
    </fieldset>
  )
}
