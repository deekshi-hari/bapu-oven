/**
 * Catalogue data as the backend sends it (apps/catalog/serializers.py):
 * snake_case, money and weights as text ("15.00", "0.500").
 */

export interface Unit {
  id: number
  code: string
  name: string
  symbol: string
  allow_decimal: boolean
  decimal_places: number
  is_active: boolean
  /** Products (active or not) using the unit; its decimal rules are locked when > 0. */
  product_count: number
  created_at: string
  updated_at: string
}

export interface UnitInput {
  code?: string // only when creating; fixed afterwards
  name: string
  symbol: string
  allow_decimal: boolean
  decimal_places: number
}

export interface Category {
  id: number
  name: string
  sort_order: number
  is_active: boolean
  product_count: number
  active_product_count: number
  created_at: string
  updated_at: string
}

export interface ProductListItem {
  id: number
  code: string
  name: string
  category: number
  category_name: string
  unit: number
  unit_code: string
  retail_price: string | null
  wholesale_price: string | null
  sold_retail: boolean
  sold_wholesale: boolean
  is_pack: boolean
  pack_of: number | null
  pack_weight: string | null
  is_active: boolean
}

export interface UnitBrief {
  id: number
  code: string
  symbol: string
  allow_decimal: boolean
  decimal_places: number
}

export interface PackBrief {
  id: number
  code: string
  name: string
  pack_weight: string
  retail_price: string | null
  wholesale_price: string | null
  is_active: boolean
}

export interface ProductDetail extends ProductListItem {
  unit_detail: UnitBrief
  pack_of_name: string | null
  packs: PackBrief[]
  is_manufactured: boolean
  track_stock: boolean
  description: string
  created_at: string
  updated_at: string
}

export interface ProductInput {
  name: string
  category: number
  unit: number
  retail_price: string | null
  wholesale_price: string | null
  sold_retail: boolean
  sold_wholesale: boolean
  pack_of: number | null
  pack_weight: string | null
  is_manufactured: boolean
  track_stock: boolean
  description: string
}

/** A soft warning in a successful reply (never blocks anything). */
export interface ServerWarning {
  code: string
  message: string
  details: Record<string, unknown>
}

export type WithWarnings<T> = T & { warnings: ServerWarning[] }

/** GET catalog/products/ query (FRONTEND_PLAN.md page 18). */
export interface ProductQuery {
  search?: string
  category?: number
  unit?: number
  unit_code?: string
  is_active?: boolean
  sold_retail?: boolean
  sold_wholesale?: boolean
  is_pack?: boolean
  pack_of?: number
  /** name, code, category__name, retail_price, wholesale_price (prefix - for descending). */
  ordering?: string
  page?: number
  page_size?: number
}
