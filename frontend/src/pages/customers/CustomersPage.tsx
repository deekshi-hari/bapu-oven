import { useCallback, useState } from 'react'
import { Menu, MenuButton, MenuItem, MenuItems } from '@headlessui/react'
import { ChevronDown, Download, FileDown, MapPin, Pencil, Phone, Upload, UserPlus, Users } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { CUSTOMERS_PAGE_SIZE, useCustomers, useDownloadCustomerTemplate, useExportCustomers } from '../../api/customers.ts'
import type { CreditStatus, CustomerListItem } from '../../api/customerTypes.ts'
import Can from '../../auth/Can.tsx'
import { usePermission } from '../../auth/useAuth.ts'
import CreditStatusBadge from '../../components/customers/CreditStatusBadge.tsx'
import { CREDIT_STATUS_INFO } from '../../components/customers/creditStatus.ts'
import Badge from '../../components/ui/Badge.tsx'
import ButtonLink from '../../components/ui/ButtonLink.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import IconButton from '../../components/ui/IconButton.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Money from '../../components/ui/Money.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Pagination from '../../components/ui/Pagination.tsx'
import SearchInput from '../../components/ui/SearchInput.tsx'
import Select from '../../components/ui/Select.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { errorMessage } from '../../lib/errors.ts'
import { plural } from '../../lib/format.ts'
import { useBackToFirstPageIfGone } from '../../lib/usePageParam.ts'
import CustomerMapDialog from './CustomerMapDialog.tsx'
import { useCustomerFilters, type CustomerFilters } from './useCustomerFilters.ts'

const QUICK_FILTERS: (CreditStatus | '')[] = ['', 'OVERDUE', 'ON_HOLD', 'OVER_LIMIT', 'NEAR_LIMIT', 'CASH_CUSTOMER', 'OK']

const SORTS = [
  { value: 'name', label: 'Name (A–Z)' },
  { value: '-outstanding_balance', label: 'Owes the most' },
  { value: '-credit_limit', label: 'Highest credit limit' },
  { value: 'code', label: 'Code' },
  { value: '-created_at', label: 'Newest first' },
]

/** "9845012345" → "98450 12345" (easier to read out). */
function formatPhone(phone: string): string {
  return phone.length === 10 ? `${phone.slice(0, 5)} ${phone.slice(5)}` : phone
}

/**
 * Page 14: Customers (FRONTEND_PLAN.md §6.4): the wholesale customers (the
 * walk-in customer is left out). Everyone with `customers.view` (Owner, Manager,
 * Cashier) can look; adding and importing need `customers.manage`.
 */
export default function CustomersPage() {
  const { filters, query, update, filtered } = useCustomerFilters()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useCustomers(query)
  const goToPage = useCallback((page: number) => update({ page }), [update])
  useBackToFirstPageIfGone(error, filters.page, goToPage)
  const [onMap, setOnMap] = useState<CustomerListItem | null>(null)

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        title="Customers"
        subtitle={data ? `${plural(data.count, 'wholesale customer')}${filtered ? ' match' : ''}` : 'Wholesale customers'}
        actions={<HeaderActions />}
      />

      <div className="space-y-3">
        <QuickFilters current={filters.credit} onChange={(credit) => update({ credit })} />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,2fr)_repeat(2,minmax(0,1fr))]">
          <div className="sm:col-span-2 lg:col-span-1">
          <SearchInput
            label="Search customers"
            placeholder="Search by name, phone, code or contact"
            value={filters.search}
            onChange={(search) => update({ search })}
          />
          </div>
          <Select label="Sort by" hideLabel value={filters.ordering} onChange={(e) => update({ ordering: e.target.value })}>
            {SORTS.map((s) => (
              <option key={s.value} value={s.value}>
                Sort: {s.label}
              </option>
            ))}
          </Select>
          <Select
            label="Status"
            hideLabel
            value={filters.status}
            onChange={(e) => update({ status: e.target.value as CustomerFilters['status'] })}
          >
            <option value="active">Active customers</option>
            <option value="inactive">Deactivated</option>
            <option value="all">Active and deactivated</option>
          </Select>
        </div>
      </div>

      {isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-16 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the customers" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<Users />} title={filtered ? 'No customers match' : 'No wholesale customers yet'}>
          {filtered ? (
            <button
              type="button"
              className="font-medium text-gold-600 hover:underline"
              onClick={() => update({ search: '', credit: '', status: 'active' })}
            >
              Clear the filters
            </button>
          ) : (
            'Add the first one, or import your list from Excel.'
          )}
        </EmptyState>
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <CustomerTable customers={data.results} onMap={setOnMap} />
          <CustomerCards customers={data.results} onMap={setOnMap} />
          <Pagination page={filters.page} pageSize={CUSTOMERS_PAGE_SIZE} count={data.count} onPage={goToPage} />
        </div>
      )}

      {onMap && <CustomerMapDialog customer={onMap} onClose={() => setOnMap(null)} />}
    </div>
  )
}

function HeaderActions() {
  const toast = useToast()
  const { query } = useCustomerFilters()
  const download = useExportCustomers()
  const template = useDownloadCustomerTemplate()
  const item = 'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-cocoa-800 data-focus:bg-cream-100'
  const { page: _page, page_size: _size, ...listFilters } = query
  const done = (what: string) => ({
    onSuccess: (filename: string) => toast.show({ title: `${what} downloaded`, message: filename }),
    onError: (e: unknown) => toast.show({ tone: 'info', title: `Couldn't download the ${what.toLowerCase()}`, message: errorMessage(e) }),
  })

  return (
    <>
      <Menu>
        <MenuButton className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none">
          More <ChevronDown aria-hidden className="size-4" />
        </MenuButton>
        <MenuItems anchor="bottom end" className="z-40 mt-2 w-64 rounded-xl bg-white p-1.5 shadow-lg ring-1 ring-cocoa-900/10 focus:outline-none">
          <Can need="customers.manage">
            <MenuItem>
              <Link to="/customers/import" className={item}>
                <Upload aria-hidden className="size-4 text-cocoa-500" /> Import from Excel (CSV)
              </Link>
            </MenuItem>
            <MenuItem>
              <button type="button" className={item} onClick={() => template.mutate(undefined, done('Import template'))}>
                <FileDown aria-hidden className="size-4 text-cocoa-500" /> Download import template
              </button>
            </MenuItem>
          </Can>
          <MenuItem>
            <button type="button" className={item} onClick={() => download.mutate(listFilters, done('Customer list'))}>
              <Download aria-hidden className="size-4 text-cocoa-500" /> Export this list (CSV)
            </button>
          </MenuItem>
        </MenuItems>
      </Menu>
      <Can need="customers.manage">
        <ButtonLink to="/customers/new" variant="primary" icon={<UserPlus aria-hidden />}>
          Add customer
        </ButtonLink>
      </Can>
    </>
  )
}

/** One-click filters by credit status. */
function QuickFilters({ current, onChange }: { current: CreditStatus | ''; onChange: (credit: CreditStatus | '') => void }) {
  return (
    <div role="group" aria-label="Filter by credit" className="flex flex-wrap gap-2">
      {QUICK_FILTERS.map((status) => {
        const active = current === status
        return (
          <button
            key={status || 'all'}
            type="button"
            aria-pressed={active}
            onClick={() => onChange(status)}
            title={status ? CREDIT_STATUS_INFO[status].meaning : undefined}
            className={`h-9 rounded-full px-3.5 text-sm font-medium ring-1 ring-inset transition-colors ${active ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
          >
            {status ? CREDIT_STATUS_INFO[status].label : 'All'}
          </button>
        )
      })}
    </div>
  )
}

/** "of ₹5,000.00 limit" / "pays cash". */
function LimitLine({ customer }: { customer: CustomerListItem }) {
  if (Number(customer.credit_limit) === 0) return <span>no credit limit</span>
  return (
    <span>
      of <Money value={customer.credit_limit} /> limit
    </span>
  )
}

function PhoneLink({ phone }: { phone: string }) {
  if (!phone) return <span className="text-cocoa-500">–</span>
  return (
    <a
      href={`tel:+91${phone}`}
      onClick={(e) => e.stopPropagation()}
      className="inline-flex items-center gap-1.5 whitespace-nowrap text-cocoa-800 hover:text-cocoa-900 hover:underline"
    >
      <Phone aria-hidden className="size-3.5 text-cocoa-500" /> {formatPhone(phone)}
    </a>
  )
}

/** A small "Edit" link for people who may change customers. */
function EditLink({ customer }: { customer: CustomerListItem }) {
  return (
    <Link
      to={`/customers/${customer.id}/edit`}
      onClick={(e) => e.stopPropagation()}
      aria-label={`Edit ${customer.name}`}
      title="Edit"
      className="inline-grid size-9 place-items-center rounded-lg text-cocoa-600 hover:bg-cream-100 hover:text-cocoa-900 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
    >
      <Pencil aria-hidden className="size-4" />
    </Link>
  )
}

function CustomerTable({ customers, onMap }: { customers: CustomerListItem[]; onMap: (c: CustomerListItem) => void }) {
  const navigate = useNavigate()
  const canEdit = usePermission('customers.manage')
  return (
    <div className="hidden overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8 md:block">
      <table className="w-full text-sm">
        <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
          <tr>
            <th className="px-4 py-3 font-medium">Customer</th>
            <th className="px-4 py-3 font-medium">Phone</th>
            <th className="px-4 py-3 font-medium">Address</th>
            <th className="px-4 py-3 text-right font-medium">Owes</th>
            <th className="px-4 py-3 font-medium">Credit</th>
            {canEdit && (
              <th className="w-12 px-2 py-3">
                <span className="sr-only">Edit</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-cocoa-900/8">
          {customers.map((c) => (
            <tr key={c.id} onClick={() => navigate(`/customers/${c.id}`)} className={`clickable hover:bg-cream-50 ${c.is_active ? '' : 'text-cocoa-500'}`}>
              <td className="px-4 py-3">
                <Link to={`/customers/${c.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-cocoa-900 hover:underline">
                  {c.name}
                </Link>
                <div className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-cocoa-500">
                  {c.code}
                  {c.contact_person && ` · ${c.contact_person}`}
                  {!c.is_active && <Badge tone="muted">Deactivated</Badge>}
                </div>
              </td>
              <td className="px-4 py-3">
                <PhoneLink phone={c.phone} />
              </td>
              <td className="max-w-[18rem] px-4 py-3">
                <div className="flex items-center gap-1">
                  <span className="truncate" title={c.address}>
                    {c.address}
                  </span>
                  {c.latitude && (
                    <span onClick={(e) => e.stopPropagation()}>
                      <IconButton label={`${c.name} on the map`} onClick={() => onMap(c)}>
                        <MapPin />
                      </IconButton>
                    </span>
                  )}
                </div>
              </td>
              <td className="px-4 py-3 text-right whitespace-nowrap">
                <p className={`font-semibold ${Number(c.outstanding_balance) > 0 ? 'text-cocoa-900' : 'text-cocoa-500'}`}>
                  <Money value={c.outstanding_balance} />
                </p>
                <p className="text-xs text-cocoa-500">
                  <LimitLine customer={c} />
                </p>
              </td>
              <td className="px-4 py-3">
                <CreditStatusBadge status={c.credit_status} />
              </td>
              {canEdit && (
                <td className="px-2 py-3">
                  <EditLink customer={c} />
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Phones: one card per customer, with call and map buttons (FRONTEND_PLAN.md page 14, "on the road"). */
function CustomerCards({ customers, onMap }: { customers: CustomerListItem[]; onMap: (c: CustomerListItem) => void }) {
  const canEdit = usePermission('customers.manage')
  return (
    <ul className="space-y-3 md:hidden">
      {customers.map((c) => (
        <li key={c.id} className="rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <Link to={`/customers/${c.id}`} className={`font-medium hover:underline ${c.is_active ? 'text-cocoa-900' : 'text-cocoa-500'}`}>
                {c.name}
              </Link>
              <p className="mt-0.5 text-xs text-cocoa-500">
                {c.code}
                {c.contact_person && ` · ${c.contact_person}`}
              </p>
            </div>
            <CreditStatusBadge status={c.credit_status} />
          </div>
          <p className="mt-2 truncate text-sm text-cocoa-700">{c.address}</p>
          <div className="mt-3 flex items-end justify-between gap-3">
            <div>
              <p className="font-semibold text-cocoa-900">
                <Money value={c.outstanding_balance} />
              </p>
              <p className="text-xs text-cocoa-500">
                <LimitLine customer={c} />
              </p>
            </div>
            <div className="flex gap-2">
              {canEdit && (
                <Link
                  to={`/customers/${c.id}/edit`}
                  aria-label={`Edit ${c.name}`}
                  className="grid size-11 place-items-center rounded-xl bg-cream-100 text-cocoa-900 ring-1 ring-cocoa-900/10"
                >
                  <Pencil aria-hidden className="size-5" />
                </Link>
              )}
              {c.phone && (
                <a
                  href={`tel:+91${c.phone}`}
                  aria-label={`Call ${c.name}`}
                  className="grid size-11 place-items-center rounded-xl bg-cream-100 text-cocoa-900 ring-1 ring-cocoa-900/10"
                >
                  <Phone aria-hidden className="size-5" />
                </a>
              )}
              {c.latitude && (
                <button
                  type="button"
                  onClick={() => onMap(c)}
                  aria-label={`${c.name} on the map`}
                  className="grid size-11 place-items-center rounded-xl bg-cream-100 text-cocoa-900 ring-1 ring-cocoa-900/10"
                >
                  <MapPin aria-hidden className="size-5" />
                </button>
              )}
            </div>
          </div>
        </li>
      ))}
    </ul>
  )
}
