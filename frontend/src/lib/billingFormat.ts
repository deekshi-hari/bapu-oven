/**
 * Quantities, typed weights and payment words for the billing pages.
 * Quantities come from the API as text with 3 decimals ("2.000", "0.347").
 */
import type { InvoiceListItem, PaymentMode, RefundMode } from '../api/billingTypes.ts'
import { fromPaise, toPaise } from './decimal.ts'

/** "2.000" + "pcs" → "2 pcs"; "0.347" + "kg" → "0.347 kg"; "0.500" → "0.5 kg". */
export function formatQuantity(quantity: string, symbol: string): string {
  const [whole, fraction = ''] = quantity.split('.')
  const trimmed = fraction.replace(/0+$/, '')
  return `${Number(whole).toLocaleString('en-IN')}${trimmed ? `.${trimmed}` : ''} ${symbol}`
}

export interface WeightUnit {
  code: string
  symbol: string
  decimal_places: number
}

/**
 * What the person typed in the weight box, in the product's own unit:
 *   KG product: "0.347" / "0.347 kg" → "0.347"; "347 g" / "347g" → "0.347"
 *   G product:  "347" / "347 g" → "347"; "0.35 kg" → "350"
 * Returns the quantity with the unit's decimals, or an error to show.
 */
export function parseWeight(text: string, unit: WeightUnit): { quantity: string } | { error: string } {
  const match = /^\s*(\d+(?:\.\d*)?|\.\d+)\s*(kg|g|gm|gms|grams?)?\s*$/i.exec(text.replace(',', '.'))
  if (!match) return { error: `Type the weight, e.g. ${example(unit)}.` }
  const [, number, typedUnit = ''] = match
  const said = typedUnit.toLowerCase()
  const typedGrams = said.startsWith('g')
  const typedKg = said === 'kg'
  // Work in millionths, so converting grams ↔ kg never loses anything.
  const [whole, fraction = ''] = number.split('.')
  if (fraction.length > 6) return { error: 'Too many decimals.' }
  let micro = Number(whole || '0') * 1_000_000 + Number(fraction.padEnd(6, '0') || '0')
  const unitCode = unit.code.toUpperCase()
  if (unitCode === 'KG' && typedGrams) micro = micro / 1000
  else if (unitCode === 'G' && typedKg) micro = micro * 1000
  else if (typedUnit && unitCode !== 'KG' && unitCode !== 'G') return { error: `Type the weight in ${unit.symbol}.` }
  if (micro <= 0) return { error: 'The weight must be more than zero.' }
  const places = unit.decimal_places
  const step = 10 ** (6 - places)
  if (!Number.isInteger(micro) || micro % step !== 0) {
    return { error: places === 0 ? `Use whole ${unit.symbol}.` : `At most ${places} decimals in ${unit.symbol} (${example(unit)}).` }
  }
  const scaled = micro / step
  const factor = 10 ** places
  const quantity = places ? `${Math.floor(scaled / factor)}.${String(scaled % factor).padStart(places, '0')}` : String(scaled)
  return { quantity }
}

function example(unit: WeightUnit): string {
  return unit.code.toUpperCase() === 'KG' ? '0.350 or 350 g' : unit.code.toUpperCase() === 'G' ? '350 or 0.35 kg' : `1.5 ${unit.symbol}`
}

export const PAYMENT_MODE_LABEL: Record<PaymentMode, string> = { CASH: 'Cash', UPI: 'UPI' }
export const REFUND_MODE_LABEL: Record<RefundMode, string> = { CASH: 'Cash', UPI: 'UPI', NONE: 'Nothing to give back' }

/** The payment words used on badges: "Paid · Cash", "Credit · due 23 Nov", "Overdue". */
export type PaymentLook = { label: string; tone: 'success' | 'info' | 'warning' | 'danger' | 'muted' }

export function paymentLook(
  bill: Pick<InvoiceListItem, 'payment_status' | 'payment_mode' | 'due_date' | 'is_overdue' | 'status'>,
  formatDate: (iso: string) => string,
): PaymentLook {
  if (bill.payment_status === 'PAID') {
    return { label: `Paid · ${PAYMENT_MODE_LABEL[bill.payment_mode ?? 'CASH']}`, tone: bill.payment_mode === 'UPI' ? 'info' : 'success' }
  }
  if (bill.status === 'CANCELLED') return { label: 'Was on credit', tone: 'muted' }
  if (bill.is_overdue) return { label: 'Overdue', tone: 'danger' }
  return { label: bill.due_date ? `Credit · due ${formatDate(bill.due_date)}` : 'Credit', tone: 'warning' }
}

/** The total of some bills, added in whole paise (exact), e.g. the ticked bills to mark paid. */
export function billsTotal(bills: Pick<InvoiceListItem, 'grand_total'>[]): string {
  return fromPaise(bills.reduce((sum, b) => sum + toPaise(b.grand_total), 0))
}
