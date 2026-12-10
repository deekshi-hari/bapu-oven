/**
 * Display helpers (FRONTEND_PLAN.md §2.4).
 *
 * Money arrives from the API as text with 2 decimals ("108000.00") and is shown
 * from that text, with Indian digit grouping, so no floating-point rounding can
 * creep in. Numbers (never text) are only used to draw charts.
 */
import { SHOP } from '../config/shop.ts'

/** "108000.00" → "₹1,08,000.00" ; "-154.92" → "−₹154.92". */
export function formatMoney(amount: string, { symbol = true } = {}): string {
  const text = amount.trim()
  const negative = text.startsWith('-')
  const [rupees = '0', paise = ''] = text.replace(/^[-+]/, '').split('.')
  const grouped = groupIndian(rupees.replace(/^0+(?=\d)/, ''))
  const value = `${symbol ? '₹' : ''}${grouped}.${paise.padEnd(2, '0').slice(0, 2)}`
  return negative ? `−${value}` : value
}

/** Indian grouping: the last 3 digits, then groups of 2 ("10800000" → "1,08,00,000"). */
function groupIndian(digits: string): string {
  if (digits.length <= 3) return digits
  const last3 = digits.slice(-3)
  const rest = digits.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ',')
  return `${rest},${last3}`
}

/** Short rupees for chart axes: 950 → "₹950", 1500 → "₹1.5K", 125000 → "₹1.25L", 2.5e7 → "₹2.5Cr". */
export function formatRupeesShort(value: number): string {
  const abs = Math.abs(value)
  const sign = value < 0 ? '−' : ''
  const trim = (n: number) => String(Number(n.toFixed(2)))
  if (abs >= 1e7) return `${sign}₹${trim(abs / 1e7)}Cr`
  if (abs >= 1e5) return `${sign}₹${trim(abs / 1e5)}L`
  if (abs >= 1e3) return `${sign}₹${trim(abs / 1e3)}K`
  return `${sign}₹${trim(abs)}`
}

/** A count with its word: (1, "bill") → "1 bill", (3, "bill") → "3 bills". */
export function plural(count: number, word: string, many = `${word}s`): string {
  return `${count.toLocaleString('en-IN')} ${count === 1 ? word : many}`
}

const longDate = new Intl.DateTimeFormat('en-IN', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
  timeZone: SHOP.timeZone,
})
const shortDate = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  timeZone: SHOP.timeZone,
})
const weekday = new Intl.DateTimeFormat('en-IN', { weekday: 'short', timeZone: SHOP.timeZone })
const hourOnly = new Intl.DateTimeFormat('en-GB', {
  hour: 'numeric',
  hourCycle: 'h23',
  timeZone: SHOP.timeZone,
})

const timeOfDay = new Intl.DateTimeFormat('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true, timeZone: SHOP.timeZone })
const dayMonthYear = new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric', timeZone: SHOP.timeZone })

/** An API time ("2026-11-22T09:38:00Z") as the shop's clock shows it: "3:08 pm". */
export function formatTime(iso: string): string {
  return timeOfDay.format(new Date(iso)).replace(/\s?([ap])\.?m\.?/i, (_, ap: string) => ` ${ap.toLowerCase()}m`)
}

/** "22 Nov, 3:08 pm" (shop time). */
export function formatDateTime(iso: string): string {
  return `${shortDate.format(new Date(iso))}, ${formatTime(iso)}`
}

/** "2026-11-20" → "20 Nov 2026". */
export function formatDate(isoDate: string): string {
  return dayMonthYear.format(new Date(`${isoDate}T12:00:00+05:30`))
}

/** "Sunday, 22 November 2026" (shop time). */
export function formatLongDate(date: Date): string {
  const part = Object.fromEntries(longDate.formatToParts(date).map((p) => [p.type, p.value]))
  return `${part.weekday}, ${part.day} ${part.month} ${part.year}`
}

/** "2026-11-20" → "20 Nov" (a date from the API, no time zone shift). */
export function formatShortDate(isoDate: string): string {
  return shortDate.format(new Date(`${isoDate}T12:00:00+05:30`))
}

/** "2026-11-20" → "Fri". */
export function formatWeekday(isoDate: string): string {
  return weekday.format(new Date(`${isoDate}T12:00:00+05:30`))
}

/** 7 → "7 am", 12 → "12 pm", 15 → "3 pm". */
export function formatHour(hour: number): string {
  const h = hour % 12 === 0 ? 12 : hour % 12
  return `${h} ${hour < 12 ? 'am' : 'pm'}`
}

/** The hour of the day in shop time (0-23). */
export function shopHour(date: Date): number {
  return Number(hourOnly.format(date))
}

/** "Good morning" / "Good afternoon" / "Good evening", in shop time. */
export function greeting(date: Date): string {
  const hour = shopHour(date)
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

/** "5 min ago", "2 h ago" for a past ISO time. */
export function timeAgo(iso: string, now: Date = new Date()): string {
  const minutes = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 60000))
  if (minutes < 1) return 'just now'
  if (minutes < 60) return `${minutes} min ago`
  const hours = Math.floor(minutes / 60)
  return `${hours} h ago`
}
