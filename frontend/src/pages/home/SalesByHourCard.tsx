import { Clock } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { useTodaySummary } from '../../api/dashboard.ts'
import ChartCard from '../../charts/ChartCard.tsx'
import { chartTooltip } from '../../charts/ChartTooltip.tsx'
import { AXIS_TICK, CHART_COLORS, toChartNumber } from '../../charts/theme.ts'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { formatHour, formatMoney, formatRupeesShort, plural, shopHour } from '../../lib/format.ts'
import { useNow } from '../../lib/useNow.ts'

interface Row {
  hour: number
  label: string
  value: number
  total: string
  bills: number
}

const TITLE = 'Sales by hour'

/** Bar chart of today's sales per hour; the current hour is highlighted. */
export default function SalesByHourCard({ className = '' }: { className?: string }) {
  const { data, isPending, isError, error, refetch } = useTodaySummary()
  const now = useNow()

  if (isPending)
    return (
      <Card title={TITLE} icon={<Clock />} className={className}>
        <Skeleton className="h-64 w-full" />
      </Card>
    )
  if (isError)
    return (
      <Card title={TITLE} icon={<Clock />} className={className}>
        <LoadError what="sales by hour" error={error} onRetry={() => void refetch()} />
      </Card>
    )

  const rows: Row[] = data.by_hour.map((h) => ({
    hour: h.hour,
    label: formatHour(h.hour),
    value: toChartNumber(h.total),
    total: h.total,
    bills: h.bills,
  }))
  if (rows.every((r) => r.bills === 0))
    return (
      <Card title={TITLE} icon={<Clock />} className={className}>
        <EmptyState icon={<Clock />} title="No sales yet today">
          The chart fills in as bills are made.
        </EmptyState>
      </Card>
    )

  const nowHour = shopHour(now)
  const busiest = rows.reduce((best, r) => (r.value > best.value ? r : best), rows[0])

  return (
    <ChartCard
      title={TITLE}
      icon={<Clock />}
      className={className}
      subtitle={
        <>
          Busiest hour: <span className="font-medium text-cocoa-800">{busiest.label}</span> (
          <Money value={busiest.total} />)
        </>
      }
      chart={
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
              <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={false} interval="preserveStartEnd" />
              <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} width={52} tickFormatter={formatRupeesShort} />
              <Tooltip
                cursor={{ fill: 'rgba(176, 122, 53, 0.08)' }}
                content={chartTooltip<Row>((r) => (
                  <>
                    <p className="font-semibold">
                      {formatHour(r.hour)} – {formatHour((r.hour + 1) % 24)}
                    </p>
                    <p>
                      {formatMoney(r.total)} · {plural(r.bills, 'bill')}
                    </p>
                  </>
                ))}
              />
              <Bar dataKey="value" animationDuration={600} radius={[6, 6, 0, 0]} maxBarSize={36}>
                {rows.map((r) => (
                  <Cell key={r.hour} fill={r.hour === nowHour ? CHART_COLORS.barHighlight : CHART_COLORS.bar} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      }
      table={
        <div className="max-h-64 overflow-y-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-white text-left text-cocoa-600">
              <tr>
                <th className="py-2 font-medium">Hour</th>
                <th className="py-2 text-right font-medium">Bills</th>
                <th className="py-2 text-right font-medium">Sales</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-cocoa-900/8">
              {rows.map((r) => (
                <tr key={r.hour}>
                  <td className="py-1.5">
                    {formatHour(r.hour)} – {formatHour((r.hour + 1) % 24)}
                  </td>
                  <td className="py-1.5 text-right tabular-nums">{r.bills}</td>
                  <td className="py-1.5 text-right">
                    <Money value={r.total} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      }
    />
  )
}
