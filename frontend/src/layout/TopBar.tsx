import { CirclePause, Menu as MenuIcon, Wifi, WifiOff } from 'lucide-react'
import { Link } from 'react-router'

import { useHeldCarts } from '../api/dashboard.ts'
import Can from '../auth/Can.tsx'
import { NEEDS } from '../auth/permissions.ts'
import { SHOP } from '../config/shop.ts'
import { formatLongDate } from '../lib/format.ts'
import { useNow } from '../lib/useNow.ts'
import { useOnlineStatus } from '../lib/useOnlineStatus.ts'
import UserMenu from './UserMenu.tsx'

/** Shop date, connection, held bills and the user menu. */
export default function TopBar({
  onOpenMenu,
  menuButtonEverywhere = false,
}: {
  onOpenMenu: () => void
  /** Show the menu button on wide screens too (the billing screen, where the sidebar folds away). */
  menuButtonEverywhere?: boolean
}) {
  const now = useNow()
  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-cocoa-900/8 bg-cream-50/90 px-4 backdrop-blur sm:px-6 lg:px-8">
      <button
        type="button"
        onClick={onOpenMenu}
        aria-label="Open menu"
        className={`-ml-1 rounded-lg p-2 text-cocoa-800 hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none ${menuButtonEverywhere ? '' : 'lg:hidden'}`}
      >
        <MenuIcon aria-hidden className="size-6" />
      </button>
      <p className={`font-display text-lg font-bold text-cocoa-900 ${menuButtonEverywhere ? '' : 'lg:hidden'}`}>{SHOP.name}</p>
      <p className="hidden text-sm font-medium text-cocoa-700 lg:block">{formatLongDate(now)}</p>

      <div className="ml-auto flex items-center gap-2 sm:gap-3">
        <ConnectionStatus />
        <Can need={NEEDS.billing}>
          <HeldBillsButton />
        </Can>
        <UserMenu />
      </div>
    </header>
  )
}

function ConnectionStatus() {
  const online = useOnlineStatus()
  return (
    <span
      className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium md:inline-flex ${online ? 'bg-green-50 text-paid' : 'bg-red-50 text-overdue'}`}
    >
      {online ? <Wifi aria-hidden className="size-3.5" /> : <WifiOff aria-hidden className="size-3.5" />}
      {online ? 'Connected' : 'Offline'}
    </span>
  )
}

/** Reads the same cached data as the Home page's held-bills card: one request for both. */
function HeldBillsButton() {
  const { data } = useHeldCarts()
  const count = data?.length
  return (
    <Link
      to="/billing/held"
      className="inline-flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-medium text-cocoa-800 ring-1 ring-cocoa-900/15 hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
    >
      <CirclePause aria-hidden className="size-4 text-gold-600" />
      <span className="hidden sm:inline">Held bills</span>
      {count !== undefined && (
        <span
          aria-label={`${count} held`}
          className={`grid min-w-5 place-items-center rounded-full px-1.5 text-xs font-semibold ${count ? 'bg-ember-500 text-white' : 'bg-cream-200 text-cocoa-700'}`}
        >
          {count}
        </span>
      )}
    </Link>
  )
}
