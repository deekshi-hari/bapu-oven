import { useCallback, useMemo, useState, type ReactNode } from 'react'
import { CircleAlert, CircleCheck, Info, TriangleAlert, X } from 'lucide-react'

import { ToastContext, type ToastApi, type ToastInput, type ToastTone } from './toastContext.ts'

const SHOW_FOR_MS = 6000

const STYLE: Record<ToastTone, { ring: string; icon: ReactNode }> = {
  success: { ring: 'ring-green-200', icon: <CircleCheck className="size-5 text-paid" /> },
  warning: { ring: 'ring-amber-200', icon: <TriangleAlert className="size-5 text-credit" /> },
  error: { ring: 'ring-red-200', icon: <CircleAlert className="size-5 text-overdue" /> },
  info: { ring: 'ring-gold-300', icon: <Info className="size-5 text-gold-600" /> },
}

interface Toast extends ToastInput {
  id: number
}

let nextId = 1

/**
 * Holds the messages shown in the corner. The context value (`show`) never
 * changes, so pages that use `useToast()` don't redraw when a message appears.
 */
export default function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])

  const dismiss = useCallback((id: number) => setToasts((list) => list.filter((t) => t.id !== id)), [])

  const show = useCallback(
    (toast: ToastInput) => {
      const id = nextId++
      setToasts((list) => [...list.slice(-3), { ...toast, id }])
      window.setTimeout(() => dismiss(id), SHOW_FOR_MS)
    },
    [dismiss],
  )

  const api = useMemo<ToastApi>(() => ({ show }), [show])

  return (
    <ToastContext value={api}>
      {children}
      <div
        aria-live="polite"
        // Top right, under the top bar: never over the bottom bars (Pay, Mark paid, the phone menu).
        className="pointer-events-none fixed inset-x-0 top-[4.75rem] z-[60] flex flex-col items-center gap-2 px-4 sm:right-4 sm:left-auto sm:items-end"
      >
        {toasts.map((toast) => {
          const style = STYLE[toast.tone ?? 'success']
          return (
            <div
              key={toast.id}
              role={toast.tone === 'error' ? 'alert' : 'status'}
              className={`pointer-events-auto flex w-full max-w-sm gap-3 rounded-xl bg-white p-4 shadow-lg ring-1 ${style.ring}`}
            >
              <span aria-hidden className="mt-0.5 shrink-0">
                {style.icon}
              </span>
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-semibold text-cocoa-900">{toast.title}</p>
                {toast.message && <p className="mt-0.5 text-cocoa-700">{toast.message}</p>}
              </div>
              <button
                type="button"
                onClick={() => dismiss(toast.id)}
                aria-label="Dismiss"
                className="-m-1 h-fit rounded-lg p-1 text-cocoa-500 hover:bg-cream-100 hover:text-cocoa-900"
              >
                <X aria-hidden className="size-4" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext>
  )
}
