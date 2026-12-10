import type { ReactNode } from 'react'

import type { PermissionCode, Requirement } from './permissions.ts'
import { usePermission } from './useAuth.ts'

/** Shows its children only to people with the permission: <Can need="payments.record">…</Can>. */
export default function Can({
  need,
  children,
  otherwise = null,
}: {
  need: PermissionCode | Requirement
  children: ReactNode
  otherwise?: ReactNode
}) {
  return usePermission(need) ? children : otherwise
}
