import { useState } from 'react'
import { Outlet, useMatch } from 'react-router'

import BottomNav from './BottomNav.tsx'
import MobileMenu from './MobileMenu.tsx'
import Sidebar from './Sidebar.tsx'
import TopBar from './TopBar.tsx'

/**
 * The frame around every signed-in page (FRONTEND_PLAN.md §4): sidebar on the
 * shop PC, a drawer menu and bottom bar on phones, the top bar everywhere.
 * Pages render into <Outlet />; none of them receive props from here.
 *
 * The billing screen needs the whole width: there the sidebar folds away and
 * the menu opens from the top bar's menu button (as on phones).
 */
export default function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const billing = useMatch('/billing') !== null
  return (
    // overflow-x-clip: the page itself never scrolls sideways (wide tables scroll
    // inside their own box), so nothing can slide under the sidebar.
    <div className={`min-h-dvh overflow-x-clip bg-cream-50 ${billing ? '' : 'lg:pl-64'}`}>
      {/* z-40: the sidebar always stays above the page and the top bar. */}
      {!billing && (
        <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 lg:block">
          <Sidebar />
        </aside>
      )}
      <MobileMenu open={menuOpen} onClose={() => setMenuOpen(false)} everywhere={billing} />
      <div className="flex min-h-dvh min-w-0 flex-col">
        <TopBar onOpenMenu={() => setMenuOpen(true)} menuButtonEverywhere={billing} />
        <main className={billing ? 'min-w-0 flex-1' : 'min-w-0 flex-1 px-4 pt-6 pb-28 sm:px-6 lg:px-8 lg:pb-10'}>
          <Outlet />
        </main>
      </div>
      <BottomNav />
    </div>
  )
}
