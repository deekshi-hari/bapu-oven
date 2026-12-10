/**
 * Date-range presets for the bill and credit-note lists (FRONTEND_PLAN.md page 7):
 * Today, Yesterday, This week, This month, This financial year, or Custom.
 * Dates are shop dates as the API writes them ("2026-11-22").
 */
export const DATE_PRESETS = ['today', 'yesterday', 'week', 'month', 'fy', 'all', 'custom'] as const
export type DatePreset = (typeof DATE_PRESETS)[number]

export const DATE_PRESET_LABEL: Record<DatePreset, string> = {
  today: 'Today',
  yesterday: 'Yesterday',
  week: 'This week',
  month: 'This month',
  fy: 'This financial year',
  all: 'Any date',
  custom: 'Custom dates',
}

/** "2026-11-22" + n days. */
export function addDays(isoDate: string, days: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`)
  d.setUTCDate(d.getUTCDate() + days)
  return d.toISOString().slice(0, 10)
}

/** The dates a preset covers on `today` (weeks start on Monday; the financial year on 1 April). */
export function presetRange(preset: Exclude<DatePreset, 'custom'>, today: string): { from?: string; to?: string } {
  switch (preset) {
    case 'today':
      return { from: today, to: today }
    case 'yesterday': {
      const day = addDays(today, -1)
      return { from: day, to: day }
    }
    case 'week': {
      const weekday = (new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7 // Monday = 0
      return { from: addDays(today, -weekday), to: today }
    }
    case 'month':
      return { from: `${today.slice(0, 8)}01`, to: today }
    case 'fy': {
      const [year, month] = today.split('-').map(Number)
      return { from: `${month >= 4 ? year : year - 1}-04-01`, to: today }
    }
    case 'all':
      return {}
  }
}
