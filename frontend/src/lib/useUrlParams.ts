import { useCallback, useEffect, useRef } from 'react'
import { useSearchParams } from 'react-router'

/**
 * The page address's ?query values, plus a safe way to change them.
 *
 * React Router's own updater builds on the address as of the last screen
 * update. Two quick changes in a row (pick "All", then change the sort) would
 * then lose the first. This hook keeps the latest wanted address itself, so
 * every change builds on the one before.
 */
export function useUrlParams() {
  const [params, setParams] = useSearchParams()
  const latest = useRef(params)

  // The address changed from outside (back button, a link): start from it.
  useEffect(() => {
    latest.current = params
  }, [params])

  const change = useCallback(
    (edit: (next: URLSearchParams) => void, options?: { replace?: boolean }) => {
      const next = new URLSearchParams(latest.current)
      edit(next)
      latest.current = next
      setParams(next, options)
    },
    [setParams],
  )

  return [params, change] as const
}
