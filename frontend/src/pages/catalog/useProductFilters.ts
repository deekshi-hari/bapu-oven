import { useCallback, useMemo } from 'react'

import { useUrlParams } from '../../lib/useUrlParams.ts'

import { CATALOG_PAGE_SIZE } from '../../api/catalog.ts'
import type { ProductQuery } from '../../api/catalogTypes.ts'

export const PAGE_SIZE = CATALOG_PAGE_SIZE.products

/** The product list's filters, as people choose them on the page. */
export interface ProductFilters {
  search: string
  category: string // category id, or '' for all
  sold: '' | 'counter' | 'wholesale'
  /** '' = everything, 'packs' = fixed-weight packs, or a unit id ("3" = products sold in that unit). */
  kind: string
  status: 'active' | 'inactive' | 'all'
  ordering: string
  page: number
}

/**
 * The filters live in the page address (/products?category=2&status=all …),
 * so a filtered list survives the back button, a reload and a bookmark
 * (FRONTEND_PLAN.md §2.5). Returns the filters, the matching API query and a
 * function to change some of them (any change but the page goes back to page 1).
 */
export function useProductFilters() {
  const [params, changeParams] = useUrlParams()

  const filters = useMemo<ProductFilters>(
    () => ({
      search: params.get('q') ?? '',
      category: params.get('category') ?? '',
      sold: (params.get('sold') as ProductFilters['sold']) ?? '',
      kind: params.get('kind') ?? '',
      status: (params.get('status') as ProductFilters['status']) ?? 'active',
      ordering: params.get('sort') ?? 'name',
      page: Math.max(1, Number(params.get('page')) || 1),
    }),
    [params],
  )

  const query = useMemo<ProductQuery>(() => {
    const q: ProductQuery = { ordering: filters.ordering, page: filters.page, page_size: PAGE_SIZE }
    if (filters.search) q.search = filters.search
    if (filters.category) q.category = Number(filters.category)
    if (filters.sold === 'counter') q.sold_retail = true
    if (filters.sold === 'wholesale') q.sold_wholesale = true
    if (filters.kind === 'packs') q.is_pack = true
    else if (filters.kind) q.unit = Number(filters.kind)
    if (filters.status !== 'all') q.is_active = filters.status === 'active'
    return q
  }, [filters])

  const update = useCallback(
    (changes: Partial<ProductFilters>) => {
      changeParams(
        (next) => {
          const set = (key: string, value: string, fallback = '') =>
            value && value !== fallback ? next.set(key, value) : next.delete(key)
          if (changes.search !== undefined) set('q', changes.search)
          if (changes.category !== undefined) set('category', changes.category)
          if (changes.sold !== undefined) set('sold', changes.sold)
          if (changes.kind !== undefined) set('kind', changes.kind)
          if (changes.status !== undefined) set('status', changes.status, 'active')
          if (changes.ordering !== undefined) set('sort', changes.ordering, 'name')
          if (changes.page !== undefined) set('page', String(changes.page), '1')
          else next.delete('page')
        },
        { replace: changes.search !== undefined }, // typing shouldn't fill the back button's history
      )
    },
    [changeParams],
  )

  const filtered = Boolean(filters.search || filters.category || filters.sold || filters.kind || filters.status !== 'active')

  return { filters, query, update, filtered }
}
