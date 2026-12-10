import { HandCoins, Plus } from 'lucide-react'
import { Link } from 'react-router'

import Can from '../../auth/Can.tsx'
import { NEEDS } from '../../auth/permissions.ts'
import { useAuth, usePermission } from '../../auth/useAuth.ts'
import { formatLongDate, greeting } from '../../lib/format.ts'
import { useNow } from '../../lib/useNow.ts'

/** "Good morning, Lakshmi", today's date, and the most common actions. */
export default function HomeHeader() {
  const { user } = useAuth()
  const seesFigures = usePermission({ any: ['reports.today', 'payments.record', 'sales.view_history'] })
  const now = useNow()
  const firstName = user?.fullName.split(/\s+/)[0] ?? ''
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <p className="text-sm font-medium text-gold-600 lg:hidden">{formatLongDate(now)}</p>
        <h1 className="font-display text-3xl font-bold text-cocoa-900 sm:text-4xl">
          {greeting(now)}, {firstName}
        </h1>
        <p className="mt-1 text-cocoa-700">
          {seesFigures ? 'Here’s how the shop is doing today.' : 'What would you like to do today?'}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Can need={NEEDS.outstanding}>
          <Link
            to="/outstanding"
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
          >
            <HandCoins aria-hidden className="size-5 text-gold-600" /> Collect payment
          </Link>
        </Can>
        <Can need={NEEDS.billing}>
          <Link
            to="/billing"
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 shadow-sm hover:bg-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none"
          >
            <Plus aria-hidden className="size-5" /> New bill
          </Link>
        </Can>
      </div>
    </div>
  )
}
