import { formatMoney } from './format.ts'

/** A pack weight in kg as people say it: "0.250" → "250 g", "1.000" → "1 kg", "1.500" → "1.5 kg". */
export function formatPackWeight(kg: string | null): string {
  if (kg === null) return ''
  const value = Number(kg)
  if (value < 1) return `${Math.round(value * 1000)} g`
  return `${Number(value.toFixed(3))} kg`
}

/** "₹480.00 / kg", or "Not sold" when the product isn't sold on that channel. */
export function formatUnitPrice(price: string | null, sold: boolean, unitSymbol: string): string {
  if (!sold || price === null) return 'Not sold'
  return `${formatMoney(price)} / ${unitSymbol}`
}

/** What "sold by" means for a unit: "Weight (g)", "Pieces (pcs)", "Box (box)". */
export function soldByLabel(unit: { name: string; symbol: string; allow_decimal: boolean } | undefined): string {
  if (!unit) return '…'
  return unit.allow_decimal ? `Weight (${unit.symbol})` : `${unit.name} (${unit.symbol})`
}
