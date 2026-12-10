import { useEffect, useState } from 'react'

/** `value`, but only after it stopped changing for `ms` (e.g. a search box, so the list isn't re-fetched on every key). */
export function useDebounced<T>(value: T, ms = 250): T {
  const [settled, setSettled] = useState(value)
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(value), ms)
    return () => window.clearTimeout(timer)
  }, [value, ms])
  return settled
}
