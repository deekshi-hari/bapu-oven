import { CirclePause } from 'lucide-react'
import { Link } from 'react-router'

import { useHeldCarts } from '../../api/dashboard.ts'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { plural, timeAgo } from '../../lib/format.ts'
import { useNow } from '../../lib/useNow.ts'
import { useResumeBill } from '../billing/useResumeBill.ts'

/** Bills put on hold at any counter, with Resume. Same cache as the top bar's badge. */
export default function HeldBillsCard({ className = '' }: { className?: string }) {
  const { data, isPending, isError, error, refetch } = useHeldCarts()
  const { resume, resuming } = useResumeBill()
  const now = useNow()

  return (
    <Card
      title="Held bills"
      icon={<CirclePause />}
      className={className}
      action={
        <Link to="/billing/held" className="text-sm font-medium text-gold-600 hover:text-gold-500">
          Open list
        </Link>
      }
    >
      {isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-16 w-full" />
          <Skeleton className="h-16 w-full" />
        </div>
      ) : isError ? (
        <LoadError what="held bills" error={error} onRetry={() => void refetch()} />
      ) : data.length === 0 ? (
        <EmptyState icon={<CirclePause />} title="No bills on hold">
          Bills put on hold at any counter show here.
        </EmptyState>
      ) : (
        <ul className="space-y-3">
          {data.map((cart) => (
            <li key={cart.id} className="rounded-xl bg-cream-50 p-3.5 ring-1 ring-cocoa-900/5">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-medium text-cocoa-900">{cart.label || 'No label'}</p>
                  <p className="text-sm text-cocoa-600">
                    {cart.customer.is_walk_in ? 'Walk-in' : cart.customer.name}
                    <span
                      className={`ml-2 rounded-md px-1.5 py-0.5 text-[11px] font-medium ${cart.channel === 'WHOLESALE' ? 'bg-amber-50 text-credit' : 'bg-cream-200 text-cocoa-700'}`}
                    >
                      {cart.channel === 'WHOLESALE' ? 'Wholesale' : 'Counter'}
                    </span>
                  </p>
                </div>
                <p className="font-semibold text-cocoa-900">
                  <Money value={cart.grand_total} />
                </p>
              </div>
              <div className="mt-2 flex items-center justify-between gap-3 text-xs text-cocoa-600">
                <span>
                  {plural(cart.item_count, 'item')} · {cart.created_by ?? 'someone'}, {timeAgo(cart.updated_at, now)}
                </span>
                <button
                  type="button"
                  onClick={() => resume(cart.id)}
                  disabled={resuming !== null}
                  className="rounded-lg bg-cocoa-900 px-3 py-1.5 text-xs font-semibold text-cream-50 hover:bg-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none disabled:opacity-60"
                >
                  {resuming === cart.id ? 'Opening…' : 'Resume'}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
