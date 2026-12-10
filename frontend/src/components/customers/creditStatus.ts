import type { CreditStatus } from '../../api/customerTypes.ts'

/** How each credit status is called and coloured (FRONTEND_PLAN.md §7). Information only: credit never blocks a bill. */
export const CREDIT_STATUS_INFO: Record<
  CreditStatus,
  { label: string; tone: 'hold' | 'danger' | 'warning' | 'gold' | 'neutral' | 'success'; meaning: string }
> = {
  ON_HOLD: { label: 'On hold', tone: 'hold', meaning: 'The Owner or a Manager put their credit on hold.' },
  OVERDUE: { label: 'Overdue', tone: 'danger', meaning: 'Bills unpaid past their due date (the next day).' },
  OVER_LIMIT: { label: 'Over limit', tone: 'warning', meaning: 'They owe more than their credit limit.' },
  NEAR_LIMIT: { label: 'Near limit', tone: 'gold', meaning: 'They owe 80 % or more of their credit limit.' },
  CASH_CUSTOMER: { label: 'Pays cash', tone: 'neutral', meaning: 'No credit limit: they normally pay at once.' },
  OK: { label: 'Good', tone: 'success', meaning: 'Within their credit limit, nothing overdue.' },
}
