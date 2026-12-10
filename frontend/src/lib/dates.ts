import { SHOP } from '../config/shop.ts'

/** Today's date in shop time, as the API writes dates: "2026-11-22". */
export function shopToday(now: Date = new Date()): string {
  return now.toLocaleDateString('en-CA', { timeZone: SHOP.timeZone })
}

/** Whole days from `from` to `to` (both "YYYY-MM-DD"); negative if `to` is earlier. */
export function daysBetween(from: string, to: string): number {
  return Math.round((Date.parse(`${to}T00:00:00Z`) - Date.parse(`${from}T00:00:00Z`)) / 86400000)
}
