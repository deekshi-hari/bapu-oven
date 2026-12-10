import type { ReactNode } from 'react'
import { Dialog as HeadlessDialog, DialogBackdrop, DialogPanel, DialogTitle } from '@headlessui/react'
import { X } from 'lucide-react'

interface DialogProps {
  open: boolean
  onClose: () => void
  title: string
  /** A line under the title. */
  description?: ReactNode
  children: ReactNode
  /** The buttons at the bottom (e.g. Cancel / Save). */
  footer?: ReactNode
  size?: 'sm' | 'md' | 'lg'
}

const SIZES = { sm: 'max-w-sm', md: 'max-w-md', lg: 'max-w-xl' }

/** A centred pop-up over a dimmed page; Esc or the × closes it. */
export default function Dialog({ open, onClose, title, description, children, footer, size = 'md' }: DialogProps) {
  return (
    <HeadlessDialog open={open} onClose={onClose} className="relative z-50">
      <DialogBackdrop transition className="fixed inset-0 bg-cocoa-900/40 transition-opacity duration-150 data-closed:opacity-0" />
      <div className="fixed inset-0 flex items-end justify-center p-0 sm:items-center sm:p-4">
        <DialogPanel
          transition
          className={`w-full ${SIZES[size]} max-h-[92dvh] overflow-y-auto rounded-t-2xl bg-cream-50 p-6 shadow-xl transition duration-150 data-closed:translate-y-4 data-closed:opacity-0 sm:rounded-2xl`}
        >
          <div className="flex items-start justify-between gap-4">
            <div>
              <DialogTitle className="font-display text-xl font-bold text-cocoa-900">{title}</DialogTitle>
              {description && <div className="mt-1 text-sm text-cocoa-700">{description}</div>}
            </div>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="-m-1.5 rounded-lg p-1.5 text-cocoa-500 hover:bg-cream-200 hover:text-cocoa-900 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
            >
              <X aria-hidden className="size-5" />
            </button>
          </div>
          <div className="mt-5">{children}</div>
          {footer && <div className="mt-6 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">{footer}</div>}
        </DialogPanel>
      </div>
    </HeadlessDialog>
  )
}
