import type { ReactNode } from 'react'

/** A page's title, a line under it, and its main buttons on the right. */
export default function PageHeader({
  title,
  subtitle,
  actions,
  back,
}: {
  title: ReactNode
  subtitle?: ReactNode
  actions?: ReactNode
  /** A "← Back to …" link above the title. */
  back?: ReactNode
}) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        {back && <div className="mb-2">{back}</div>}
        <h1 className="font-display text-3xl font-bold text-cocoa-900">{title}</h1>
        {subtitle && <div className="mt-1 text-cocoa-700">{subtitle}</div>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}
