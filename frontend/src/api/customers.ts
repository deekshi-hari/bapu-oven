/**
 * Customer data hooks (FRONTEND_PLAN.md §6.4). Components call these; they never
 * call the API themselves. They talk to the backend (apps/parties) through customersApi.ts.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import type { CustomerInput, CustomerQuery } from './customerTypes.ts'
import { serverCustomersApi as api } from './customersApi.ts'

/** Rows per page on the Customers page (asked for explicitly; the backend's default is 50). */
export const CUSTOMERS_PAGE_SIZE = 15

export const customerKeys = {
  all: ['customers'] as const,
  list: (query: CustomerQuery) => ['customers', 'list', query] as const,
  detail: (id: number) => ['customers', 'detail', id] as const,
}

/** One page of wholesale customers. The previous page stays on screen while the next loads. */
export function useCustomers(query: CustomerQuery) {
  return useQuery({
    queryKey: customerKeys.list(query),
    queryFn: ({ signal }) => api.listCustomers(query, signal),
    placeholderData: keepPreviousData,
  })
}

/** The same list, fetched now (e.g. Enter pressed before the search box's pause ran out). Uses the cache. */
export function fetchCustomers(queryClient: QueryClient, query: CustomerQuery) {
  return queryClient.fetchQuery({
    queryKey: customerKeys.list(query),
    queryFn: ({ signal }) => api.listCustomers(query, signal),
  })
}

/** One customer in full, with their credit picture. */
export function useCustomer(id: number | undefined) {
  return useQuery({
    queryKey: customerKeys.detail(id ?? 0),
    queryFn: ({ signal }) => api.getCustomer(id ?? 0, signal),
    enabled: id !== undefined,
  })
}

/** Download customers as CSV (the list filters apply). */
export function useExportCustomers() {
  return useMutation({ mutationFn: (query: CustomerQuery) => api.exportCustomers(query) })
}

/** Download the customer import template (CSV). */
export function useDownloadCustomerTemplate() {
  return useMutation({ mutationFn: () => api.downloadTemplate() })
}

/** Add a customer (no id) or change one. Lists and the changed customer refresh afterwards. */
export function useSaveCustomer() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, input }: { id?: number; input: CustomerInput }) =>
      id === undefined ? api.createCustomer(input) : api.updateCustomer(id, input),
    onSuccess: (saved) => {
      const { warnings: _warnings, ...customer } = saved
      queryClient.setQueryData(customerKeys.detail(saved.id), customer)
      void queryClient.invalidateQueries({ queryKey: customerKeys.all })
    },
  })
}
