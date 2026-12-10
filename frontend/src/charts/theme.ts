/**
 * Shared chart look (FRONTEND_PLAN.md §8): the same colours as the badges, and
 * ₹ axes in short Indian form. Numbers are made from the API's text only here,
 * to draw bars; every label people read uses the original text.
 */
export const CHART_COLORS = {
  bar: '#b07a35', // gold-500
  barHighlight: '#e0741f', // ember-500: "now" / "today"
  barMuted: '#dcb77c', // gold-300
  grid: '#ecd2ad', // cream-300
  axis: '#6f4520', // cocoa-600
  cash: '#2f7d4f', // paid
  upi: '#3d6fa6',
  credit: '#c2841a',
  overdue: '#b83227',
} as const

/** "1240.00" → 1240, only for drawing. */
export function toChartNumber(amount: string): number {
  return Number(amount)
}

export const AXIS_TICK = { fill: CHART_COLORS.axis, fontSize: 12 } as const
