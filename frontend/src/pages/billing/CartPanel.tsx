import { useState, type ReactNode } from 'react'
import { CirclePause, LoaderCircle, Minus, Percent, Plus, ReceiptText, Store, Trash2, TriangleAlert, UserRound, X } from 'lucide-react'

import type { Cart, CartLine } from '../../api/billingTypes.ts'
import { useCustomer } from '../../api/customers.ts'
import CreditStatusBadge from '../../components/customers/CreditStatusBadge.tsx'
import Alert from '../../components/ui/Alert.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { formatQuantity } from '../../lib/billingFormat.ts'
import { isDecimal, toPaise } from '../../lib/decimal.ts'
import { errorMessage } from '../../lib/errors.ts'
import { formatMoney, plural } from '../../lib/format.ts'

export interface CartActions {
  onSelect: (line: CartLine) => void
  onQuantity: (line: CartLine, quantity: string) => void
  /** One more / one less (pieces); quick presses add up. */
  onStep: (line: CartLine, delta: 1 | -1) => void
  onLineDiscount: (line: CartLine) => void
  onRemove: (line: CartLine) => void
  onCustomer: () => void
  onBillDiscount: () => void
  onHold: () => void
  onClear: () => void
  onDiscard: () => void
  onPay: () => void
}

/**
 * The bill side of the billing screen: who it is for, the lines, the totals
 * as the server priced them (never a local guess), and Hold / Clear /
 * Discard / Pay. `cart` is null for a fresh bill that has no cart yet.
 */
export default function CartPanel({
  cart,
  loading,
  saving,
  problem,
  onDismissProblem,
  selectedId,
  payBlocked,
  canAboveLimit,
  actions,
}: {
  cart: Cart | null
  loading: boolean
  saving: boolean
  problem: unknown
  onDismissProblem: () => void
  selectedId: number | null
  /** Why Pay can't be pressed now (shown under the button), or null. */
  payBlocked: string | null
  /** May this person give more than the 2 % limit? (Owner, Manager) */
  canAboveLimit: boolean
  actions: CartActions
}) {
  const lines = cart?.items ?? []
  const totals = cart?.totals

  return (
    <section aria-label="This bill" className="flex h-full min-h-0 flex-col">
      <CustomerHeader cart={cart} onChange={actions.onCustomer} />

      {cart && cart.credit_warnings.length > 0 && (
        <div className="mt-2 rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-950 ring-1 ring-amber-200 ring-inset">
          <p className="font-semibold">If billed on credit:</p>
          <ul className="mt-0.5 list-disc space-y-0.5 pl-4">
            {cart.credit_warnings.map((w) => (
              <li key={w.code}>{w.message}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-3 flex items-center justify-between text-xs font-semibold tracking-wider text-cocoa-600 uppercase">
        <span>{lines.length ? plural(lines.length, 'item') : 'Items'}</span>
        {saving && (
          <span className="inline-flex items-center gap-1 font-medium tracking-normal normal-case" role="status">
            <LoaderCircle aria-hidden className="size-3.5 animate-spin" /> Saving…
          </span>
        )}
      </div>

      {problem != null && (
        <div className="mt-2">
          <Alert>
            <span className="flex items-start justify-between gap-2">
              <span>{errorMessage(problem)}</span>
              <button type="button" onClick={onDismissProblem} aria-label="Dismiss" className="-m-1 rounded p-1 hover:bg-red-100">
                <X aria-hidden className="size-4" />
              </button>
            </span>
          </Alert>
        </div>
      )}
      {cart && cart.unavailable_items.length > 0 && (
        <div className="mt-2">
          <Alert tone="warning">
            {plural(cart.unavailable_items.length, 'item')} can’t be billed any more. Remove {cart.unavailable_items.length === 1 ? 'it' : 'them'} to pay.
          </Alert>
        </div>
      )}

      <div className="mt-2 min-h-0 flex-1 overflow-y-auto">
        {loading ? (
          <div className="space-y-2">
            <Skeleton className="h-14 w-full" />
            <Skeleton className="h-14 w-full" />
          </div>
        ) : lines.length === 0 ? (
          <div className="flex h-full min-h-40 flex-col items-center justify-center rounded-xl border border-dashed border-cocoa-900/15 px-4 py-8 text-center text-sm text-cocoa-600">
            <ReceiptText aria-hidden className="mb-2 size-7 text-gold-500" />
            <p className="font-medium text-cocoa-800">No items yet</p>
            <p className="mt-1">
              Tap a product
              <span className="hidden md:inline">
                , or press <kbd className="rounded bg-cream-200 px-1 font-semibold">F2</kbd>, type and press Enter
              </span>
              .
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-cocoa-900/8 rounded-xl bg-white ring-1 ring-cocoa-900/8">
            {lines.map((line) => (
              <LineRow key={line.id} line={line} selected={line.id === selectedId} actions={actions} />
            ))}
          </ul>
        )}
      </div>

      <div className="mt-3 space-y-1.5 border-t border-cocoa-900/10 pt-3 text-sm">
        <Row label="Subtotal" value={totals?.subtotal_gross ?? '0.00'} />
        {totals && toPaise(totals.line_discount_total) > 0 && <Row label="Line discounts" value={totals.line_discount_total} minus />}
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={actions.onBillDiscount}
            disabled={!cart || lines.length === 0}
            className="inline-flex items-center gap-1.5 rounded-lg px-1.5 py-0.5 -ml-1.5 font-medium text-gold-600 hover:bg-cream-100 disabled:text-cocoa-500/60 disabled:hover:bg-transparent"
          >
            <Percent aria-hidden className="size-3.5" />
            {cart && cart.bill_discount_type !== 'NONE'
              ? `Bill discount (${cart.bill_discount_type === 'PERCENT' ? `${Number(cart.bill_discount_value)} %` : formatMoney(cart.bill_discount_value)})`
              : 'Add bill discount'}
          </button>
          {totals && toPaise(totals.bill_discount_amount) > 0 && (
            <span className="text-cocoa-800 tabular-nums">−{formatMoney(totals.bill_discount_amount)}</span>
          )}
        </div>
        {totals && toPaise(totals.discount_total) > 0 && (
          <p
            className={`text-xs ${totals.above_discount_limit ? (canAboveLimit ? 'font-semibold text-credit' : 'font-semibold text-overdue') : 'text-cocoa-600'}`}
          >
            {totals.above_discount_limit
              ? `Discount ${totals.discount_pct} % is above the ${Number(totals.discount_limit_pct)} % limit${canAboveLimit ? ' (you may allow this)' : ''}`
              : `Discount ${totals.discount_pct} % (limit ${Number(totals.discount_limit_pct)} %)`}
          </p>
        )}
        {totals?.bill_discount_capped && <p className="text-xs font-semibold text-overdue">The bill discount is more than the bill: lower it.</p>}
        <div className="flex items-baseline justify-between pt-1">
          <span className="text-base font-semibold text-cocoa-900">Total</span>
          <span className="text-3xl font-bold tracking-tight text-cocoa-900 tabular-nums">
            {formatMoney(totals?.grand_total ?? '0.00')}
          </span>
        </div>
      </div>

      <div className="mt-3 grid grid-cols-3 gap-2">
        <SmallAction onClick={actions.onHold} disabled={!cart || lines.length === 0} icon={<CirclePause />}>
          Hold <kbd className="hidden text-[10px] text-cocoa-500 md:inline">F8</kbd>
        </SmallAction>
        <SmallAction onClick={actions.onClear} disabled={!cart || lines.length === 0} icon={<X />}>
          Clear
        </SmallAction>
        <SmallAction onClick={actions.onDiscard} disabled={!cart} icon={<Trash2 />}>
          Discard
        </SmallAction>
      </div>
      <button
        type="button"
        onClick={actions.onPay}
        disabled={payBlocked !== null}
        className="mt-2 flex h-14 w-full items-center justify-between rounded-xl bg-ember-600 px-5 text-lg font-bold text-white shadow-sm transition-colors hover:bg-ember-700 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none disabled:bg-cocoa-600/40"
      >
        <span>
          Pay <kbd className="ml-1 hidden text-xs font-semibold opacity-80 md:inline">F9</kbd>
        </span>
        <span className="tabular-nums">{formatMoney(totals?.grand_total ?? '0.00')}</span>
      </button>
      {payBlocked && lines.length > 0 && <p className="mt-1.5 text-center text-xs font-medium text-overdue">{payBlocked}</p>}
    </section>
  )
}

function Row({ label, value, minus = false }: { label: string; value: string; minus?: boolean }) {
  return (
    <div className="flex items-center justify-between text-cocoa-700">
      <span>{label}</span>
      <span className="text-cocoa-800 tabular-nums">
        {minus ? '−' : ''}
        {formatMoney(value)}
      </span>
    </div>
  )
}

function SmallAction({ onClick, disabled, icon, children }: { onClick: () => void; disabled: boolean; icon: ReactNode; children: ReactNode }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="inline-flex h-10 items-center justify-center gap-1.5 rounded-xl bg-white text-sm font-semibold text-cocoa-800 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100 disabled:text-cocoa-500/50 disabled:hover:bg-white [&>svg]:size-4"
    >
      {icon}
      {children}
    </button>
  )
}

/** Who the bill is for, with the wholesale customer's credit picture (information only). */
function CustomerHeader({ cart, onChange }: { cart: Cart | null; onChange: () => void }) {
  const customer = cart?.customer
  const wholesale = customer !== undefined && !customer.is_walk_in
  const { data: detail } = useCustomer(wholesale ? customer.id : undefined)
  const credit = wholesale ? detail?.credit : undefined
  return (
    <button
      type="button"
      onClick={onChange}
      className="w-full rounded-xl bg-white p-3 text-left ring-1 ring-cocoa-900/12 ring-inset hover:bg-cream-50 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
    >
      <span className="flex items-center gap-3">
        <span aria-hidden className={`grid size-10 shrink-0 place-items-center rounded-lg ${wholesale ? 'bg-amber-50 text-credit' : 'bg-cream-200 text-cocoa-700'}`}>
          {wholesale ? <UserRound className="size-5" /> : <Store className="size-5" />}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate font-semibold text-cocoa-900">{wholesale ? customer.name : 'Walk-in customer'}</span>
          <span className="block truncate text-xs text-cocoa-600">{wholesale ? `${customer.code} · wholesale prices` : 'Counter prices'}</span>
        </span>
        <span className="shrink-0 rounded-lg bg-cream-100 px-2 py-1 text-xs font-semibold text-cocoa-700">
          Change <kbd className="hidden text-cocoa-500 md:inline">F4</kbd>
        </span>
      </span>
      {credit && (
        <span className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-cocoa-700">
          <CreditStatusBadge status={credit.status} />
          <span>
            Owes <Money value={credit.outstanding} className="font-semibold text-cocoa-900" />
            {Number(credit.credit_limit) > 0 && (
              <>
                {' '}
                of <Money value={credit.credit_limit} />
              </>
            )}
          </span>
          {credit.credit_hold && credit.credit_hold_reason && (
            <span className="flex w-full items-start gap-1 text-purple-800">
              <TriangleAlert aria-hidden className="mt-0.5 size-3.5 shrink-0" /> On hold: {credit.credit_hold_reason}
            </span>
          )}
        </span>
      )}
    </button>
  )
}

/** One bill line; the selected one shows its controls (quantity, discount, remove). */
function LineRow({ line, selected, actions }: { line: CartLine; selected: boolean; actions: CartActions }) {
  const weighed = line.unit.allow_decimal
  const hasDiscount = toPaise(line.discount_amount) > 0 || toPaise(line.bill_discount_share) > 0
  return (
    <li className={`${selected ? 'bg-cream-100' : ''} ${line.available ? '' : 'bg-red-50'}`}>
      <button
        type="button"
        onClick={() => actions.onSelect(line)}
        aria-pressed={selected}
        className="flex w-full items-start justify-between gap-3 px-3 py-2.5 text-left focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none focus-visible:ring-inset"
      >
        <span className="min-w-0">
          <span className={`block font-medium ${line.available ? 'text-cocoa-900' : 'text-red-800 line-through'}`}>{line.product_name}</span>
          <span className="block text-xs text-cocoa-600 tabular-nums">
            {formatQuantity(line.quantity, line.unit.symbol)}
            {line.unit_price !== null && ` × ${formatMoney(line.unit_price)}`}
            {toPaise(line.discount_amount) > 0 && (
              <span className="text-gold-600">
                {' '}
                · −{line.discount_type === 'PERCENT' ? `${Number(line.discount_value)} %` : formatMoney(line.discount_amount)}
              </span>
            )}
          </span>
          {!line.available && <span className="mt-0.5 block text-xs font-medium text-red-800">{line.problem_message}</span>}
        </span>
        {line.available && (
          <span className="shrink-0 text-right tabular-nums">
            <span className="block font-semibold text-cocoa-900">{formatMoney(line.net_amount)}</span>
            {hasDiscount && <span className="block text-xs text-cocoa-500 line-through">{formatMoney(line.gross_amount)}</span>}
          </span>
        )}
      </button>
      {(selected || !line.available) && (
        <div className="flex flex-wrap items-center gap-2 px-3 pb-2.5">
          {line.available && (
            <>
              <QuantityEditor
                line={line}
                weighed={weighed}
                onQuantity={(q) => actions.onQuantity(line, q)}
                onStep={(delta) => actions.onStep(line, delta)}
              />
              <button
                type="button"
                onClick={() => actions.onLineDiscount(line)}
                className="inline-flex h-9 items-center gap-1 rounded-lg bg-white px-2.5 text-xs font-semibold text-cocoa-800 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-50"
              >
                <Percent aria-hidden className="size-3.5" /> Discount
              </button>
            </>
          )}
          <button
            type="button"
            onClick={() => actions.onRemove(line)}
            className="ml-auto inline-flex h-9 items-center gap-1 rounded-lg px-2.5 text-xs font-semibold text-red-700 ring-1 ring-red-200 ring-inset hover:bg-red-50"
          >
            <Trash2 aria-hidden className="size-3.5" /> Remove
          </button>
        </div>
      )}
    </li>
  )
}

/** − [2] + for pieces; a weight box for weighed products. Sends the new quantity on Enter or when leaving the box. */
function QuantityEditor({
  line,
  weighed,
  onQuantity,
  onStep,
}: {
  line: CartLine
  weighed: boolean
  onQuantity: (quantity: string) => void
  onStep: (delta: 1 | -1) => void
}) {
  const shown = weighed ? line.quantity : String(Number(line.quantity))
  const [text, setText] = useState(shown)
  const [base, setBase] = useState(shown)
  if (shown !== base) {
    setBase(shown)
    setText(shown)
  }
  const places = weighed ? line.unit.decimal_places : 0
  const commit = () => {
    const value = text.trim()
    if (value === shown || !value) return setText(shown)
    if (!isDecimal(value, places) || Number(value) <= 0) return setText(shown)
    onQuantity(value)
  }
  const pieces = Number(line.quantity)
  const stepButton = 'grid size-9 place-items-center rounded-lg bg-white text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-50 disabled:opacity-40'
  return (
    <span className="inline-flex items-center gap-1.5">
      {!weighed && (
        <button type="button" className={stepButton} aria-label="One less" disabled={pieces <= 1} onClick={() => onStep(-1)}>
          <Minus aria-hidden className="size-4" />
        </button>
      )}
      <label className="sr-only" htmlFor={`qty-${line.id}`}>
        Quantity of {line.product_name} ({line.unit.symbol})
      </label>
      <input
        id={`qty-${line.id}`}
        value={text}
        inputMode={weighed ? 'decimal' : 'numeric'}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            commit()
          } else if (e.key === 'Escape') {
            setText(shown)
          }
        }}
        className={`h-9 rounded-lg bg-white px-2 text-center text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset tabular-nums focus:ring-2 focus:ring-gold-500 focus:outline-none ${weighed ? 'w-20' : 'w-12'}`}
      />
      {weighed && <span className="text-xs text-cocoa-600">{line.unit.symbol}</span>}
      {!weighed && (
        <button type="button" className={stepButton} aria-label="One more" onClick={() => onStep(1)}>
          <Plus aria-hidden className="size-4" />
        </button>
      )}
    </span>
  )
}
