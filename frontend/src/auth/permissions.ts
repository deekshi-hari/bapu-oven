/**
 * Permission codes and role defaults, mirrored from the backend
 * (backend/apps/accounts/permissions_catalog.py). The server always has the
 * final word: these are used to show or hide menus, pages and buttons.
 */
export const PERMISSION_CODES = [
  'users.manage',
  'roles.manage',
  'audit.view',
  'settings.manage',
  'sales.counter_bill',
  'sales.wholesale_invoice',
  'sales.view_history',
  'sales.cancel_invoice',
  'sales.override_price',
  'sales.discount_above_limit',
  'payments.record',
  'payments.void',
  'catalog.view',
  'catalog.manage',
  'customers.view',
  'customers.manage',
  'suppliers.manage',
  'inventory.view',
  'inventory.purchase',
  'inventory.adjust',
  'recipes.view',
  'recipes.manage',
  'production.record',
  'costs.view',
  'reports.today',
  'reports.sales',
  'reports.profit',
  'expenses.manage',
] as const

export type PermissionCode = (typeof PERMISSION_CODES)[number]
export type Role = 'OWNER' | 'MANAGER' | 'CASHIER' | 'EMPLOYEE'

export const ROLE_LABELS: Record<Role, string> = {
  OWNER: 'Owner',
  MANAGER: 'Manager',
  CASHIER: 'Cashier',
  EMPLOYEE: 'Employee',
}

/** The backend's default permissions per role (the Owner always has all of them). */
export const ROLE_DEFAULTS: Record<Role, readonly PermissionCode[]> = {
  OWNER: PERMISSION_CODES,
  MANAGER: [
    'sales.counter_bill',
    'sales.wholesale_invoice',
    'sales.view_history',
    'sales.cancel_invoice',
    'sales.override_price',
    'sales.discount_above_limit',
    'payments.record',
    'payments.void',
    'catalog.view',
    'catalog.manage',
    'customers.view',
    'customers.manage',
    'suppliers.manage',
    'inventory.view',
    'inventory.purchase',
    'inventory.adjust',
    'recipes.view',
    'recipes.manage',
    'production.record',
    'reports.today',
    'reports.sales',
  ],
  CASHIER: [
    'sales.counter_bill',
    'sales.wholesale_invoice',
    'payments.record',
    'payments.void',
    'catalog.view',
    'customers.view',
    'reports.today',
  ],
  EMPLOYEE: ['catalog.view', 'inventory.view', 'recipes.view', 'production.record'],
}

/**
 * What a menu item, page or card needs:
 *   { all: [...] } every listed code · { any: [...] } at least one · {} anyone signed in.
 */
export interface Requirement {
  all?: readonly PermissionCode[]
  any?: readonly PermissionCode[]
}

export function meets(granted: ReadonlySet<string>, need: Requirement = {}): boolean {
  const allOk = (need.all ?? []).every((code) => granted.has(code))
  const anyOk = !need.any?.length || need.any.some((code) => granted.has(code))
  return allOk && anyOk
}

/** Shared requirements (same rules as the backend's permission tables). */
export const NEEDS = {
  billing: { any: ['sales.counter_bill', 'sales.wholesale_invoice'] },
  seeBills: {
    any: ['sales.counter_bill', 'sales.wholesale_invoice', 'payments.record', 'sales.view_history'],
  },
  outstanding: { any: ['payments.record', 'sales.view_history'] },
} satisfies Record<string, Requirement>
