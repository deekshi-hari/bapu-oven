import { useCallback, useMemo } from 'react'

import { useUrlParams } from '../../lib/useUrlParams.ts'

import { CUSTOMERS_PAGE_SIZE } from '../../api/customers.ts'
import { CREDIT_STATUSES, type CreditStatus, type CustomerQuery } from '../../api/customerTypes.ts'

export interface CustomerFilters {
  search: string
  credit: CreditStatus | ''
  status: 'active' | 'inactive' | 'all'
  ordering: string
  page: number
}

/**
 * The customer list's filters, kept in the address (/customers?credit=OVERDUE …)
 * so they survive the back button and a reload (FRONTEND_PLAN.md §2.5).
 * Any change except the page goes back to page 1.
 */
export function useCustomerFilters() {
  const [params, changeParams] = useUrlParams()

  const filters = useMemo<CustomerFilters>(() => {
    const credit = params.get('credit') as CreditStatus | null
    return {
      search: params.get('q') ?? '',
      credit: credit && CREDIT_STATUSES.includes(credit) ? credit : '',
      status: (params.get('status') as CustomerFilters['status']) ?? 'active',
      ordering: params.get('sort') ?? 'name',
      page: Math.max(1, Number(params.get('page')) || 1),
    }
  }, [params])

  const query = useMemo<CustomerQuery>(() => {
    const q: CustomerQuery = { ordering: filters.ordering, page: filters.page, page_size: CUSTOMERS_PAGE_SIZE }
    if (filters.search) q.search = filters.search
    if (filters.credit) q.credit_status = filters.credit
    if (filters.status !== 'all') q.is_active = filters.status === 'active'
    return q
  }, [filters])

  const update = useCallback(
    (changes: Partial<CustomerFilters>) =>
      changeParams(
        (next) => {
          const set = (key: string, value: string, fallback = '') =>
            value && value !== fallback ? next.set(key, value) : next.delete(key)
          if (changes.search !== undefined) set('q', changes.search)
          if (changes.credit !== undefined) set('credit', changes.credit)
          if (changes.status !== undefined) set('status', changes.status, 'active')
          if (changes.ordering !== undefined) set('sort', changes.ordering, 'name')
          if (changes.page !== undefined) set('page', String(changes.page), '1')
          else next.delete('page')
        },
        { replace: changes.search !== undefined },
      ),
    [changeParams],
  )

  const filtered = Boolean(filters.search || filters.credit || filters.status !== 'active')
  return { filters, query, update, filtered }
}
