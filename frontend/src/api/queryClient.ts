import { QueryClient } from '@tanstack/react-query'

import { ApiError } from './client.ts'

/**
 * The shared cache for all server data (FRONTEND_PLAN.md §2.7).
 * - data counts as fresh for 30 s, then is refreshed when next shown or when the window regains focus;
 * - a failed request is retried once, but only for network problems: a 4xx answer won't change by retrying.
 */
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: true,
      retry: (failureCount, error) =>
        failureCount < 1 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500),
    },
  },
})
