import { createContext, useContext } from 'react'

export type ToastTone = 'success' | 'warning' | 'error' | 'info'

export interface ToastInput {
  tone?: ToastTone
  title: string
  message?: string
}

export interface ToastApi {
  show: (toast: ToastInput) => void
}

export const ToastContext = createContext<ToastApi | null>(null)

/** Show a short message in the corner: useToast().show({ tone: 'success', title: 'Saved' }). */
export function useToast(): ToastApi {
  const api = useContext(ToastContext)
  if (!api) throw new Error('useToast() must be used inside <ToastProvider>.')
  return api
}
