import { useId, type InputHTMLAttributes, type ReactNode, type Ref } from 'react'

interface TextFieldProps extends InputHTMLAttributes<HTMLInputElement> {
  label: string
  /** Icon shown inside the box on the left. */
  icon?: ReactNode
  /** Something inside the box on the right, e.g. a show/hide password button. */
  trailing?: ReactNode
  /** Error under the field (also marks the field invalid for screen readers). */
  error?: string
  /** Help text under the field, shown when there is no error. */
  hint?: ReactNode
  ref?: Ref<HTMLInputElement>
}

/** A labelled text box with optional icon, trailing button, hint and error. */
export default function TextField({
  label,
  icon,
  trailing,
  error,
  hint,
  id,
  className = '',
  ref,
  ...input
}: TextFieldProps) {
  const autoId = useId()
  const inputId = id ?? autoId
  const messageId = `${inputId}-message`
  const message = error ?? hint

  return (
    <div className={className}>
      <label htmlFor={inputId} className="mb-1.5 block text-sm font-medium text-cocoa-800">
        {label}
      </label>
      <div
        className={
          'flex h-12 items-center gap-2.5 rounded-xl bg-white px-3.5 ring-1 transition ring-inset ' +
          'focus-within:ring-2 ' +
          (error
            ? 'ring-red-600 focus-within:ring-red-600'
            : 'ring-cocoa-900/20 hover:ring-cocoa-900/35 focus-within:ring-gold-500')
        }
      >
        {icon && (
          <span aria-hidden className="text-cocoa-500 [&>svg]:size-5">
            {icon}
          </span>
        )}
        <input
          {...input}
          ref={ref}
          id={inputId}
          aria-invalid={error ? true : undefined}
          aria-describedby={message ? messageId : undefined}
          className="h-full min-w-0 flex-1 bg-transparent text-base text-cocoa-900 outline-none placeholder:text-cocoa-500/70"
        />
        {trailing}
      </div>
      {message && (
        <div
          id={messageId}
          className={`mt-1.5 text-sm ${error ? 'font-medium text-red-700' : 'text-cocoa-600'}`}
        >
          {message}
        </div>
      )}
    </div>
  )
}
