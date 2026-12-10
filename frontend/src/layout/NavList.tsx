import { NavLink } from 'react-router'

import { useVisibleNav } from './useVisibleNav.ts'

/**
 * The menu, grouped, showing only what the signed-in person may open.
 * Used by the desktop sidebar and the phone drawer. `onNavigate` lets the
 * drawer close itself after a click.
 */
export default function NavList({ onNavigate }: { onNavigate?: () => void }) {
  const { groups } = useVisibleNav()
  return (
    <nav aria-label="Main menu" className="space-y-4">
      {groups.map((group, index) => (
        <div key={group.label ?? index}>
          {group.label && (
            <p className="mb-1 px-3 text-[11px] font-semibold tracking-[0.18em] text-gold-300/80 uppercase">
              {group.label}
            </p>
          )}
          <ul className="space-y-0.5">
            {group.items.map(({ to, label, icon: Icon }) => (
              <li key={to}>
                <NavLink
                  to={to}
                  // Sub-pages keep their menu item lit (/products/7 → Products), except
                  // where a sub-page has its own item (/billing/held → Held bills).
                  end={to === '/' || to === '/billing'}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    'group relative flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ' +
                    'focus-visible:ring-2 focus-visible:ring-gold-400 focus-visible:outline-none ' +
                    (isActive
                      ? 'bg-cream-50/12 text-cream-50'
                      : 'text-cream-100/75 hover:bg-cream-50/6 hover:text-cream-50')
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <span aria-hidden className="absolute inset-y-2 left-0 w-1 rounded-full bg-gold-400" />
                      )}
                      <Icon aria-hidden className={`size-5 ${isActive ? 'text-gold-300' : 'text-cream-100/60 group-hover:text-cream-100'}`} />
                      {label}
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}
