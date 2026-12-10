/**
 * Catalogue data hooks: units, categories and products (FRONTEND_PLAN.md pages
 * 18–24). Components call these; they never call the API themselves.
 *
 * They talk to the backend (apps/catalog) through catalogApi.ts.
 */
import { useMemo } from 'react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { serverCatalogApi as api } from './catalogApi.ts'
import type { Category, ProductInput, ProductQuery, Unit, UnitInput } from './catalogTypes.ts'
import type { Page } from './client.ts'

/** Rows per page on the catalogue pages (the backend's defaults are the same). */
export const CATALOG_PAGE_SIZE = { products: 15, categories: 10, units: 5 } as const

export const catalogKeys = {
  all: ['catalog'] as const,
  unitPage: (page: number) => ['catalog', 'units', 'page', page] as const,
  allUnits: ['catalog', 'units', 'all'] as const,
  categoryPages: ['catalog', 'categories', 'page'] as const,
  categoryPage: (page: number) => ['catalog', 'categories', 'page', page] as const,
  allCategories: ['catalog', 'categories', 'all'] as const,
  productLists: ['catalog', 'products', 'list'] as const,
  productList: (query: ProductQuery) => ['catalog', 'products', 'list', query] as const,
  product: (id: number) => ['catalog', 'products', 'detail', id] as const,
}

// --- reading ---------------------------------------------------------------------
/** One page of units (Units page). */
export function useUnitPage(page: number) {
  return useQuery({
    queryKey: catalogKeys.unitPage(page),
    queryFn: ({ signal }) => api.listUnits({ page, page_size: CATALOG_PAGE_SIZE.units }, signal),
    placeholderData: keepPreviousData,
  })
}

/** Every unit (drop-downs). */
export function useAllUnits() {
  return useQuery({ queryKey: catalogKeys.allUnits, queryFn: ({ signal }) => api.listAllUnits(signal) })
}

/**
 * Every unit by id (name, symbol, sold by weight or not), for showing products.
 * Units are created by the shop (e.g. G for grams), so nothing may assume only
 * PCS and KG exist.
 */
export function useUnitLookup(): Map<number, Unit> {
  const { data } = useAllUnits()
  return useMemo(() => new Map((data ?? []).map((u) => [u.id, u])), [data])
}

/** One page of categories in tab order (Categories page). */
export function useCategoryPage(page: number) {
  return useQuery({
    queryKey: catalogKeys.categoryPage(page),
    queryFn: ({ signal }) => api.listCategories({ page, page_size: CATALOG_PAGE_SIZE.categories }, signal),
    placeholderData: keepPreviousData,
  })
}

/** Every category in tab order (drop-downs, and working out a new order). */
export function useAllCategories() {
  return useQuery({ queryKey: catalogKeys.allCategories, queryFn: ({ signal }) => api.listAllCategories(signal) })
}

/**
 * One page of products. The previous page stays on screen while the next one
 * loads. Always re-checked when the page is opened or the window comes back
 * into focus (staleTime 0), so a product added in another tab or by someone
 * else shows straight away.
 */
export function useProducts(query: ProductQuery) {
  return useQuery({
    queryKey: catalogKeys.productList(query),
    queryFn: ({ signal }) => api.listProducts(query, signal),
    placeholderData: keepPreviousData,
    staleTime: 0,
  })
}

export function useProduct(id: number) {
  return useQuery({
    queryKey: catalogKeys.product(id),
    queryFn: ({ signal }) => api.getProduct(id, signal),
    enabled: Number.isFinite(id),
  })
}

// --- changing --------------------------------------------------------------------
/**
 * After any catalogue change, refresh all catalogue data: counts move between
 * lists (a product's category changes the category's count, a new pack shows
 * on its weighed product …). The catalogue is small, so this is cheap.
 */
function useRefreshCatalog() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: catalogKeys.all })
}

export function useSaveUnit() {
  const refresh = useRefreshCatalog()
  return useMutation({
    mutationFn: ({ id, input }: { id?: number; input: UnitInput }) =>
      id === undefined ? api.createUnit(input) : api.updateUnit(id, input),
    onSuccess: refresh,
  })
}

export function useSetUnitActive() {
  const refresh = useRefreshCatalog()
  return useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => api.setUnitActive(id, active),
    onSuccess: refresh,
  })
}

export function useSaveCategory() {
  const refresh = useRefreshCatalog()
  return useMutation({
    mutationFn: ({ id, name }: { id?: number; name: string }) =>
      id === undefined ? api.createCategory(name) : api.updateCategory(id, { name }),
    onSuccess: refresh,
  })
}

export function useSetCategoryActive() {
  const refresh = useRefreshCatalog()
  return useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => api.setCategoryActive(id, active),
    onSuccess: refresh,
  })
}

/**
 * Save a new tab order (`ids` = every category, in the new order). The pages on
 * screen show the new order at once, and go back to the old one if saving fails.
 */
export function useReorderCategories() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (ids: number[]) => api.reorderCategories(ids),
    onMutate: async (ids) => {
      await queryClient.cancelQueries({ queryKey: ['catalog', 'categories'] })
      const all = queryClient.getQueryData<Category[]>(catalogKeys.allCategories)
      const before = queryClient.getQueriesData<Page<Category>>({ queryKey: catalogKeys.categoryPages })
      if (all) {
        const byId = new Map(all.map((c) => [c.id, c]))
        const reordered = ids.map((id) => byId.get(id)).filter((c) => c !== undefined)
        const size = CATALOG_PAGE_SIZE.categories
        for (const [key, page] of before) {
          if (!page) continue
          const pageNo = Number(key[3])
          queryClient.setQueryData(key, { ...page, results: reordered.slice((pageNo - 1) * size, pageNo * size) })
        }
      }
      return { before }
    },
    onError: (_error, _ids, context) => {
      for (const [key, page] of context?.before ?? []) queryClient.setQueryData(key, page)
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: catalogKeys.all }),
  })
}

export function useSaveProduct() {
  const refresh = useRefreshCatalog()
  return useMutation({
    mutationFn: ({ id, input }: { id?: number; input: ProductInput }) =>
      id === undefined ? api.createProduct(input) : api.updateProduct(id, input),
    onSuccess: refresh,
  })
}

/** Download products as CSV (a file the browser saves). */
export function useExportProducts() {
  return useMutation({ mutationFn: (query: ProductQuery) => api.exportProducts(query) })
}

export function useSetProductActive() {
  const refresh = useRefreshCatalog()
  return useMutation({
    mutationFn: ({ id, active }: { id: number; active: boolean }) => api.setProductActive(id, active),
    onSuccess: refresh,
  })
}
