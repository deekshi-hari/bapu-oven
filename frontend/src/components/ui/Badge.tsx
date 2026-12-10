import type { ReactNode } from 'react'

type Tone = 'neutral' | 'success' | 'warning' | 'danger' | 'info' | 'gold' | 'muted' | 'hold'

const TONES: Record<Tone, string> = {
  neutral: 'bg-cream-200 text-cocoa-800',
  success: 'bg-green-50 text-paid ring-1 ring-inset ring-green-200',
  warning: 'bg-amber-50 text-credit ring-1 ring-inset ring-amber-200',
  danger: 'bg-red-50 text-overdue ring-1 ring-inset ring-red-200',
  info: 'bg-blue-50 text-upi ring-1 ring-inset ring-blue-200',
  gold: 'bg-cream-100 text-gold-600 ring-1 ring-inset ring-gold-300',
  muted: 'bg-stone-100 text-cancelled ring-1 ring-inset ring-stone-200',
  hold: 'bg-purple-50 text-purple-800 ring-1 ring-inset ring-purple-200',
}

/** A small label with words (colour is never the only signal, FRONTEND_PLAN.md §7). */
export default function Badge({ tone = 'neutral', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-md px-1.5 py-0.5 text-xs font-medium whitespace-nowrap ${TONES[tone]}`}>
      {children}
    </span>
  )
}
