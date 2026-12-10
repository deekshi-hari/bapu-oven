/**
 * The app's menu (FRONTEND_PLAN.md §4): ONE list used by the sidebar, the phone
 * menu, the phone bottom bar and the route table (routes.tsx), so they can't
 * drift apart. Each item says which permission it needs and which plan page it is.
 */
import {
  CirclePause,
  FileMinus,
  FileText,
  HandCoins,
  Hash,
  House,
  Layers,
  Package,
  ReceiptText,
  Ruler,
  ScrollText,
  ShieldCheck,
  UserCog,
  Users,
  type LucideIcon,
} from 'lucide-react'

import { NEEDS, type Requirement } from '../auth/permissions.ts'

export interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  need: Requirement
  /** The page number in FRONTEND_PLAN.md §5 (shown on pages not built yet). */
  page: number
  /** Built already? Others show a "planned" page for now. */
  built?: boolean
}

export interface NavGroup {
  label?: string
  items: NavItem[]
}

export const NAV: NavGroup[] = [
  { items: [{ to: '/', label: 'Home', icon: House, need: {}, page: 4, built: true }] },
  {
    label: 'Billing',
    items: [
      { to: '/billing', label: 'New bill', icon: ReceiptText, need: NEEDS.billing, page: 5, built: true },
      { to: '/billing/held', label: 'Held bills', icon: CirclePause, need: NEEDS.billing, page: 6, built: true },
      { to: '/bills', label: 'Bills', icon: FileText, need: NEEDS.seeBills, page: 7, built: true },
      { to: '/credit-notes', label: 'Credit notes', icon: FileMinus, need: NEEDS.seeBills, page: 9, built: true },
      { to: '/outstanding', label: 'Outstanding', icon: HandCoins, need: NEEDS.outstanding, page: 11, built: true },
      { to: '/bill-numbers', label: 'Bill numbers', icon: Hash, need: { all: ['sales.view_history'] }, page: 13, built: true },
    ],
  },
  {
    label: 'Customers',
    items: [{ to: '/customers', label: 'Customers', icon: Users, need: { all: ['customers.view'] }, page: 14, built: true }],
  },
  {
    label: 'Products',
    items: [
      { to: '/products', label: 'Products', icon: Package, need: { all: ['catalog.view'] }, page: 18, built: true },
      { to: '/categories', label: 'Categories', icon: Layers, need: { all: ['catalog.view'] }, page: 23, built: true },
      { to: '/units', label: 'Units', icon: Ruler, need: { all: ['catalog.view'] }, page: 24, built: true },
    ],
  },
  {
    label: 'Administration',
    items: [
      { to: '/staff', label: 'Staff', icon: UserCog, need: { all: ['users.manage'] }, page: 25 },
      { to: '/roles', label: 'Roles & permissions', icon: ShieldCheck, need: { all: ['roles.manage'] }, page: 28 },
      { to: '/audit-log', label: 'Audit log', icon: ScrollText, need: { all: ['audit.view'] }, page: 29 },
    ],
  },
]

export const ALL_NAV_ITEMS: NavItem[] = NAV.flatMap((group) => group.items)

/** Phone bottom bar: the first 4 of these the person may open (FRONTEND_PLAN.md §4). */
export const BOTTOM_BAR_ORDER = ['/', '/billing', '/outstanding', '/customers', '/bills', '/products']
