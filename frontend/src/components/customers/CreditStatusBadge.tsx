import type { CreditStatus } from '../../api/customerTypes.ts'
import Badge from '../ui/Badge.tsx'
import { CREDIT_STATUS_INFO } from './creditStatus.ts'

/** A customer's credit status in words and colour; hover explains it. */
export default function CreditStatusBadge({ status }: { status: CreditStatus | null }) {
  if (!status) return null
  const info = CREDIT_STATUS_INFO[status]
  return (
    <span title={info.meaning}>
      <Badge tone={info.tone}>{info.label}</Badge>
    </span>
  )
}
