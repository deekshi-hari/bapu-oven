import { useState } from 'react'
import { CirclePause, Play, Trash2 } from 'lucide-react'

import { useCartChange, useCarts } from '../../api/billing.ts'
import type { CartBrief, CartStatus } from '../../api/billingTypes.ts'
import { ChannelBadge } from '../../components/billing/BillBadges.tsx'
import Badge from '../../components/ui/Badge.tsx'
import ButtonLink from '../../components/ui/ButtonLink.tsx'
import ConfirmDialog from '../../components/ui/ConfirmDialog.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import Switch from '../../components/ui/Switch.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatMoney, plural, timeAgo } from '../../lib/format.ts'
import { useNow } from '../../lib/useNow.ts'
import { useResumeBill } from './useResumeBill.ts'

const SHOWN: { value: CartStatus; label: string }[] = [
  { value: 'HELD', label: 'On hold' },
  { value: 'OPEN', label: 'Open at a counter' },
]

/**
 * Page 6: Held bills (FRONTEND_PLAN.md §6.3): bills put on hold at any
 * counter (or still open on one), newest first. Resume opens the bill as a tab
 * on the billing screen; Discard throws it away. Refreshes every 30 seconds.
 */
export default function HeldBillsPage() {
  const [status, setStatus] = useState<CartStatus>('HELD')
  const [mine, setMine] = useState(false)
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useCarts(
    { status, mine: mine || undefined, page_size: 50 },
    { refetchInterval: 30_000 },
  )
  const { resume, resuming } = useResumeBill()
  const [discarding, setDiscarding] = useState<CartBrief | null>(null)
  const change = useCartChange()
  const toast = useToast()
  const now = useNow()

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Held bills"
        subtitle="Bills put aside at any counter. Resume one to carry on with it."
        actions={
          <ButtonLink to="/billing" variant="primary">
            Billing screen
          </ButtonLink>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
          {SHOWN.map((s) => (
            <button
              key={s.value}
              type="button"
              aria-pressed={status === s.value}
              onClick={() => setStatus(s.value)}
              className={`h-9 rounded-full px-3.5 text-sm font-medium ring-1 ring-inset ${status === s.value ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
            >
              {s.label}
            </button>
          ))}
        </div>
        <div className="w-52">
          <Switch checked={mine} onChange={setMine} label="Only bills I started" />
        </div>
      </div>

      {isPending ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }, (_, i) => (
            <Skeleton key={i} className="h-20 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the held bills" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<CirclePause />} title={status === 'HELD' ? 'No bills on hold' : 'No other bills open'}>
          {status === 'HELD' ? 'Press Hold (F8) on the billing screen to put a bill aside.' : 'Bills being made at a counter show here.'}
        </EmptyState>
      ) : (
        <ul className={`space-y-3 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          {data.results.map((cart) => (
            <li key={cart.id} className="flex flex-wrap items-center gap-x-6 gap-y-3 rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
              <div className="min-w-0 flex-1 basis-56">
                <p className="flex flex-wrap items-center gap-2">
                  <span className="truncate font-semibold text-cocoa-900">{cart.label || 'No label'}</span>
                  <ChannelBadge channel={cart.channel} />
                  {cart.status === 'OPEN' && <Badge tone="info">Open</Badge>}
                </p>
                <p className="mt-0.5 text-sm text-cocoa-600">
                  {cart.customer.is_walk_in ? 'Walk-in customer' : `${cart.customer.name} · ${cart.customer.code}`}
                </p>
                <p className="mt-0.5 text-xs text-cocoa-500">
                  {plural(cart.item_count, 'item')} · {cart.created_by ?? 'someone'}, {timeAgo(cart.updated_at, now)}
                </p>
              </div>
              <p className="text-lg font-semibold text-cocoa-900">
                <Money value={cart.grand_total} />
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setDiscarding(cart)}
                  className="inline-flex h-11 items-center gap-1.5 rounded-xl px-3.5 text-sm font-semibold text-red-700 ring-1 ring-red-200 ring-inset hover:bg-red-50"
                >
                  <Trash2 aria-hidden className="size-4" /> Discard
                </button>
                <button
                  type="button"
                  onClick={() => resume(cart.id)}
                  disabled={resuming !== null}
                  className="inline-flex h-11 items-center gap-1.5 rounded-xl bg-cocoa-900 px-4 text-sm font-semibold text-cream-50 hover:bg-cocoa-800 disabled:opacity-60"
                >
                  <Play aria-hidden className="size-4" /> {resuming === cart.id ? 'Opening…' : 'Resume'}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {discarding && (
        <ConfirmDialog
          open
          danger
          title="Discard this bill?"
          confirmLabel="Discard bill"
          busy={change.isPending}
          error={change.error}
          onClose={() => {
            change.reset()
            setDiscarding(null)
          }}
          onConfirm={() =>
            change.mutate(
              { kind: 'discard', cartId: discarding.id },
              {
                onSuccess: () => {
                  toast.show({ tone: 'info', title: 'Bill discarded', message: `${discarding.label || 'No label'} · ${formatMoney(discarding.grand_total)}` })
                  setDiscarding(null)
                },
              },
            )
          }
        >
          <p>
            <span className="font-medium">{discarding.label || 'No label'}</span> ({plural(discarding.item_count, 'item')},{' '}
            {formatMoney(discarding.grand_total)}) is thrown away. Nothing is saved and no bill number is used.
          </p>
        </ConfirmDialog>
      )}
    </div>
  )
}
