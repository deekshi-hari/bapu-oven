import { useCallback, useEffect } from 'react'

import { ApiError } from '../api/client.ts'
import { useUrlParams } from './useUrlParams.ts'

/**
 * The list page number, kept in the address as ?page=2 (so the back button and
 * a reload keep it). Page 1 is left out of the address.
 */
export function usePageParam(): [number, (page: number) => void] {
  const [params, changeParams] = useUrlParams()
  const page = Math.max(1, Number(params.get('page')) || 1)
  const setPage = useCallback(
    (next: number) =>
      changeParams((copy) => {
        if (next > 1) copy.set('page', String(next))
        else copy.delete('page')
      }),
    [changeParams],
  )
  return [page, setPage]
}

/**
 * A page past the end (an old bookmark, or the list got shorter) answers 404:
 * go back to page 1 instead of showing an error.
 */
export function useBackToFirstPageIfGone(error: unknown, page: number, goToPage: (page: number) => void): void {
  const gone = page > 1 && error instanceof ApiError && error.status === 404
  useEffect(() => {
    if (gone) goToPage(1)
  }, [gone, goToPage])
}
