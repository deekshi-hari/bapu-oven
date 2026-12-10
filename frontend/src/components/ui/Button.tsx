import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { LoaderCircle } from 'lucide-react'

type Variant = 'primary' | 'secondary' | 'danger'

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant
  /** Shows a spinner, announces `loadingText` and blocks clicks. */
  loading?: boolean
  loadingText?: string
  icon?: ReactNode
  fullWidth?: boolean
  /** lg: 48 px (sign-in, main actions); md: 44 px (page and dialog buttons). */
  size?: 'md' | 'lg'
}

const VARIANTS: Record<Variant, string> = {
  primary:
    'bg-cocoa-900 text-cream-50 shadow-sm hover:bg-cocoa-800 active:bg-cocoa-700 ' +
    'disabled:bg-cocoa-600/60',
  secondary:
    'bg-cream-50 text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset hover:bg-cream-200 ' +
    'disabled:text-cocoa-600/60',
  /** For things that can't be undone (discard, cancel a bill). */
  danger: 'bg-red-700 text-white shadow-sm hover:bg-red-800 active:bg-red-900 disabled:bg-red-700/50',
}

/** The app's button: 48 px (lg) or 44 px (md) high, easy to hit with a mouse or a finger. */
export default function Button({
  variant = 'primary',
  loading = false,
  loadingText,
  icon,
  fullWidth = false,
  size = 'lg',
  disabled,
  children,
  className = '',
  ...rest
}: ButtonProps) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={
        `inline-flex items-center justify-center gap-2 rounded-xl ${size === 'lg' ? 'h-12 px-5 text-base' : 'h-11 px-4 text-sm'} ` +
        'font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 ' +
        'focus-visible:ring-gold-500 focus-visible:ring-offset-2 ' +
        'focus-visible:ring-offset-cream-50 ' +
        `${VARIANTS[variant]} ${fullWidth ? 'w-full' : ''} ${className}`
      }
    >
      {loading ? <LoaderCircle aria-hidden className="size-5 animate-spin" /> : icon}
      <span>{loading && loadingText ? loadingText : children}</span>
    </button>
  )
}
