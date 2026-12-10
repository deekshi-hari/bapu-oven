import { formatMoney } from '../../lib/format.ts'

/** An amount from the API ("18420.50"), shown as "₹18,420.50" with even-width digits. */
export default function Money({ value, className = '' }: { value: string; className?: string }) {
  return <span className={`tabular-nums ${className}`}>{formatMoney(value)}</span>
}
