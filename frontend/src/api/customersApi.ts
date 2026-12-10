/**
 * Customer calls to the backend (apps/parties/views.py, FRONTEND_PLAN.md §6.4).
 * The hooks in customers.ts use these; pages never call them directly.
 */
import type { WithWarnings } from './catalogTypes.ts'
import type { CustomerDetail, CustomerInput, CustomerListItem, CustomerQuery } from './customerTypes.ts'
import { apiDownload, apiFetch, type Page } from './client.ts'

/** Everything the customer pages need from the server. */
export interface CustomersApi {
  listCustomers(query: CustomerQuery, signal?: AbortSignal): Promise<Page<CustomerListItem>>
  /** One customer in full, with their credit picture. */
  getCustomer(id: number, signal?: AbortSignal): Promise<CustomerDetail>
  /** Add a wholesale customer; the reply may carry warnings (POSSIBLE_DUPLICATE, LOCATION_OUTSIDE_INDIA). */
  createCustomer(input: CustomerInput): Promise<WithWarnings<CustomerDetail>>
  /** Change a customer's details or location (send only what changed). */
  updateCustomer(id: number, changes: CustomerInput): Promise<WithWarnings<CustomerDetail>>
  /** Download wholesale customers as CSV (the list filters apply); returns the file name. */
  exportCustomers(query: CustomerQuery): Promise<string>
  /** Download the import template (CSV); returns the file name. */
  downloadTemplate(): Promise<string>
}

export const serverCustomersApi: CustomersApi = {
  listCustomers: (query, signal) => apiFetch('/customers/', { params: { ...query }, signal }),
  getCustomer: (id, signal) => apiFetch(`/customers/${id}/`, { signal }),
  createCustomer: (input) => apiFetch('/customers/', { method: 'POST', body: input }),
  updateCustomer: (id, changes) => apiFetch(`/customers/${id}/`, { method: 'PATCH', body: changes }),
  exportCustomers: (query) => apiDownload('/customers/export/', { params: { ...query } }),
  downloadTemplate: () => apiDownload('/customers/import-template/'),
}
