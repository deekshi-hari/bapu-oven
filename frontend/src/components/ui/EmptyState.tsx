import type { ReactNode } from 'react'

/** A calm message when there is nothing to show yet. */
export default function EmptyState({ icon, title, children }: { icon: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-cocoa-900/15 px-6 py-10 text-center">
      <span aria-hidden className="mb-3 text-gold-500 [&>svg]:size-8">
        {icon}
      </span>
      <p className="font-medium text-cocoa-800">{title}</p>
      {children && <div className="mt-1 text-sm text-cocoa-600">{children}</div>}
    </div>
  )
}
