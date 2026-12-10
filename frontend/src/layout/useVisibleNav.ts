import { useMemo } from 'react'

import { meets } from '../auth/permissions.ts'
import { useAuth } from '../auth/useAuth.ts'
import { ALL_NAV_ITEMS, BOTTOM_BAR_ORDER, NAV, type NavGroup, type NavItem } from './navigation.ts'

/** The menu groups and items the signed-in person may open (empty groups dropped). */
export function useVisibleNav(): { groups: NavGroup[]; bottomBar: NavItem[] } {
  const { permissions } = useAuth()
  return useMemo(() => {
    const groups = NAV.map((group) => ({
      ...group,
      items: group.items.filter((item) => meets(permissions, item.need)),
    })).filter((group) => group.items.length > 0)
    const bottomBar = BOTTOM_BAR_ORDER.map((to) => ALL_NAV_ITEMS.find((item) => item.to === to))
      .filter((item): item is NavItem => !!item && meets(permissions, item.need))
      .slice(0, 4)
    return { groups, bottomBar }
  }, [permissions])
}
