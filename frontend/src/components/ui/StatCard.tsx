import type { ReactNode } from 'react'

import Skeleton from './Skeleton.tsx'

interface StatCardProps {
  label: string
  icon: ReactNode
  /** Tailwind classes for the icon circle, e.g. "bg-green-50 text-paid". */
  tone?: string
  /** The big figure; `undefined` while loading. */
  value?: ReactNode
  /** Smaller lines under the figure. */
  children?: ReactNode
}

/** One key figure: an icon, a label, a large value and a few details. */
export default function StatCard({ label, icon, tone = 'bg-cream-100 text-gold-600', value, children }: StatCardProps) {
  return (
    <div className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-cocoa-900/8">
      <div className="flex items-center gap-3">
        <span aria-hidden className={`grid size-10 shrink-0 place-items-center rounded-xl [&>svg]:size-5 ${tone}`}>
          {icon}
        </span>
        <p className="text-sm font-medium text-cocoa-700">{label}</p>
      </div>
      {value === undefined ? (
        <div className="mt-4 space-y-2">
          <Skeleton className="h-8 w-40" />
          <Skeleton className="h-4 w-32" />
        </div>
      ) : (
        <>
          <p className="mt-3 text-[1.75rem] leading-tight font-semibold tracking-tight text-cocoa-900">{value}</p>
          {children && <div className="mt-1.5 space-y-0.5 text-sm text-cocoa-600">{children}</div>}
        </>
      )}
    </div>
  )
}
