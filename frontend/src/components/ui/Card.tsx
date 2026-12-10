import type { ReactNode } from 'react'

interface CardProps {
  title?: string
  /** Icon next to the title. */
  icon?: ReactNode
  /** Something on the right of the title row: a link, a switch … */
  action?: ReactNode
  children: ReactNode
  className?: string
}

/** A white panel with an optional title row. */
export default function Card({ title, icon, action, children, className = '' }: CardProps) {
  return (
    <section
      className={`@container rounded-2xl bg-white p-5 shadow-sm ring-1 ring-cocoa-900/8 ${className}`}
      aria-label={title}
    >
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          {title && (
            <h2 className="flex items-center gap-2 text-base font-semibold text-cocoa-900">
              {icon && (
                <span aria-hidden className="text-gold-600 [&>svg]:size-5">
                  {icon}
                </span>
              )}
              {title}
            </h2>
          )}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}
