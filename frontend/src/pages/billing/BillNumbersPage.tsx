import { useCallback, useMemo } from 'react'
import { Hash, Info, ListOrdered } from 'lucide-react'
import { Link } from 'react-router'

import { BILLS_PAGE_SIZE, useNumbersUsed, useSequences } from '../../api/billing.ts'
import type { RegisterQuery, RegisterRow, Series } from '../../api/billingTypes.ts'
import DateRangeFilter from '../../components/billing/DateRangeFilter.tsx'
import Badge from '../../components/ui/Badge.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Pagination from '../../components/ui/Pagination.tsx'
import SearchInput from '../../components/ui/SearchInput.tsx'
import Select from '../../components/ui/Select.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { DATE_PRESET_LABEL, DATE_PRESETS, presetRange, type DatePreset } from '../../lib/dateRanges.ts'
import { shopToday } from '../../lib/dates.ts'
import { formatDateTime, plural } from '../../lib/format.ts'
import { useBackToFirstPageIfGone } from '../../lib/usePageParam.ts'
import { useUrlParams } from '../../lib/useUrlParams.ts'

const SERIES_NAME: Record<Series, string> = {
  COUNTER_BILL: 'Counter bills',
  WHOLESALE_BILL: 'Wholesale bills',
  CREDIT_NOTE: 'Credit notes',
}
const SERIES_PREFIX: Record<Series, string> = { COUNTER_BILL: 'CB', WHOLESALE_BILL: 'WS', CREDIT_NOTE: 'CN' }
const SERIES: Series[] = ['COUNTER_BILL', 'WHOLESALE_BILL', 'CREDIT_NOTE']
const SORTS = [
  { value: '', label: 'Newest first' },
  { value: 'created_at', label: 'Oldest first' },
  { value: 'number', label: 'By number' },
]

interface Filters {
  series: Series | ''
  preset: DatePreset
  from: string
  to: string
  search: string
  sort: string
  page: number
}

/** The numbers-used filters, kept in the address (/bill-numbers?type=WHOLESALE_BILL&when=month). Default: this month, all types. */
function useNumberFilters() {
  const [params, changeParams] = useUrlParams()
  const filters = useMemo<Filters>(() => {
    const preset = params.get('when') as DatePreset | null
    const series = params.get('type') as Series | null
    return {
      series: series && SERIES.includes(series) ? series : '',
      preset: preset && DATE_PRESETS.includes(preset) ? preset : 'month',
      from: params.get('from') ?? '',
      to: params.get('to') ?? '',
      search: params.get('q') ?? '',
      sort: params.get('sort') ?? '',
      page: Math.max(1, Number(params.get('page')) || 1),
    }
  }, [params])
  const query = useMemo<RegisterQuery>(() => {
    const range = filters.preset === 'custom' ? { from: filters.from, to: filters.to } : presetRange(filters.preset, shopToday())
    return {
      series: filters.series || undefined,
      date_from: range.from || undefined,
      date_to: range.to || undefined,
      search: filters.search || undefined,
      ordering: filters.sort || undefined,
      page: filters.page,
      page_size: BILLS_PAGE_SIZE,
    }
  }, [filters])
  const update = useCallback(
    (changes: Partial<Filters>) =>
      changeParams(
        (next) => {
          const set = (key: string, value: string | number | undefined, fallback = '') =>
            value !== undefined && String(value) !== '' && String(value) !== fallback ? next.set(key, String(value)) : next.delete(key)
          if (changes.series !== undefined) set('type', changes.series)
          if (changes.preset !== undefined) set('when', changes.preset, 'month')
          if (changes.from !== undefined) set('from', changes.from)
          if (changes.to !== undefined) set('to', changes.to)
          if (changes.search !== undefined) set('q', changes.search)
          if (changes.sort !== undefined) set('sort', changes.sort)
          if (changes.page !== undefined) set('page', changes.page, '1')
          else next.delete('page')
        },
        { replace: changes.search !== undefined },
      ),
    [changeParams],
  )
  return { filters, query, update }
}

/**
 * Page 13: bill numbers (FRONTEND_PLAN.md §6.3, sales.view_history). This
 * financial year's counters (how many used, the last and the next number), and
 * the numbers used on chosen dates, for counter bills (CB), wholesale bills
 * (WS) and credit notes (CN), with how many and the first and last of each.
 */
export default function BillNumbersPage() {
  const { data, isPending, isError, error, refetch } = useSequences()
  return (
    <div className="mx-auto max-w-6xl space-y-8">
      <PageHeader title="Bill numbers" subtitle={data?.[0] ? `Financial year ${data[0].financial_year}` : 'This financial year'} />

      <section aria-labelledby="this-year" className="space-y-3">
        <h2 id="this-year" className="text-base font-semibold text-cocoa-900">
          This financial year
        </h2>
        {isPending ? (
          <Skeleton className="h-48 w-full" />
        ) : isError ? (
          <LoadError what="the bill numbers" error={error} onRetry={() => void refetch()} />
        ) : (
          <div className="overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8">
            <table className="w-full text-sm">
              <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
                <tr>
                  <th className="px-4 py-3 font-medium">Series</th>
                  <th className="px-4 py-3 text-right font-medium">Used this year</th>
                  <th className="px-4 py-3 font-medium">Last number</th>
                  <th className="px-4 py-3 font-medium">Next number</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-cocoa-900/8">
                {data.map((s) => (
                  <tr key={s.series}>
                    <td className="px-4 py-3">
                      <p className="flex items-center gap-2 font-medium text-cocoa-900">
                        <Hash aria-hidden className="size-4 text-gold-600" /> {SERIES_NAME[s.series]}
                      </p>
                      <p className="mt-0.5 text-xs text-cocoa-500">
                        {s.prefix} · {s.financial_year}
                      </p>
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-cocoa-900 tabular-nums">{s.used.toLocaleString('en-IN')}</td>
                    <td className="px-4 py-3 font-mono text-cocoa-800">{s.last_number ?? '–'}</td>
                    <td className="px-4 py-3 font-mono font-semibold text-cocoa-900">{s.next_number}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="flex items-start gap-2 text-sm text-cocoa-700">
          <Info aria-hidden className="mt-0.5 size-4 shrink-0 text-gold-600" />
          Numbers restart at 0000001 every 1 April and never have gaps: a discarded bill never takes a number.
        </p>
      </section>

      <NumbersUsed />
    </div>
  )
}

/** The numbers used on the chosen dates, filtered by type. */
function NumbersUsed() {
  const { filters, query, update } = useNumberFilters()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useNumbersUsed(query)
  const goToPage = useCallback((page: number) => update({ page }), [update])
  useBackToFirstPageIfGone(error, filters.page, goToPage)
  const when = filters.preset === 'custom' ? 'the chosen dates' : DATE_PRESET_LABEL[filters.preset].toLowerCase()

  return (
    <section aria-labelledby="numbers-used" className="space-y-4">
      <div>
        <h2 id="numbers-used" className="text-base font-semibold text-cocoa-900">
          Numbers used
        </h2>
        <p className="text-sm text-cocoa-600">Every bill and credit note number, by type and date.</p>
      </div>

      <div className="space-y-3">
        <div role="group" aria-label="Type" className="flex flex-wrap gap-2">
          {(['', ...SERIES] as (Series | '')[]).map((s) => (
            <button
              key={s || 'all'}
              type="button"
              aria-pressed={filters.series === s}
              onClick={() => update({ series: s })}
              className={`h-9 rounded-full px-3.5 text-sm font-medium ring-1 ring-inset ${filters.series === s ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
            >
              {s ? `${SERIES_NAME[s]} (${SERIES_PREFIX[s]})` : 'All'}
            </button>
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <SearchInput label="Search numbers" placeholder="Number or customer, e.g. WS260000001" value={filters.search} onChange={(search) => update({ search })} />
          <Select label="Sort by" hideLabel value={filters.sort} onChange={(e) => update({ sort: e.target.value })}>
            {SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                Sort: {s.label}
              </option>
            ))}
          </Select>
        </div>
        <DateRangeFilter preset={filters.preset} from={filters.from} to={filters.to} onChange={update} />
      </div>

      {isPending ? (
        <div className="space-y-2">
          <Skeleton className="h-20 w-full" />
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the numbers used" error={error} onRetry={() => void refetch()} />
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <ul className="grid gap-3 sm:grid-cols-3" aria-label={`Numbers used, ${when}`}>
            {data.summary.map((s) => (
              <li key={s.series} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
                <p className="text-sm font-medium text-cocoa-700">
                  {SERIES_NAME[s.series]} ({s.prefix})
                </p>
                <p className="mt-1 text-2xl font-semibold text-cocoa-900">{plural(s.documents, 'number')}</p>
                <p className="mt-0.5 font-mono text-xs text-cocoa-600">
                  {s.first_number ? (s.first_number === s.last_number ? s.first_number : `${s.first_number} → ${s.last_number}`) : `none ${when}`}
                </p>
              </li>
            ))}
          </ul>

          {data.results.length === 0 ? (
            <EmptyState icon={<ListOrdered />} title={`No numbers used ${when}`}>
              {filters.search ? 'Nothing matches the search.' : 'Pick other dates or another type.'}
            </EmptyState>
          ) : (
            <>
              <RegisterTable rows={data.results} />
              <RegisterCards rows={data.results} />
              <Pagination page={filters.page} pageSize={BILLS_PAGE_SIZE} count={data.count} onPage={goToPage} />
            </>
          )}
        </div>
      )}
    </section>
  )
}

/** Where a number leads: a bill's page or a credit note's page. */
function linkOf(row: RegisterRow): string {
  return row.series === 'CREDIT_NOTE' ? `/credit-notes/${row.credit_note}` : `/bills/${row.invoice}`
}

function TypeBadge({ series }: { series: Series }) {
  return series === 'CREDIT_NOTE' ? (
    <Badge tone="muted">Credit note</Badge>
  ) : series === 'WHOLESALE_BILL' ? (
    <Badge tone="gold">Wholesale</Badge>
  ) : (
    <Badge>Counter</Badge>
  )
}

/** "Cancelled by CN…" on a bill, "Cancels CB…" on a credit note. */
function Related({ row }: { row: RegisterRow }) {
  if (row.series === 'CREDIT_NOTE' && row.related_number) {
    return (
      <span className="text-cocoa-600">
        Cancels{' '}
        <Link to={`/bills/${row.invoice}`} className="font-mono text-cocoa-800 hover:underline">
          {row.related_number}
        </Link>
      </span>
    )
  }
  if (row.cancelled && row.related_number && row.credit_note) {
    return (
      <span className="text-cocoa-600">
        Cancelled by{' '}
        <Link to={`/credit-notes/${row.credit_note}`} className="font-mono text-cocoa-800 hover:underline">
          {row.related_number}
        </Link>
      </span>
    )
  }
  return null
}

function RegisterTable({ rows }: { rows: RegisterRow[] }) {
  return (
    <div className="hidden overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8 md:block">
      <table className="w-full text-sm">
        <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
          <tr>
            <th className="px-4 py-3 font-medium">Number</th>
            <th className="px-4 py-3 font-medium">Type</th>
            <th className="px-4 py-3 font-medium">Date and time</th>
            <th className="px-4 py-3 font-medium">Customer</th>
            <th className="px-4 py-3 text-right font-medium">Amount</th>
            <th className="px-4 py-3 font-medium">
              <span className="sr-only">Cancelled</span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-cocoa-900/8">
          {rows.map((row) => (
            <tr key={row.number} className={row.cancelled ? 'text-cocoa-500' : ''}>
              <td className="px-4 py-3">
                <Link to={linkOf(row)} className={`font-mono font-semibold hover:underline ${row.cancelled ? 'text-cocoa-500 line-through' : 'text-cocoa-900'}`}>
                  {row.number}
                </Link>
              </td>
              <td className="px-4 py-3">
                <TypeBadge series={row.series} />
              </td>
              <td className="px-4 py-3 whitespace-nowrap">{formatDateTime(row.created_at)}</td>
              <td className="max-w-[16rem] truncate px-4 py-3">{row.customer_name}</td>
              <td className="px-4 py-3 text-right font-semibold whitespace-nowrap text-cocoa-900">
                <Money value={row.amount} />
              </td>
              <td className="px-4 py-3 whitespace-nowrap">
                <Related row={row} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function RegisterCards({ rows }: { rows: RegisterRow[] }) {
  return (
    <ul className="space-y-2 md:hidden">
      {rows.map((row) => (
        <li key={row.number} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <Link to={linkOf(row)} className={`font-mono font-semibold hover:underline ${row.cancelled ? 'text-cocoa-500 line-through' : 'text-cocoa-900'}`}>
                {row.number}
              </Link>
              <p className="truncate text-sm text-cocoa-700">{row.customer_name}</p>
              <p className="text-xs text-cocoa-500">{formatDateTime(row.created_at)}</p>
            </div>
            <p className="shrink-0 font-semibold text-cocoa-900">
              <Money value={row.amount} />
            </p>
          </div>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
            <TypeBadge series={row.series} />
            <Related row={row} />
          </div>
        </li>
      ))}
    </ul>
  )
}
