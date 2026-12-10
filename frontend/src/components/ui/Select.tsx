import { useId, type ReactNode, type SelectHTMLAttributes } from 'react'
import { ChevronDown } from 'lucide-react'

interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  /** Hide the label visually (it is still read out), e.g. in a filter bar. */
  hideLabel?: boolean
  error?: string
  hint?: ReactNode
  children: ReactNode
}

/** A labelled drop-down (the browser's own list: keyboard friendly everywhere). */
export default function Select({ label, hideLabel, error, hint, id, className = '', children, ...select }: SelectProps) {
  const autoId = useId()
  const selectId = id ?? autoId
  const message = error ?? hint
  return (
    <div className={className}>
      <label htmlFor={selectId} className={hideLabel ? 'sr-only' : 'mb-1.5 block text-sm font-medium text-cocoa-800'}>
        {label}
      </label>
      <div className="relative">
        <select
          {...select}
          id={selectId}
          aria-invalid={error ? true : undefined}
          aria-describedby={message ? `${selectId}-message` : undefined}
          className={
            'h-11 w-full appearance-none rounded-xl bg-white pr-9 pl-3.5 text-sm text-cocoa-900 ring-1 ring-inset ' +
            'focus:ring-2 focus:outline-none disabled:bg-cream-100 disabled:text-cocoa-500 ' +
            (error ? 'ring-red-600 focus:ring-red-600' : 'ring-cocoa-900/20 hover:ring-cocoa-900/35 focus:ring-gold-500')
          }
        >
          {children}
        </select>
        <ChevronDown aria-hidden className="pointer-events-none absolute top-1/2 right-3 size-4 -translate-y-1/2 text-cocoa-500" />
      </div>
      {message && (
        <div id={`${selectId}-message`} className={`mt-1.5 text-sm ${error ? 'font-medium text-red-700' : 'text-cocoa-600'}`}>
          {message}
        </div>
      )}
    </div>
  )
}
