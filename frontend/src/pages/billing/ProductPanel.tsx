import { useMemo, useState, type Ref } from 'react'
import { Package, Scale, Search, X } from 'lucide-react'

import { useScreenProducts } from '../../api/billing.ts'
import type { ScreenProduct } from '../../api/billingTypes.ts'
import Can from '../../auth/Can.tsx'
import ButtonLink from '../../components/ui/ButtonLink.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { formatPackWeight } from '../../lib/catalogFormat.ts'
import { formatMoney } from '../../lib/format.ts'

/**
 * The product side of the billing screen: search (F2), the category tabs in
 * the shop's order, and the product grid with this bill's prices (counter or
 * wholesale). Packs come right after their weighed product (the server sorts them).
 */
export default function ProductPanel({
  channel,
  onPick,
  searchRef,
}: {
  channel: 'retail' | 'wholesale'
  onPick: (product: ScreenProduct) => void
  searchRef: Ref<HTMLInputElement>
}) {
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useScreenProducts(channel)
  const [categoryId, setCategoryId] = useState<number | null>(null)
  const [query, setQuery] = useState('')
  const [highlight, setHighlight] = useState(0)

  const categories = useMemo(() => data?.categories ?? [], [data])
  const current = categories.find((c) => c.id === categoryId) ?? categories[0]
  const needle = query.trim().toLowerCase()
  const searching = needle.length > 0
  const found = useMemo(() => {
    const words = needle.split(/\s+/).filter(Boolean)
    if (!words.length) return []
    return categories.flatMap((c) => c.products).filter((p) => words.every((w) => `${p.name} ${p.code}`.toLowerCase().includes(w)))
  }, [categories, needle])
  const shown = searching ? found : (current?.products ?? [])
  const active = Math.min(highlight, Math.max(0, shown.length - 1))

  function pick(product: ScreenProduct) {
    onPick(product)
    if (searching) {
      setQuery('')
      setHighlight(0)
    }
  }

  return (
    <section aria-label="Products" className="flex min-h-0 flex-col gap-3">
      <div className="relative">
        <label htmlFor="product-search" className="sr-only">
          Search products
        </label>
        <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-cocoa-500" />
        <input
          ref={searchRef}
          id="product-search"
          type="search"
          value={query}
          autoComplete="off"
          placeholder="Search by name or code (F2)"
          onChange={(e) => {
            setQuery(e.target.value)
            setHighlight(0)
          }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
              e.preventDefault()
              const step = e.key === 'ArrowDown' ? 1 : -1
              setHighlight((h) => (shown.length ? (Math.min(h, shown.length - 1) + step + shown.length) % shown.length : 0))
            } else if (e.key === 'Enter' && shown[active]) {
              e.preventDefault()
              pick(shown[active])
            } else if (e.key === 'Escape' && query) {
              e.preventDefault()
              setQuery('')
            }
          }}
          aria-controls="product-grid"
          aria-activedescendant={searching && shown[active] ? `product-${shown[active].id}` : undefined}
          className="h-12 w-full rounded-xl bg-white pr-10 pl-11 text-base text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset placeholder:text-cocoa-500/70 hover:ring-cocoa-900/35 focus:ring-2 focus:ring-gold-500 focus:outline-none [&::-webkit-search-cancel-button]:hidden"
        />
        {query && (
          <button
            type="button"
            onClick={() => setQuery('')}
            aria-label="Clear search"
            className="absolute top-1/2 right-2 -translate-y-1/2 rounded-lg p-1.5 text-cocoa-500 hover:bg-cream-200 hover:text-cocoa-900"
          >
            <X aria-hidden className="size-4" />
          </button>
        )}
      </div>

      {!searching && categories.length > 0 && (
        <div role="tablist" aria-label="Categories" className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
          {categories.map((c) => {
            const selected = c.id === current?.id
            return (
              <button
                key={c.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setCategoryId(c.id)}
                className={`h-10 shrink-0 rounded-xl px-4 text-sm font-semibold whitespace-nowrap ring-1 ring-inset transition-colors ${selected ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
              >
                {c.name}
              </button>
            )
          })}
        </div>
      )}
      {searching && (
        <p className="text-sm text-cocoa-600" aria-live="polite">
          {found.length ? `${found.length} found · ↑ ↓ then Enter to add` : `Nothing matches “${query.trim()}”.`}
        </p>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto pb-2">
        {isPending ? (
          <div className="grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-2.5">
            {Array.from({ length: 12 }, (_, i) => (
              <Skeleton key={i} className="h-[5.5rem]" />
            ))}
          </div>
        ) : isError ? (
          <LoadError what="the products" error={error} onRetry={() => void refetch()} />
        ) : categories.length === 0 ? (
          <EmptyState icon={<Package />} title={`No products for ${channel === 'retail' ? 'the counter' : 'wholesale'} yet`}>
            <Can need="catalog.manage" otherwise="Ask the Owner or a Manager to add products.">
              <ButtonLink to="/products/new" variant="primary" className="mt-3">
                Add products
              </ButtonLink>
            </Can>
          </EmptyState>
        ) : (
          <ul
            id="product-grid"
            aria-label={searching ? 'Search results' : current?.name}
            className={`grid grid-cols-[repeat(auto-fill,minmax(8.5rem,1fr))] gap-2.5 transition-opacity ${isPlaceholderData ? 'opacity-50' : ''}`}
          >
            {shown.map((p, i) => (
              <li key={p.id}>
                <ProductTile product={p} highlighted={searching && i === active} onPick={() => pick(p)} />
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  )
}

function ProductTile({ product, highlighted, onPick }: { product: ScreenProduct; highlighted: boolean; onPick: () => void }) {
  const weighed = product.unit.allow_decimal
  return (
    <button
      type="button"
      id={`product-${product.id}`}
      onClick={onPick}
      className={`flex h-[5.5rem] w-full flex-col justify-between rounded-xl bg-white p-3 text-left shadow-sm ring-1 transition ring-inset hover:bg-cream-100 active:scale-[0.98] focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none ${highlighted ? 'ring-2 ring-gold-500' : 'ring-cocoa-900/10'}`}
    >
      <span className="line-clamp-2 text-sm leading-snug font-semibold text-cocoa-900">{product.name}</span>
      <span className="flex items-end justify-between gap-1">
        <span className="text-sm font-medium text-cocoa-800 tabular-nums">
          {formatMoney(product.price)}
          {weighed && <span className="text-xs font-normal text-cocoa-600"> /{product.unit.symbol}</span>}
        </span>
        {weighed ? (
          <Scale aria-label="Weighed" className="size-4 shrink-0 text-gold-600" />
        ) : product.is_pack ? (
          <span className="rounded bg-cream-200 px-1 text-[10px] font-semibold text-cocoa-700">{formatPackWeight(product.pack_weight)}</span>
        ) : null}
      </span>
    </button>
  )
}
