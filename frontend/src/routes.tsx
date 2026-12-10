import type { ComponentType } from 'react'
import { createBrowserRouter, type RouteObject } from 'react-router'

import { RequireAuth, RequirePermission } from './auth/RequireAuth.tsx'
import { NEEDS } from './auth/permissions.ts'
import { ALL_NAV_ITEMS } from './layout/navigation.ts'
import Splash from './pages/system/Splash.tsx'

/**
 * Every address in the app (FRONTEND_PLAN.md §5).
 *
 * Each page is its own download ("code splitting"): `lazy` loads a page's code
 * the first time someone opens it, so the login screen doesn't wait for the
 * charts library and the cashier's screens don't wait for the Owner's.
 * Only the guards, the menu list and the splash screen are in the first download.
 */
const page = (load: () => Promise<{ default: ComponentType }>) => async () => ({
  Component: (await load()).default,
})

const planned = (pageNo: number, title: string): RouteObject['lazy'] => async () => {
  const { default: PlannedPage } = await import('./pages/system/PlannedPage.tsx')
  return { Component: () => <PlannedPage page={pageNo} title={title} /> }
}

/** Pages that are not built yet, each behind its permission (same list as the menu). */
const plannedFromMenu: RouteObject[] = ALL_NAV_ITEMS.filter((item) => !item.built).map((item) => ({
  element: <RequirePermission need={item.need} />,
  children: [{ path: item.to, lazy: planned(item.page, item.label) }],
}))

/** Built pages that have their own menu item (the rest of the menu shows "planned"). */
const BUILT_PAGES: Record<string, () => Promise<{ default: ComponentType }>> = {
  '/products': () => import('./pages/catalog/ProductsPage.tsx'),
  '/categories': () => import('./pages/catalog/CategoriesPage.tsx'),
  '/units': () => import('./pages/catalog/UnitsPage.tsx'),
  '/customers': () => import('./pages/customers/CustomersPage.tsx'),
  '/billing': () => import('./pages/billing/BillingPage.tsx'),
  '/billing/held': () => import('./pages/billing/HeldBillsPage.tsx'),
  '/bills': () => import('./pages/billing/BillsPage.tsx'),
  '/credit-notes': () => import('./pages/billing/CreditNotesPage.tsx'),
  '/outstanding': () => import('./pages/billing/OutstandingPage.tsx'),
  '/bill-numbers': () => import('./pages/billing/BillNumbersPage.tsx'),
}

const builtFromMenu: RouteObject[] = ALL_NAV_ITEMS.filter((item) => item.built && BUILT_PAGES[item.to]).map((item) => ({
  element: <RequirePermission need={item.need} />,
  children: [{ path: item.to, lazy: page(BUILT_PAGES[item.to]) }],
}))

const CATALOG_VIEW = { all: ['catalog.view'] } as const
const CATALOG_MANAGE = { all: ['catalog.manage'] } as const

/** Product pages reached from the product list. */
const productPages: RouteObject[] = [
  {
    element: <RequirePermission need={CATALOG_VIEW} />,
    children: [{ path: '/products/:id', lazy: page(() => import('./pages/catalog/ProductDetailPage.tsx')) }],
  },
  {
    element: <RequirePermission need={CATALOG_MANAGE} />,
    children: [
      { path: '/products/new', lazy: page(() => import('./pages/catalog/ProductFormPage.tsx')) },
      { path: '/products/:id/edit', lazy: page(() => import('./pages/catalog/ProductFormPage.tsx')) },
      { path: '/products/bulk-price', lazy: planned(21, 'Change many prices') },
      { path: '/products/import', lazy: planned(22, 'Import products') },
    ],
  },
]

/** Adding and editing a customer (Owner, Manager). */
const customerPages: RouteObject[] = [
  {
    element: <RequirePermission need={{ all: ['customers.manage'] }} />,
    children: [
      { path: '/customers/new', lazy: page(() => import('./pages/customers/CustomerFormPage.tsx')) },
      { path: '/customers/:id/edit', lazy: page(() => import('./pages/customers/CustomerFormPage.tsx')) },
    ],
  },
]

/** Billing pages reached from the lists: a bill, a credit note, one customer's unpaid bills. */
const billingPages: RouteObject[] = [
  {
    element: <RequirePermission need={NEEDS.seeBills} />,
    children: [
      { path: '/bills/:id', lazy: page(() => import('./pages/billing/BillDetailPage.tsx')) },
      { path: '/credit-notes/:id', lazy: page(() => import('./pages/billing/CreditNoteDetailPage.tsx')) },
    ],
  },
  {
    element: <RequirePermission need={NEEDS.outstanding} />,
    children: [{ path: '/outstanding/:customerId', lazy: page(() => import('./pages/billing/CollectPaymentPage.tsx')) }],
  },
]

/** Planned pages reached from inside other pages, not from the menu. */
const plannedOther: RouteObject[] = [
  { path: '/profile', lazy: planned(3, 'My profile') },
  {
    element: <RequirePermission need={{ all: ['customers.view'] }} />,
    children: [{ path: '/customers/:id', lazy: planned(16, 'Customer details') }],
  },
  {
    element: <RequirePermission need={{ all: ['customers.manage'] }} />,
    children: [{ path: '/customers/import', lazy: planned(17, 'Import customers') }],
  },
]

export const router = createBrowserRouter([
  {
    // Shown while the first page's code downloads.
    HydrateFallback: Splash,
    children: [
      { path: '/login', lazy: page(() => import('./pages/auth/LoginPage.tsx')) },
      {
        element: <RequireAuth />,
        children: [
          { path: '/change-password', lazy: page(() => import('./pages/auth/PasswordChangeNeededPage.tsx')) },
          {
            lazy: page(() => import('./layout/AppShell.tsx')),
            children: [
              { index: true, lazy: page(() => import('./pages/home/HomePage.tsx')) },
              ...builtFromMenu,
              ...productPages,
              ...billingPages,
              ...customerPages,
              ...plannedFromMenu,
              ...plannedOther,
              { path: '*', lazy: page(() => import('./pages/system/NotFoundPage.tsx')) },
            ],
          },
        ],
      },
    ],
  },
])
