/**
 * The catalogue calls to the backend (apps/catalog/views.py, FRONTEND_PLAN.md
 * pages 18–24). The hooks in catalog.ts use these; pages never call them directly.
 */
import type {
  Category,
  ProductDetail,
  ProductInput,
  ProductListItem,
  ProductQuery,
  Unit,
  UnitInput,
  WithWarnings,
} from './catalogTypes.ts'
import { apiDownload, apiFetch, type Page } from './client.ts'

/** Everything the catalogue pages need from the server. */
/** ?page= and ?page_size= for the catalogue lists. */
export interface PageQuery {
  page?: number
  page_size?: number
}

export interface CatalogApi {
  /** One page of units (5 per page by default). */
  listUnits(query: PageQuery, signal?: AbortSignal): Promise<Page<Unit>>
  /** Every unit, for drop-downs. */
  listAllUnits(signal?: AbortSignal): Promise<Unit[]>
  createUnit(input: UnitInput): Promise<Unit>
  updateUnit(id: number, changes: Partial<UnitInput>): Promise<Unit>
  setUnitActive(id: number, active: boolean): Promise<Unit>

  /** One page of categories in tab order (10 per page by default). */
  listCategories(query: PageQuery, signal?: AbortSignal): Promise<Page<Category>>
  /** Every category in tab order, for drop-downs and reordering. */
  listAllCategories(signal?: AbortSignal): Promise<Category[]>
  createCategory(name: string): Promise<Category>
  updateCategory(id: number, changes: { name?: string }): Promise<Category>
  setCategoryActive(id: number, active: boolean): Promise<Category>
  reorderCategories(ids: number[]): Promise<Category[]>

  listProducts(query: ProductQuery, signal?: AbortSignal): Promise<Page<ProductListItem>>
  getProduct(id: number, signal?: AbortSignal): Promise<ProductDetail>
  createProduct(input: ProductInput): Promise<WithWarnings<ProductDetail>>
  updateProduct(id: number, changes: Partial<ProductInput>): Promise<WithWarnings<ProductDetail>>
  setProductActive(id: number, active: boolean): Promise<WithWarnings<ProductDetail>>
  /** Download products as CSV (the list filters apply); returns the file name. */
  exportProducts(query: ProductQuery): Promise<string>
}

/** Drop-downs need every unit / category: one page of up to 200 (the server's maximum). */
const ALL = { page_size: 200 }

export const serverCatalogApi: CatalogApi = {
  listUnits: (query, signal) => apiFetch('/catalog/units/', { params: { ...query }, signal }),
  listAllUnits: (signal) => apiFetch<Page<Unit>>('/catalog/units/', { params: ALL, signal }).then((p) => p.results),
  createUnit: (input) => apiFetch('/catalog/units/', { method: 'POST', body: input }),
  updateUnit: (id, changes) => apiFetch(`/catalog/units/${id}/`, { method: 'PATCH', body: changes }),
  setUnitActive: (id, active) =>
    apiFetch(`/catalog/units/${id}/${active ? 'activate' : 'deactivate'}/`, { method: 'POST' }),

  listCategories: (query, signal) => apiFetch('/catalog/categories/', { params: { ...query }, signal }),
  listAllCategories: (signal) =>
    apiFetch<Page<Category>>('/catalog/categories/', { params: ALL, signal }).then((p) => p.results),
  createCategory: (name) => apiFetch('/catalog/categories/', { method: 'POST', body: { name } }),
  updateCategory: (id, changes) => apiFetch(`/catalog/categories/${id}/`, { method: 'PATCH', body: changes }),
  setCategoryActive: (id, active) =>
    apiFetch(`/catalog/categories/${id}/${active ? 'activate' : 'deactivate'}/`, { method: 'POST' }),
  reorderCategories: (ids) => apiFetch('/catalog/categories/reorder/', { method: 'POST', body: { ids } }),

  listProducts: (query, signal) =>
    apiFetch('/catalog/products/', { params: { ...query }, signal }),
  getProduct: (id, signal) => apiFetch(`/catalog/products/${id}/`, { signal }),
  createProduct: (input) => apiFetch('/catalog/products/', { method: 'POST', body: input }),
  updateProduct: (id, changes) => apiFetch(`/catalog/products/${id}/`, { method: 'PATCH', body: changes }),
  setProductActive: (id, active) =>
    apiFetch(`/catalog/products/${id}/${active ? 'activate' : 'deactivate'}/`, { method: 'POST' }),
  exportProducts: (query) => apiDownload('/catalog/products/export/', { params: { ...query } }),
}
