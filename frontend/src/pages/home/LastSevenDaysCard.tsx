import { CalendarDays } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { useLastSevenDays } from '../../api/dashboard.ts'
import ChartCard from '../../charts/ChartCard.tsx'
import { chartTooltip } from '../../charts/ChartTooltip.tsx'
import { AXIS_TICK, CHART_COLORS, toChartNumber } from '../../charts/theme.ts'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { shopToday } from '../../lib/dates.ts'
import { formatMoney, formatRupeesShort, formatShortDate, formatWeekday, plural } from '../../lib/format.ts'
import { useNow } from '../../lib/useNow.ts'

interface Row {
  date: string
  label: string
  value: number
  total: string
  bills: number
}

const TITLE = 'Last 7 days'

/** Daily sales for the past week (Owner, Manager): GET reports/sales-by-day/. */
export default function LastSevenDaysCard({ className = '' }: { className?: string }) {
  const { data, isPending, isError, error, refetch } = useLastSevenDays()
  const now = useNow()

  if (isPending)
    return (
      <Card title={TITLE} icon={<CalendarDays />} className={className}>
        <Skeleton className="h-56 w-full" />
      </Card>
    )
  if (isError)
    return (
      <Card title={TITLE} icon={<CalendarDays />} className={className}>
        <LoadError what="the last 7 days" error={error} onRetry={() => void refetch()} />
      </Card>
    )

  const today = shopToday(now)
  const rows: Row[] = data.map((d) => ({
    date: d.date,
    label: `${formatWeekday(d.date)} ${formatShortDate(d.date).split(' ')[0]}`,
    value: toChartNumber(d.total),
    total: d.total,
    bills: d.bills,
  }))
  if (rows.every((r) => r.bills === 0))
    return (
      <Card title={TITLE} icon={<CalendarDays />} className={className}>
        <EmptyState icon={<CalendarDays />} title="No sales in the last 7 days" />
      </Card>
    )
  const best = rows.reduce((top, r) => (r.value > top.value ? r : top), rows[0])

  return (
    <ChartCard
      title={TITLE}
      icon={<CalendarDays />}
      className={className}
      subtitle={
        <>
          Best day: <span className="font-medium text-cocoa-800">{formatWeekday(best.date)}, {formatShortDate(best.date)}</span> (
          <Money value={best.total} />)
        </>
      }
      chart={
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} margin={{ top: 8, right: 4, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
              <XAxis dataKey="label" tick={AXIS_TICK} tickLine={false} axisLine={false} />
              <YAxis tick={AXIS_TICK} tickLine={false} axisLine={false} width={52} tickFormatter={formatRupeesShort} />
              <Tooltip
                cursor={{ fill: 'rgba(176, 122, 53, 0.08)' }}
                content={chartTooltip<Row>((r) => (
                  <>
                    <p className="font-semibold">
                      {formatWeekday(r.date)}, {formatShortDate(r.date)}
                      {r.date === today ? ' (today)' : ''}
                    </p>
                    <p>
                      {formatMoney(r.total)} · {plural(r.bills, 'bill')}
                    </p>
                  </>
                ))}
              />
              <Bar dataKey="value" animationDuration={600} radius={[6, 6, 0, 0]} maxBarSize={56}>
                {rows.map((r) => (
                  <Cell key={r.date} fill={r.date === today ? CHART_COLORS.barHighlight : CHART_COLORS.bar} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      }
      table={
        <table className="w-full text-sm">
          <thead className="text-left text-cocoa-600">
            <tr>
              <th className="py-2 font-medium">Day</th>
              <th className="py-2 text-right font-medium">Bills</th>
              <th className="py-2 text-right font-medium">Sales</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-cocoa-900/8">
            {rows.map((r) => (
              <tr key={r.date}>
                <td className="py-1.5">
                  {formatWeekday(r.date)}, {formatShortDate(r.date)}
                </td>
                <td className="py-1.5 text-right tabular-nums">{r.bills}</td>
                <td className="py-1.5 text-right">
                  <Money value={r.total} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}
