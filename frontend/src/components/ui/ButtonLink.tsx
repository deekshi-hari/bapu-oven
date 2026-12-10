import type { ReactNode } from 'react'
import { Link, type LinkProps } from 'react-router'

const VARIANTS = {
  primary: 'bg-cocoa-900 text-cream-50 shadow-sm hover:bg-cocoa-800',
  secondary: 'bg-white text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100',
}

/** A link that looks like a button (for going to another page, e.g. "Add product"). */
export default function ButtonLink({
  variant = 'secondary',
  icon,
  children,
  className = '',
  ...link
}: LinkProps & { variant?: keyof typeof VARIANTS; icon?: ReactNode }) {
  return (
    <Link
      {...link}
      className={`inline-flex h-11 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none [&>svg]:size-5 ${VARIANTS[variant]} ${className}`}
    >
      {icon}
      {children}
    </Link>
  )
}
