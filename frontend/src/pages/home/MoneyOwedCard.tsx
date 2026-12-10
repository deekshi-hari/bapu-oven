import { ArrowRight, HandCoins, Phone } from 'lucide-react'
import { Link } from 'react-router'

import { useOutstanding, type OutstandingSummary } from '../../api/dashboard.ts'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { daysBetween, shopToday } from '../../lib/dates.ts'
import { formatShortDate, plural } from '../../lib/format.ts'
import { useNow } from '../../lib/useNow.ts'

const TITLE = 'Money owed'

/** "today", "tomorrow" or "23 Nov". */
function dueLabel(due: string | null, today: string): string {
  if (!due) return '-'
  const days = daysBetween(today, due)
  return days === 0 ? 'today' : days === 1 ? 'tomorrow' : formatShortDate(due)
}
const TOP = 5

/** Total owed and overdue, and the 5 customers who owe the most (with Collect). */
export default function MoneyOwedCard({ className = '' }: { className?: string }) {
  const { data, isPending, isError, error, refetch } = useOutstanding()

  return (
    <Card
      title={TITLE}
      icon={<HandCoins />}
      className={className}
      action={
        data && data.customers.length > 0 ? (
          <Link to="/outstanding" className="inline-flex items-center gap-1 text-sm font-medium text-gold-600 hover:text-gold-500">
            See all {data.customers.length} <ArrowRight aria-hidden className="size-4" />
          </Link>
        ) : undefined
      }
    >
      {isPending ? (
        <div className="space-y-3">
          <Skeleton className="h-16 w-full" />
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="money owed" error={error} onRetry={() => void refetch()} />
      ) : data.customers.length === 0 ? (
        <EmptyState icon={<HandCoins />} title="Nobody owes money right now">
          Credit bills will show here until they are paid.
        </EmptyState>
      ) : (
        <Owed data={data} />
      )}
    </Card>
  )
}

function Owed({ data }: { data: OutstandingSummary }) {
  const today = shopToday(useNow())
  return (
    <>
      <dl className="grid grid-cols-3 gap-3 rounded-xl bg-cream-50 p-4 ring-1 ring-cocoa-900/5">
        <div>
          <dt className="text-xs font-medium text-cocoa-600">Total owed</dt>
          <dd className="mt-1 text-lg font-semibold text-cocoa-900 sm:text-xl">
            <Money value={data.total_outstanding} />
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-cocoa-600">Overdue</dt>
          <dd className="mt-1 text-lg font-semibold text-overdue sm:text-xl">
            <Money value={data.total_overdue} />
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-cocoa-600">Customers</dt>
          <dd className="mt-1 text-lg font-semibold text-cocoa-900 sm:text-xl">{data.customers.length}</dd>
        </div>
      </dl>

      <h3 className="mt-5 mb-1 text-xs font-semibold tracking-wider text-cocoa-600 uppercase">Who owes the most</h3>
      <ul className="divide-y divide-cocoa-900/8">
        {data.customers.slice(0, TOP).map((c) => {
          const overdueDays = c.oldest_due_date ? daysBetween(c.oldest_due_date, today) : 0
          const isOverdue = Number(c.overdue) > 0
          return (
            <li key={c.customer_id} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-3">
              <div className="min-w-0 flex-1">
                <Link to={`/customers/${c.customer_id}`} className="font-medium text-cocoa-900 hover:underline">
                  {c.name}
                </Link>
                <p className="flex flex-wrap items-center gap-x-3 text-sm text-cocoa-600">
                  <a href={`tel:${c.phone}`} className="inline-flex items-center gap-1 hover:text-cocoa-900">
                    <Phone aria-hidden className="size-3.5" /> {c.phone}
                  </a>
                  <span>{plural(c.unpaid_bills, 'unpaid bill')}</span>
                </p>
              </div>
              <div className="text-right">
                <p className="font-semibold text-cocoa-900">
                  <Money value={c.outstanding} />
                </p>
                {isOverdue ? (
                  <p className="text-xs font-medium text-overdue">
                    <Money value={c.overdue} /> overdue · {plural(overdueDays, 'day')}
                  </p>
                ) : (
                  <p className="text-xs text-cocoa-600">
                    Due {dueLabel(c.oldest_due_date, today)}
                  </p>
                )}
              </div>
              <Link
                to={`/outstanding/${c.customer_id}`}
                className="rounded-lg px-3 py-1.5 text-sm font-medium text-cocoa-900 ring-1 ring-cocoa-900/15 hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
              >
                Collect
              </Link>
            </li>
          )
        })}
      </ul>
    </>
  )
}
