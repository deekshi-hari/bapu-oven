import { NEEDS } from '../../auth/permissions.ts'
import { usePermission } from '../../auth/useAuth.ts'
import EmployeeWelcome from './EmployeeWelcome.tsx'
import HeldBillsCard from './HeldBillsCard.tsx'
import HomeHeader from './HomeHeader.tsx'
import LastSevenDaysCard from './LastSevenDaysCard.tsx'
import MoneyOwedCard from './MoneyOwedCard.tsx'
import PaymentMixCard from './PaymentMixCard.tsx'
import SalesByHourCard from './SalesByHourCard.tsx'
import TodayFigures from './TodayFigures.tsx'

/**
 * Page 4: Home / dashboard (FRONTEND_PLAN.md §6.2).
 *
 * Each card shows only with its permission, and each card fetches its own data
 * with a hook (useTodaySummary, useOutstanding …): this page passes no data down.
 * Cards that use the same data (today's figures, sales by hour, payment mix)
 * share one cached request.
 */
export default function HomePage() {
  const seesToday = usePermission('reports.today')
  const seesOwed = usePermission(NEEDS.outstanding)
  const bills = usePermission(NEEDS.billing)
  const seesWeek = usePermission('reports.sales')

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <HomeHeader />

      {!seesToday && !seesOwed && !bills ? (
        <EmployeeWelcome />
      ) : (
        <>
          {seesToday && (
            <>
              <TodayFigures />
              <div className="grid gap-6 lg:grid-cols-3">
                <SalesByHourCard className="lg:col-span-2" />
                <PaymentMixCard />
              </div>
            </>
          )}

          {(seesOwed || bills) && (
            <div className="grid items-start gap-6 lg:grid-cols-3">
              {seesOwed && <MoneyOwedCard className={bills ? 'lg:col-span-2' : 'lg:col-span-3'} />}
              {bills && <HeldBillsCard className={seesOwed ? '' : 'lg:col-span-3'} />}
            </div>
          )}

          {seesWeek && <LastSevenDaysCard />}
        </>
      )}

    </div>
  )
}
