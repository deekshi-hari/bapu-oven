import { NavLink } from 'react-router'

import { useVisibleNav } from './useVisibleNav.ts'

/** Phones: the 4 most-used pages for the person's role, always at the bottom. */
export default function BottomNav() {
  const { bottomBar } = useVisibleNav()
  if (bottomBar.length < 2) return null
  return (
    <nav
      aria-label="Quick menu"
      className="fixed inset-x-0 bottom-0 z-30 border-t border-cocoa-900/10 bg-cream-50/95 pb-[env(safe-area-inset-bottom)] backdrop-blur lg:hidden"
    >
      <ul className="mx-auto flex max-w-md">
        {bottomBar.map(({ to, label, icon: Icon }) => (
          <li key={to} className="flex-1">
            <NavLink
              to={to}
              end={to === '/' || to === '/billing'}
              className={({ isActive }) =>
                `flex flex-col items-center gap-1 py-2.5 text-[11px] font-medium ${isActive ? 'text-cocoa-900' : 'text-cocoa-500'}`
              }
            >
              {({ isActive }) => (
                <>
                  <Icon aria-hidden className={`size-5 ${isActive ? 'text-gold-600' : ''}`} />
                  {label}
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  )
}
