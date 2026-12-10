import { useEffect, useState } from 'react'

/**
 * The current time, updated every `everyMs` (default: a minute). Pages left
 * open all day keep the right date, greeting and "current hour".
 */
export function useNow(everyMs = 60_000): Date {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), everyMs)
    return () => window.clearInterval(timer)
  }, [everyMs])
  return now
}
