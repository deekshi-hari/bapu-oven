import type { ReactNode } from 'react'
import type { TooltipContentProps } from 'recharts'

/**
 * A tooltip box in the app's style. `render` gets the hovered data row (the
 * object given to the chart), so the text can use the API's exact money text.
 */
export function chartTooltip<Row>(render: (row: Row) => ReactNode) {
  return function ChartTooltip({ active, payload }: TooltipContentProps) {
    const row = payload?.[0]?.payload as Row | undefined
    if (!active || !row) return null
    return (
      <div className="rounded-xl bg-cocoa-900 px-3 py-2 text-sm text-cream-50 shadow-lg">{render(row)}</div>
    )
  }
}
