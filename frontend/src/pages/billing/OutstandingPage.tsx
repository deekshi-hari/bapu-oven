import { useMemo, useState } from 'react'
import { AlarmClock, CalendarDays, HandCoins, Phone, Users } from 'lucide-react'
import { Link, useNavigate } from 'react-router'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { useOutstandingSummary } from '../../api/billing.ts'
import type { OutstandingCustomer } from '../../api/billingTypes.ts'
import ChartCard from '../../charts/ChartCard.tsx'
import { chartTooltip } from '../../charts/ChartTooltip.tsx'
import { AXIS_TICK, CHART_COLORS, toChartNumber } from '../../charts/theme.ts'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Select from '../../components/ui/Select.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import StatCard from '../../components/ui/StatCard.tsx'
import Switch from '../../components/ui/Switch.tsx'
import { daysBetween } from '../../lib/dates.ts'
import { fromPaise, toPaise } from '../../lib/decimal.ts'
import { formatDate, formatMoney, formatRupeesShort, formatShortDate, plural } from '../../lib/format.ts'

type Sort = 'amount' | 'oldest'
const TOP = 10

/** "2 days overdue" / "due today" / "due tomorrow" for the oldest unpaid bill. */
function dueWords(c: OutstandingCustomer, asOf: string): { text: string; late: boolean } {
  if (!c.oldest_due_date) return { text: 'no due date', late: false }
  const days = daysBetween(c.oldest_due_date, asOf)
  if (days > 0) return { text: `${plural(days, 'day')} overdue`, late: true }
  if (days === 0) return { text: 'due today', late: false }
  return { text: days === -1 ? 'due tomorrow' : `due ${formatShortDate(c.oldest_due_date)}`, late: false }
}

interface ChartRow {
  id: number
  name: string
  overdue: number
  notDue: number
  owes: string
  overdueText: string
  notDueText: string
}

/**
 * Page 11: who owes money (FRONTEND_PLAN.md §6.3), where collection starts
 * each morning. The server sends the whole list (about 35 customers at most),
 * so "overdue only" and the sorting happen on the page.
 */
export default function OutstandingPage() {
  const { data, isPending, isError, error, refetch } = useOutstandingSummary()
  const [overdueOnly, setOverdueOnly] = useState(false)
  const [sort, setSort] = useState<Sort>('amount')

  const rows = useMemo(() => {
    const list = (data?.customers ?? []).filter((c) => !overdueOnly || toPaise(c.overdue) > 0)
    if (sort === 'amount') return list // the server sends them biggest first
    const due = (c: OutstandingCustomer) => c.oldest_due_date ?? '9999-12-31'
    return [...list].sort((a, b) => due(a).localeCompare(due(b)) || toPaise(b.outstanding) - toPaise(a.outstanding))
  }, [data, overdueOnly, sort])

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader title="Outstanding" subtitle="Wholesale customers with unpaid bills. Credit bills are due the day after the bill." />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Total owed" icon={<HandCoins />} value={data ? <Money value={data.total_outstanding} /> : undefined}>
          {data && `${plural(data.customers.reduce((n, c) => n + c.unpaid_bills, 0), 'unpaid bill')}`}
        </StatCard>
        <StatCard label="Overdue" icon={<AlarmClock />} tone="bg-red-50 text-overdue" value={data ? <span className="text-overdue"><Money value={data.total_overdue} /></span> : undefined}>
          {data && `${plural(data.customers.filter((c) => toPaise(c.overdue) > 0).length, 'customer')} late`}
        </StatCard>
        <StatCard label="Customers who owe" icon={<Users />} value={data ? data.customers.length : undefined} />
        <StatCard label="As of" icon={<CalendarDays />} value={data ? formatDate(data.as_of) : undefined} />
      </div>

      {isPending ? (
        <Skeleton className="h-80 w-full" />
      ) : isError ? (
        <LoadError what="who owes money" error={error} onRetry={() => void refetch()} />
      ) : data.customers.length === 0 ? (
        <EmptyState icon={<HandCoins />} title="Nobody owes money right now">
          Credit bills show here until they are paid.
        </EmptyState>
      ) : (
        <>
          <TopChart customers={data.customers} />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="w-56">
              <Switch checked={overdueOnly} onChange={setOverdueOnly} label="Overdue only" />
            </div>
            <Select label="Sort by" hideLabel value={sort} onChange={(e) => setSort(e.target.value as Sort)} className="w-60">
              <option value="amount">Sort: owes the most</option>
              <option value="oldest">Sort: oldest due date</option>
            </Select>
          </div>
          {rows.length === 0 ? (
            <EmptyState icon={<AlarmClock />} title="Nothing is overdue">
              Everyone who owes money is still within their due date.
            </EmptyState>
          ) : (
            <>
              <OutstandingTable rows={rows} asOf={data.as_of} />
              <OutstandingCards rows={rows} asOf={data.as_of} />
            </>
          )}
        </>
      )}
    </div>
  )
}

function CollectLink({ id, name }: { id: number; name: string }) {
  return (
    <Link
      to={`/outstanding/${id}`}
      aria-label={`Collect payment from ${name}`}
      className="inline-flex h-10 items-center rounded-xl bg-cocoa-900 px-4 text-sm font-semibold text-cream-50 hover:bg-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
    >
      Collect
    </Link>
  )
}

function OutstandingTable({ rows, asOf }: { rows: OutstandingCustomer[]; asOf: string }) {
  return (
    <div className="hidden overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8 md:block">
      <table className="w-full text-sm">
        <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
          <tr>
            <th className="px-4 py-3 font-medium">Customer</th>
            <th className="px-4 py-3 text-right font-medium">Owes</th>
            <th className="px-4 py-3 text-right font-medium">Overdue</th>
            <th className="px-4 py-3 font-medium">Oldest bill</th>
            <th className="px-4 py-3">
              <span className="sr-only">Collect</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-cocoa-900/8">
          {rows.map((c) => {
            const due = dueWords(c, asOf)
            return (
              <tr key={c.customer_id}>
                <td className="px-4 py-3">
                  <Link to={`/customers/${c.customer_id}`} className="font-medium text-cocoa-900 hover:underline">
                    {c.name}
                  </Link>
                  <p className="mt-0.5 flex flex-wrap gap-x-3 text-xs text-cocoa-500">
                    <span>{c.code}</span>
                    {c.phone && (
                      <a href={`tel:+91${c.phone}`} className="inline-flex items-center gap-1 hover:text-cocoa-900 hover:underline">
                        <Phone aria-hidden className="size-3" /> {c.phone}
                      </a>
                    )}
                  </p>
                </td>
                <td className="px-4 py-3 text-right whitespace-nowrap">
                  <p className="font-semibold text-cocoa-900">
                    <Money value={c.outstanding} />
                  </p>
                  <p className="text-xs text-cocoa-500">{plural(c.unpaid_bills, 'bill')}</p>
                </td>
                <td className="px-4 py-3 text-right whitespace-nowrap">
                  {toPaise(c.overdue) > 0 ? (
                    <>
                      <p className="font-semibold text-overdue">
                        <Money value={c.overdue} />
                      </p>
                      <p className="text-xs text-overdue">{plural(c.overdue_bills, 'bill')}</p>
                    </>
                  ) : (
                    <span className="text-cocoa-500">–</span>
                  )}
                </td>
                <td className="px-4 py-3 whitespace-nowrap">
                  <p className="text-cocoa-800">{c.oldest_due_date ? `Due ${formatShortDate(c.oldest_due_date)}` : '–'}</p>
                  <p className={`text-xs ${due.late ? 'font-semibold text-overdue' : 'text-cocoa-500'}`}>{due.text}</p>
                </td>
                <td className="px-4 py-3 text-right">
                  <CollectLink id={c.customer_id} name={c.name} />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function OutstandingCards({ rows, asOf }: { rows: OutstandingCustomer[]; asOf: string }) {
  return (
    <ul className="space-y-3 md:hidden">
      {rows.map((c) => {
        const due = dueWords(c, asOf)
        return (
          <li key={c.customer_id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
            <div className="flex items-start justify-between gap-3">
              <div className="min-w-0">
                <Link to={`/customers/${c.customer_id}`} className="font-medium text-cocoa-900 hover:underline">
                  {c.name}
                </Link>
                <p className="text-xs text-cocoa-500">
                  {c.code} · {plural(c.unpaid_bills, 'bill')}
                </p>
              </div>
              <p className="text-lg font-semibold text-cocoa-900">
                <Money value={c.outstanding} />
              </p>
            </div>
            <p className={`mt-1 text-sm ${due.late ? 'font-medium text-overdue' : 'text-cocoa-600'}`}>
              {toPaise(c.overdue) > 0 && (
                <>
                  <Money value={c.overdue} /> overdue ·{' '}
                </>
              )}
              {due.text}
            </p>
            <div className="mt-3 flex justify-end gap-2">
              {c.phone && (
                <a
                  href={`tel:+91${c.phone}`}
                  aria-label={`Call ${c.name}`}
                  className="grid size-10 place-items-center rounded-xl bg-cream-100 text-cocoa-900 ring-1 ring-cocoa-900/10"
                >
                  <Phone aria-hidden className="size-5" />
                </a>
              )}
              <CollectLink id={c.customer_id} name={c.name} />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

/** Who owes the most: the top 10, each bar split into overdue (red) and not yet due (amber). Tap a bar to collect. */
function TopChart({ customers }: { customers: OutstandingCustomer[] }) {
  const navigate = useNavigate()
  const rows: ChartRow[] = customers.slice(0, TOP).map((c) => {
    const notDue = fromPaise(toPaise(c.outstanding) - toPaise(c.overdue))
    return {
      id: c.customer_id,
      name: c.name,
      overdue: toChartNumber(c.overdue),
      notDue: toChartNumber(notDue),
      owes: c.outstanding,
      overdueText: c.overdue,
      notDueText: notDue,
    }
  })
  const open = (row: unknown) => {
    const id = (row as { payload?: ChartRow } | undefined)?.payload?.id
    if (id) void navigate(`/outstanding/${id}`)
  }
  return (
    <ChartCard
      title="Who owes the most"
      icon={<HandCoins />}
      subtitle={
        <span className="flex flex-wrap gap-x-4 gap-y-1">
          <Legend color={CHART_COLORS.overdue} label="Overdue" />
          <Legend color={CHART_COLORS.credit} label="Not yet due" />
          <span className="text-cocoa-500">Tap a bar to collect.</span>
        </span>
      }
      chart={
        <div style={{ height: Math.max(160, rows.length * 34 + 30) }}>
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} layout="vertical" margin={{ top: 0, right: 12, bottom: 0, left: 0 }}>
              <CartesianGrid horizontal={false} stroke={CHART_COLORS.grid} strokeDasharray="3 3" />
              <XAxis type="number" tick={AXIS_TICK} tickLine={false} axisLine={false} tickFormatter={formatRupeesShort} />
              <YAxis type="category" dataKey="name" tick={AXIS_TICK} tickLine={false} axisLine={false} width={150} />
              <Tooltip
                cursor={{ fill: 'rgba(176, 122, 53, 0.08)' }}
                content={chartTooltip<ChartRow>((r) => (
                  <>
                    <p className="font-semibold">{r.name}</p>
                    <p>Owes {formatMoney(r.owes)}</p>
                    {r.overdue > 0 && <p>Overdue {formatMoney(r.overdueText)}</p>}
                    {r.notDue > 0 && <p>Not yet due {formatMoney(r.notDueText)}</p>}
                  </>
                ))}
              />
              <Bar dataKey="overdue" stackId="owed" fill={CHART_COLORS.overdue} onClick={open} className="clickable" barSize={20} />
              <Bar dataKey="notDue" stackId="owed" fill={CHART_COLORS.credit} onClick={open} className="clickable" barSize={20} radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      }
      table={
        <table className="w-full text-sm">
          <thead className="text-left text-cocoa-600">
            <tr>
              <th className="py-2 font-medium">Customer</th>
              <th className="py-2 text-right font-medium">Overdue</th>
              <th className="py-2 text-right font-medium">Not yet due</th>
              <th className="py-2 text-right font-medium">Owes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-cocoa-900/8">
            {rows.map((r) => (
              <tr key={r.id}>
                <td className="py-2">
                  <Link to={`/outstanding/${r.id}`} className="font-medium text-cocoa-900 hover:underline">
                    {r.name}
                  </Link>
                </td>
                <td className="py-2 text-right text-overdue">
                  <Money value={r.overdueText} />
                </td>
                <td className="py-2 text-right">
                  <Money value={r.notDueText} />
                </td>
                <td className="py-2 text-right font-semibold">
                  <Money value={r.owes} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      }
    />
  )
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden className="size-2.5 rounded-sm" style={{ background: color }} />
      {label}
    </span>
  )
}
