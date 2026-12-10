import { useState, type ReactNode } from 'react'
import { ChartColumn, Table2 } from 'lucide-react'

import Card from '../components/ui/Card.tsx'

interface ChartCardProps {
  title: string
  icon?: ReactNode
  /** A short line under the title, e.g. the date or a total. */
  subtitle?: ReactNode
  chart: ReactNode
  /** The same figures as a table: easier to read exactly, and for screen readers. */
  table: ReactNode
  className?: string
}

/** A chart with a "Show as table" switch (FRONTEND_PLAN.md §8). */
export default function ChartCard({ title, icon, subtitle, chart, table, className = '' }: ChartCardProps) {
  const [asTable, setAsTable] = useState(false)
  return (
    <Card
      title={title}
      icon={icon}
      className={className}
      action={
        <button
          type="button"
          onClick={() => setAsTable((t) => !t)}
          aria-pressed={asTable}
          aria-label={asTable ? 'Show chart' : 'Show as table'}
          title={asTable ? 'Show chart' : 'Show as table'}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-medium text-cocoa-700 ring-1 ring-cocoa-900/15 hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
        >
          {asTable ? <ChartColumn aria-hidden className="size-4" /> : <Table2 aria-hidden className="size-4" />}
          <span className="hidden @sm:inline">{asTable ? 'Show chart' : 'Show as table'}</span>
        </button>
      }
    >
      {subtitle && <div className="-mt-2 mb-3 text-sm text-cocoa-600">{subtitle}</div>}
      {asTable ? table : chart}
    </Card>
  )
}
