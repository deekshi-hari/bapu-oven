import type { ReactNode } from 'react'

/** A small square button with only an icon; `label` is read out and shown on hover. */
export default function IconButton({
  label,
  onClick,
  disabled,
  children,
}: {
  label: string
  onClick: () => void
  disabled?: boolean
  children: ReactNode
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      disabled={disabled}
      onClick={onClick}
      className="rounded-lg p-2 text-cocoa-600 hover:bg-cream-100 hover:text-cocoa-900 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none disabled:opacity-30 disabled:hover:bg-transparent [&>svg]:size-4"
    >
      {children}
    </button>
  )
}
