import { Banknote, HandCoins, Smartphone, TrendingUp } from 'lucide-react'

import { useTodaySummary } from '../../api/dashboard.ts'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import StatCard from '../../components/ui/StatCard.tsx'
import { plural } from '../../lib/format.ts'

const isZero = (amount: string) => Number(amount) === 0

/** Four key figures for today: sales, cash in hand, UPI received (both after refunds), credit given. */
export default function TodayFigures() {
  const { data, isPending, isError, error, refetch } = useTodaySummary()
  if (isError) return <LoadError what="today's figures" error={error} onRetry={() => void refetch()} />
  const t = isPending ? undefined : data

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <StatCard
        label="Today's sales"
        icon={<TrendingUp />}
        tone="bg-cream-100 text-gold-600"
        value={t && <Money value={t.sales_total} />}
      >
        {t &&
          (t.bills === 0 ? (
            <p>No bills yet today</p>
          ) : (
            <>
              <p className="font-medium text-cocoa-800">{plural(t.bills, 'bill')}</p>
              <p>
                Counter <Money value={t.counter.total} /> ({t.counter.bills})
              </p>
              <p>
                Wholesale <Money value={t.wholesale.total} /> ({t.wholesale.bills})
              </p>
            </>
          ))}
      </StatCard>

      <StatCard
        label="Cash in hand"
        icon={<Banknote />}
        tone="bg-green-50 text-paid"
        value={t && <Money value={t.drawer.cash} />}
      >
        {t && <MoneyIn received={t.received.cash} collected={t.collected.cash} refunded={t.refunds.cash} />}
      </StatCard>

      <StatCard
        label="UPI received"
        icon={<Smartphone />}
        tone="bg-blue-50 text-upi"
        value={t && <Money value={t.drawer.upi} />}
      >
        {t && <MoneyIn received={t.received.upi} collected={t.collected.upi} refunded={t.refunds.upi} />}
      </StatCard>

      <StatCard
        label="Credit given today"
        icon={<HandCoins />}
        tone="bg-amber-50 text-credit"
        value={t && <Money value={t.credit_given.total} />}
      >
        {t && (
          <>
            <p>
              {t.credit_given.bills === 0
                ? 'No credit bills today'
                : `${plural(t.credit_given.bills, 'wholesale bill')}, due tomorrow`}
            </p>
            {t.collected.bills > 0 && (
              <p>
                Collected <Money value={t.collected.total} /> ({plural(t.collected.bills, 'bill')})
              </p>
            )}
          </>
        )}
      </StatCard>
    </div>
  )
}

/** How the drawer figure comes about: received (incl. credit collected) − refunded. */
function MoneyIn({ received, collected, refunded }: { received: string; collected: string; refunded: string }) {
  return (
    <>
      <p>
        Received <Money value={received} />
      </p>
      {!isZero(collected) && (
        <p>
          incl. <Money value={collected} /> collected from credit
        </p>
      )}
      {!isZero(refunded) && (
        <p className="text-overdue">
          − refunded <Money value={refunded} />
        </p>
      )}
    </>
  )
}
