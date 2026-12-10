import type { Channel, InvoiceListItem } from '../../api/billingTypes.ts'
import { paymentLook } from '../../lib/billingFormat.ts'
import { formatShortDate } from '../../lib/format.ts'
import Badge from '../ui/Badge.tsx'

/** "Paid · Cash", "Paid · UPI", "Credit · due 23 Nov" or "Overdue" (words and colour, never colour alone). */
export function PaymentBadge({ bill }: { bill: Pick<InvoiceListItem, 'payment_status' | 'payment_mode' | 'due_date' | 'is_overdue' | 'status'> }) {
  const look = paymentLook(bill, formatShortDate)
  return <Badge tone={look.tone}>{look.label}</Badge>
}

/** Counter (walk-in, retail prices) or Wholesale. */
export function ChannelBadge({ channel }: { channel: Channel }) {
  return channel === 'WHOLESALE' ? <Badge tone="gold">Wholesale</Badge> : <Badge>Counter</Badge>
}

/** Shown only for cancelled bills. */
export function CancelledBadge({ status }: { status: InvoiceListItem['status'] }) {
  return status === 'CANCELLED' ? <Badge tone="muted">Cancelled</Badge> : null
}
