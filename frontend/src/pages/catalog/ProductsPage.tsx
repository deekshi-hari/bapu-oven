import { useCallback } from 'react'
import { Menu, MenuButton, MenuItem, MenuItems } from '@headlessui/react'
import { ArrowDown, ArrowUp, ChevronDown, Download, Package, Percent, Plus, Upload } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { useAllCategories, useAllUnits, useExportProducts, useProducts, useUnitLookup } from '../../api/catalog.ts'
import type { ProductListItem, ProductQuery } from '../../api/catalogTypes.ts'
import Can from '../../auth/Can.tsx'
import Badge from '../../components/ui/Badge.tsx'
import ButtonLink from '../../components/ui/ButtonLink.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Pagination from '../../components/ui/Pagination.tsx'
import SearchInput from '../../components/ui/SearchInput.tsx'
import Select from '../../components/ui/Select.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatPackWeight, formatUnitPrice, soldByLabel } from '../../lib/catalogFormat.ts'
import { errorMessage } from '../../lib/errors.ts'
import { plural } from '../../lib/format.ts'
import { useBackToFirstPageIfGone } from '../../lib/usePageParam.ts'
import { PAGE_SIZE, useProductFilters, type ProductFilters } from './useProductFilters.ts'

/**
 * Page 18: Products (FRONTEND_PLAN.md §6.5): the shop's price list with both
 * prices. Everyone can look (`catalog.view`); adding, bulk price changes and
 * imports need `catalog.manage` (Owner, Manager).
 */
export default function ProductsPage() {
  const { filters, query, update, filtered } = useProductFilters()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useProducts(query)
  const goToPage = useCallback((page: number) => update({ page }), [update])
  useBackToFirstPageIfGone(error, filters.page, goToPage)

  return (
    <div className="mx-auto max-w-7xl space-y-6">
      <PageHeader
        title="Products"
        subtitle={data ? `${plural(data.count, 'product')}${filtered ? ' match' : ''}` : 'The price list'}
        actions={<HeaderActions />}
      />
      <FilterBar filters={filters} onChange={update} />

      {isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-14 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the products" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<Package />} title={filtered ? 'No products match' : 'No products yet'}>
          {filtered ? (
            <button
              type="button"
              className="font-medium text-gold-600 hover:underline"
              onClick={() => update({ search: '', category: '', sold: '', kind: '', status: 'active' })}
            >
              Clear the filters
            </button>
          ) : (
            'Add the first product, or import your list from Excel.'
          )}
        </EmptyState>
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <ProductTable products={data.results} ordering={filters.ordering} onSort={(ordering) => update({ ordering })} />
          <ProductCards products={data.results} />
          <Pagination page={filters.page} pageSize={PAGE_SIZE} count={data.count} onPage={(page) => update({ page })} />
        </div>
      )}
    </div>
  )
}

function HeaderActions() {
  const toast = useToast()
  const { query } = useProductFilters()
  const download = useExportProducts()
  const exportCsv = (what: string, exportQuery: ProductQuery) =>
    download.mutate(exportQuery, {
      onSuccess: (filename) => toast.show({ title: `${what} downloaded`, message: filename }),
      onError: (e) => toast.show({ tone: 'error', title: `Couldn't download the ${what.toLowerCase()}`, message: errorMessage(e) }),
    })
  // The list's filters and sorting, without the page: the file has every matching product.
  const { page: _page, page_size: _size, ...listFilters } = query
  const item = 'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-cocoa-800 data-focus:bg-cream-100'

  return (
    <>
      <Menu>
        <MenuButton className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none">
          More <ChevronDown aria-hidden className="size-4" />
        </MenuButton>
        <MenuItems
          anchor="bottom end"
          className="z-40 mt-2 w-64 rounded-xl bg-white p-1.5 shadow-lg ring-1 ring-cocoa-900/10 focus:outline-none"
        >
          <Can need="catalog.manage">
            <MenuItem>
              <Link to="/products/bulk-price" className={item}>
                <Percent aria-hidden className="size-4 text-cocoa-500" /> Change many prices
              </Link>
            </MenuItem>
            <MenuItem>
              <Link to="/products/import" className={item}>
                <Upload aria-hidden className="size-4 text-cocoa-500" /> Import from Excel (CSV)
              </Link>
            </MenuItem>
          </Can>
          <MenuItem>
            <button type="button" className={item} onClick={() => exportCsv('Product list', listFilters)}>
              <Download aria-hidden className="size-4 text-cocoa-500" /> Export this list (CSV)
            </button>
          </MenuItem>
          <MenuItem>
            <button
              type="button"
              className={item}
              onClick={() => exportCsv('Wholesale rate card', { sold_wholesale: true, is_active: true, ordering: 'category__name' })}
            >
              <Download aria-hidden className="size-4 text-cocoa-500" /> Wholesale rate card (CSV)
            </button>
          </MenuItem>
        </MenuItems>
      </Menu>
      <Can need="catalog.manage">
        <ButtonLink to="/products/new" variant="primary" icon={<Plus aria-hidden />}>
          Add product
        </ButtonLink>
      </Can>
    </>
  )
}

function FilterBar({ filters, onChange }: { filters: ProductFilters; onChange: (changes: Partial<ProductFilters>) => void }) {
  const { data: categories } = useAllCategories()
  const { data: units } = useAllUnits()
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 2xl:grid-cols-[minmax(0,1.6fr)_repeat(4,minmax(0,1fr))]">
      <div className="sm:col-span-2 lg:col-span-4 2xl:col-span-1">
        <SearchInput
        label="Search products"
        placeholder="Search by name or code"
          value={filters.search}
          onChange={(search) => onChange({ search })}
        />
      </div>
      <Select label="Category" hideLabel value={filters.category} onChange={(e) => onChange({ category: e.target.value })}>
        <option value="">All categories</option>
        {categories?.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
            {c.is_active ? '' : ' (deactivated)'}
          </option>
        ))}
      </Select>
      <Select label="Sold to" hideLabel value={filters.sold} onChange={(e) => onChange({ sold: e.target.value as ProductFilters['sold'] })}>
        <option value="">Counter &amp; wholesale</option>
        <option value="counter">Sold at the counter</option>
        <option value="wholesale">Sold to wholesale</option>
      </Select>
      <Select label="Unit" hideLabel value={filters.kind} onChange={(e) => onChange({ kind: e.target.value })}>
        <option value="">All units</option>
        {units?.map((u) => (
          <option key={u.id} value={u.id}>
            {soldByLabel(u)}
          </option>
        ))}
        <option value="packs">Fixed-weight packs</option>
      </Select>
      <Select label="Status" hideLabel value={filters.status} onChange={(e) => onChange({ status: e.target.value as ProductFilters['status'] })}>
        <option value="active">On sale</option>
        <option value="inactive">Deactivated</option>
        <option value="all">On sale and deactivated</option>
      </Select>
    </div>
  )
}

/** The kind of product, in words: "500 g pack", "By weight" … */
function KindBadge({ product }: { product: ProductListItem }) {
  if (product.is_pack) return <Badge tone="gold">{formatPackWeight(product.pack_weight)} pack</Badge>
  return null
}

function SortHeader({
  label,
  field,
  ordering,
  onSort,
  align = 'left',
}: {
  label: string
  field: string
  ordering: string
  onSort: (ordering: string) => void
  align?: 'left' | 'right'
}) {
  const active = ordering.replace(/^-/, '') === field
  const descending = ordering.startsWith('-')
  return (
    <th className={`px-4 py-3 font-medium ${align === 'right' ? 'text-right' : 'text-left'}`} aria-sort={active ? (descending ? 'descending' : 'ascending') : 'none'}>
      <button
        type="button"
        onClick={() => onSort(active && !descending ? `-${field}` : field)}
        className={`inline-flex items-center gap-1 rounded hover:text-cocoa-900 ${active ? 'text-cocoa-900' : ''}`}
      >
        {label}
        {active && (descending ? <ArrowDown aria-hidden className="size-3.5" /> : <ArrowUp aria-hidden className="size-3.5" />)}
      </button>
    </th>
  )
}

function ProductTable({
  products,
  ordering,
  onSort,
}: {
  products: ProductListItem[]
  ordering: string
  onSort: (ordering: string) => void
}) {
  const navigate = useNavigate()
  const units = useUnitLookup()
  return (
    <div className="hidden overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8 md:block">
      <table className="w-full text-sm">
        <thead className="border-b border-cocoa-900/10 bg-cream-50 text-cocoa-600">
          <tr>
            <SortHeader label="Product" field="name" ordering={ordering} onSort={onSort} />
            <SortHeader label="Category" field="category__name" ordering={ordering} onSort={onSort} />
            <th className="px-4 py-3 text-left font-medium">Sold by</th>
            <SortHeader label="Counter price" field="retail_price" ordering={ordering} onSort={onSort} align="right" />
            <SortHeader label="Wholesale price" field="wholesale_price" ordering={ordering} onSort={onSort} align="right" />
            <th className="px-4 py-3 text-left font-medium">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-cocoa-900/8">
          {products.map((p) => {
            const unit = units.get(p.unit)
            const symbol = unit?.symbol ?? p.unit_code.toLowerCase()
            return (
              <tr
                key={p.id}
                onClick={() => navigate(`/products/${p.id}`)}
                className={`clickable hover:bg-cream-50 ${p.is_active ? '' : 'text-cocoa-500'}`}
              >
                <td className="px-4 py-3">
                  <Link to={`/products/${p.id}`} onClick={(e) => e.stopPropagation()} className="font-medium text-cocoa-900 hover:underline">
                    {p.name}
                  </Link>
                  <div className="mt-0.5 flex items-center gap-2 text-xs text-cocoa-500">
                    {p.code} <KindBadge product={p} />
                  </div>
                </td>
                <td className="px-4 py-3">{p.category_name}</td>
                <td className="px-4 py-3 whitespace-nowrap">{soldByLabel(unit)}</td>
                <PriceCell price={p.retail_price} sold={p.sold_retail} symbol={symbol} />
                <PriceCell price={p.wholesale_price} sold={p.sold_wholesale} symbol={symbol} />
                <td className="px-4 py-3">
                  {p.is_active ? <Badge tone="success">On sale</Badge> : <Badge tone="muted">Deactivated</Badge>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function PriceCell({ price, sold, symbol }: { price: string | null; sold: boolean; symbol: string }) {
  return (
    <td className={`px-4 py-3 text-right whitespace-nowrap tabular-nums ${sold ? 'text-cocoa-900' : 'text-cocoa-500 italic'}`}>
      {formatUnitPrice(price, sold, symbol)}
    </td>
  )
}

/** Phones: one card per product. */
function ProductCards({ products }: { products: ProductListItem[] }) {
  const units = useUnitLookup()
  return (
    <ul className="space-y-3 md:hidden">
      {products.map((p) => {
        const symbol = units.get(p.unit)?.symbol ?? p.unit_code.toLowerCase()
        return (
          <li key={p.id}>
            <Link to={`/products/${p.id}`} className="block rounded-2xl bg-white p-4 shadow-sm ring-1 ring-cocoa-900/8">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className={`font-medium ${p.is_active ? 'text-cocoa-900' : 'text-cocoa-500'}`}>{p.name}</p>
                  <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-cocoa-500">
                    {p.code} · {p.category_name} <KindBadge product={p} />
                  </p>
                </div>
                {!p.is_active && <Badge tone="muted">Deactivated</Badge>}
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-2 text-sm">
                <div>
                  <dt className="text-xs text-cocoa-500">Counter</dt>
                  <dd className="tabular-nums">{formatUnitPrice(p.retail_price, p.sold_retail, symbol)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-cocoa-500">Wholesale</dt>
                  <dd className="tabular-nums">{formatUnitPrice(p.wholesale_price, p.sold_wholesale, symbol)}</dd>
                </div>
              </dl>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}
