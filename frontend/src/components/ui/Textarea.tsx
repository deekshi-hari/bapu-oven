import { useId, type TextareaHTMLAttributes } from 'react'

interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  label: string
  error?: string
  hint?: string
}

/** A labelled multi-line text box. */
export default function Textarea({ label, error, hint, id, className = '', ...area }: TextareaProps) {
  const autoId = useId()
  const areaId = id ?? autoId
  const message = error ?? hint
  return (
    <div className={className}>
      <label htmlFor={areaId} className="mb-1.5 block text-sm font-medium text-cocoa-800">
        {label}
      </label>
      <textarea
        {...area}
        id={areaId}
        aria-invalid={error ? true : undefined}
        aria-describedby={message ? `${areaId}-message` : undefined}
        className={
          'block w-full rounded-xl bg-white px-3.5 py-2.5 text-sm text-cocoa-900 ring-1 ring-inset placeholder:text-cocoa-500/70 focus:ring-2 focus:outline-none ' +
          (error ? 'ring-red-600 focus:ring-red-600' : 'ring-cocoa-900/20 hover:ring-cocoa-900/35 focus:ring-gold-500')
        }
      />
      {message && (
        <p id={`${areaId}-message`} className={`mt-1.5 text-sm ${error ? 'font-medium text-red-700' : 'text-cocoa-600'}`}>
          {message}
        </p>
      )}
    </div>
  )
}
