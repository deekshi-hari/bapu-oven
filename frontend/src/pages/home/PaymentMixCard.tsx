import { ChartPie } from 'lucide-react'
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'

import { useTodaySummary } from '../../api/dashboard.ts'
import ChartCard from '../../charts/ChartCard.tsx'
import { chartTooltip } from '../../charts/ChartTooltip.tsx'
import { CHART_COLORS, toChartNumber } from '../../charts/theme.ts'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { formatMoney } from '../../lib/format.ts'

interface Slice {
  key: string
  label: string
  amount: string
  value: number
  color: string
}

const TITLE = 'How customers paid'

/** Donut of today's sales: cash, UPI and credit. */
export default function PaymentMixCard({ className = '' }: { className?: string }) {
  const { data, isPending, isError, error, refetch } = useTodaySummary()

  if (isPending)
    return (
      <Card title={TITLE} icon={<ChartPie />} className={className}>
        <Skeleton className="mx-auto size-48 rounded-full" />
      </Card>
    )
  if (isError)
    return (
      <Card title={TITLE} icon={<ChartPie />} className={className}>
        <LoadError what="payments" error={error} onRetry={() => void refetch()} />
      </Card>
    )

  const slices: Slice[] = [
    { key: 'cash', label: 'Cash', amount: data.paid.cash, value: 0, color: CHART_COLORS.cash },
    { key: 'upi', label: 'UPI', amount: data.paid.upi, value: 0, color: CHART_COLORS.upi },
    { key: 'credit', label: 'Credit', amount: data.credit_given.total, value: 0, color: CHART_COLORS.credit },
  ].map((s) => ({ ...s, value: toChartNumber(s.amount) }))
  const whole = slices.reduce((sum, s) => sum + s.value, 0) // only for the % labels
  if (whole === 0)
    return (
      <Card title={TITLE} icon={<ChartPie />} className={className}>
        <EmptyState icon={<ChartPie />} title="No payments yet today" />
      </Card>
    )
  const percent = (s: Slice) => `${Math.round((s.value / whole) * 100)}%`

  return (
    <ChartCard
      title={TITLE}
      icon={<ChartPie />}
      className={className}
      chart={
        <div className="flex flex-col items-center gap-4">
          <div className="relative h-48 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={slices} dataKey="value" nameKey="label" innerRadius="62%" outerRadius="92%" paddingAngle={2} stroke="none" animationDuration={600}>
                  {slices.map((s) => (
                    <Cell key={s.key} fill={s.color} />
                  ))}
                </Pie>
                <Tooltip
                  content={chartTooltip<Slice>((s) => (
                    <p>
                      <span className="font-semibold">{s.label}</span> {formatMoney(s.amount)} ({percent(s)})
                    </p>
                  ))}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="pointer-events-none absolute inset-0 grid place-items-center text-center">
              <div>
                <p className="text-xs text-cocoa-600">Sales</p>
                <p className="text-lg font-semibold text-cocoa-900">
                  <Money value={data.sales_total} />
                </p>
              </div>
            </div>
          </div>
          <Legend slices={slices} percent={percent} />
        </div>
      }
      table={<Legend slices={slices} percent={percent} />}
    />
  )
}

function Legend({ slices, percent }: { slices: Slice[]; percent: (s: Slice) => string }) {
  return (
    <ul className="w-full space-y-2 text-sm">
      {slices.map((s) => (
        <li key={s.key} className="flex items-center gap-2.5">
          <span aria-hidden className="size-3 rounded-sm" style={{ backgroundColor: s.color }} />
          <span className="font-medium text-cocoa-800">{s.label}</span>
          <span className="text-cocoa-500">{percent(s)}</span>
          <Money value={s.amount} className="ml-auto text-cocoa-900" />
        </li>
      ))}
    </ul>
  )
}
