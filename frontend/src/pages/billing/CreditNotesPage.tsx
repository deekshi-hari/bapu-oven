import { useCallback, useMemo } from 'react'
import { FileMinus, Info } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { BILLS_PAGE_SIZE, useCreditNotes } from '../../api/billing.ts'
import type { CreditNoteListItem, CreditNoteQuery, PaymentStatus, RefundMode } from '../../api/billingTypes.ts'
import { usePermission } from '../../auth/useAuth.ts'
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
import { PAYMENT_MODE_LABEL } from '../../lib/billingFormat.ts'
import { DATE_PRESET_LABEL, DATE_PRESETS, presetRange, type DatePreset } from '../../lib/dateRanges.ts'
import { shopToday } from '../../lib/dates.ts'
import { formatDate, plural } from '../../lib/format.ts'
import { useBackToFirstPageIfGone } from '../../lib/usePageParam.ts'
import { useUrlParams } from '../../lib/useUrlParams.ts'

interface Filters {
  preset: DatePreset
  from: string
  to: string
  refund: RefundMode | ''
  was: PaymentStatus | ''
  search: string
  page: number
}

/** The filters, kept in the address. Default: this month. */
function useCreditNoteFilters() {
  const [params, changeParams] = useUrlParams()
  const filters = useMemo<Filters>(() => {
    const preset = params.get('when') as DatePreset | null
    return {
      preset: preset && DATE_PRESETS.includes(preset) ? preset : 'month',
      from: params.get('from') ?? '',
      to: params.get('to') ?? '',
      refund: (['CASH', 'UPI', 'NONE'].includes(params.get('refund') ?? '') ? params.get('refund') : '') as RefundMode | '',
      was: (['PAID', 'CREDIT'].includes(params.get('was') ?? '') ? params.get('was') : '') as PaymentStatus | '',
      search: params.get('q') ?? '',
      page: Math.max(1, Number(params.get('page')) || 1),
    }
  }, [params])
  const query = useMemo<CreditNoteQuery>(() => {
    const range = filters.preset === 'custom' ? { from: filters.from, to: filters.to } : presetRange(filters.preset, shopToday())
    return {
      date_from: range.from || undefined,
      date_to: range.to || undefined,
      refund_mode: filters.refund || undefined,
      invoice_was: filters.was || undefined,
      search: filters.search || undefined,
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
          if (changes.preset !== undefined) set('when', changes.preset, 'month')
          if (changes.from !== undefined) set('from', changes.from)
          if (changes.to !== undefined) set('to', changes.to)
          if (changes.refund !== undefined) set('refund', changes.refund)
          if (changes.was !== undefined) set('was', changes.was)
          if (changes.search !== undefined) set('q', changes.search)
          if (changes.page !== undefined) set('page', changes.page, '1')
          else next.delete('page')
        },
        { replace: changes.search !== undefined },
      ),
    [changeParams],
  )
  return { filters, query, update }
}

function Refund({ note }: { note: CreditNoteListItem }) {
  if (note.refund_mode === 'NONE') return <span className="text-cocoa-500">Nothing (was on credit)</span>
  return (
    <span>
      <Money value={note.refund_amount} /> by {PAYMENT_MODE_LABEL[note.refund_mode]}
    </span>
  )
}

/**
 * Page 9: Credit notes (FRONTEND_PLAN.md §6.3): cancelled bills and the money
 * given back (useful when counting the cash drawer). A cashier sees today's.
 */
export default function CreditNotesPage() {
  const { filters, query, update } = useCreditNoteFilters()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useCreditNotes(query)
  const goToPage = useCallback((page: number) => update({ page }), [update])
  useBackToFirstPageIfGone(error, filters.page, goToPage)
  const seesAll = usePermission('sales.view_history')
  const navigate = useNavigate()

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        title="Credit notes"
        subtitle={
          data
            ? `${plural(data.count, 'credit note')} · ${filters.preset === 'custom' ? 'chosen dates' : DATE_PRESET_LABEL[filters.preset].toLowerCase()}`
            : 'Cancelled bills and money given back'
        }
      />
      {!seesAll && (
        <p className="flex items-start gap-2 text-sm text-cocoa-700">
          <Info aria-hidden className="mt-0.5 size-4 shrink-0 text-gold-600" /> You see today’s credit notes.
        </p>
      )}

      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1.6fr)_repeat(2,minmax(0,1fr))]">
          <div className="sm:col-span-2 lg:col-span-1">
            <SearchInput label="Search credit notes" placeholder="Credit note, bill number or customer" value={filters.search} onChange={(search) => update({ search })} />
          </div>
          <Select label="Refund" hideLabel value={filters.refund} onChange={(e) => update({ refund: e.target.value as Filters['refund'] })}>
            <option value="">Any refund</option>
            <option value="CASH">Given back in cash</option>
            <option value="UPI">Given back by UPI</option>
            <option value="NONE">Nothing given back</option>
          </Select>
          <Select label="The bill was" hideLabel value={filters.was} onChange={(e) => update({ was: e.target.value as Filters['was'] })}>
            <option value="">Paid or on credit</option>
            <option value="PAID">Was paid</option>
            <option value="CREDIT">Was on credit</option>
          </Select>
        </div>
        <DateRangeFilter preset={filters.preset} from={filters.from} to={filters.to} onChange={update} />
      </div>

      {isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the credit notes" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<FileMinus />} title="No credit notes for these dates">
          A credit note is made when a bill is cancelled.
        </EmptyState>
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <div className="hidden overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8 md:block">
            <table className="w-full text-sm">
              <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
                <tr>
                  <th className="px-4 py-3 font-medium">Credit note</th>
                  <th className="px-4 py-3 font-medium">Cancelled bill</th>
                  <th className="px-4 py-3 text-right font-medium">Amount</th>
                  <th className="px-4 py-3 font-medium">Given back</th>
                  <th className="px-4 py-3 font-medium">Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-cocoa-900/8">
                {data.results.map((note) => (
                  <tr key={note.id} onClick={() => navigate(`/credit-notes/${note.id}`)} className="clickable hover:bg-cream-50">
                    <td className="px-4 py-3">
                      <Link to={`/credit-notes/${note.id}`} onClick={(e) => e.stopPropagation()} className="font-mono font-semibold text-cocoa-900 hover:underline">
                        {note.number}
                      </Link>
                      <p className="mt-0.5 text-xs text-cocoa-500">
                        {formatDate(note.note_date)} · {note.created_by ?? ''}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <Link to={`/bills/${note.invoice}`} onClick={(e) => e.stopPropagation()} className="font-mono text-cocoa-800 hover:underline">
                        {note.invoice_number}
                      </Link>
                      <p className="mt-0.5 text-xs text-cocoa-600">{note.customer_name}</p>
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <p className="font-semibold text-cocoa-900">
                        <Money value={note.amount} />
                      </p>
                      <p className="mt-0.5">{note.invoice_was === 'PAID' ? <Badge tone="success">Was paid</Badge> : <Badge tone="warning">Was on credit</Badge>}</p>
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <Refund note={note} />
                    </td>
                    <td className="max-w-[16rem] px-4 py-3 text-cocoa-700">
                      <span className="line-clamp-2">{note.reason}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="space-y-2 md:hidden">
            {data.results.map((note) => (
              <li key={note.id}>
                <Link to={`/credit-notes/${note.id}`} className="block rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
                  <span className="flex items-start justify-between gap-3">
                    <span className="min-w-0">
                      <span className="block font-mono font-semibold text-cocoa-900">{note.number}</span>
                      <span className="block text-sm text-cocoa-700">
                        {note.invoice_number} · {note.customer_name}
                      </span>
                      <span className="block text-xs text-cocoa-500">{formatDate(note.note_date)}</span>
                    </span>
                    <span className="shrink-0 font-semibold text-cocoa-900">
                      <Money value={note.amount} />
                    </span>
                  </span>
                  <span className="mt-2 block text-sm text-cocoa-700">
                    <Refund note={note} />
                  </span>
                  <span className="mt-1 block truncate text-sm text-cocoa-600">{note.reason}</span>
                </Link>
              </li>
            ))}
          </ul>
          <Pagination page={filters.page} pageSize={BILLS_PAGE_SIZE} count={data.count} onPage={goToPage} />
        </div>
      )}
    </div>
  )
}
