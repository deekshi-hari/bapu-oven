import { CloseButton, Dialog, DialogBackdrop, DialogPanel } from '@headlessui/react'
import { X } from 'lucide-react'

import Sidebar from './Sidebar.tsx'

/** The menu as a drawer on phones and small tablets (and on the billing screen, where the sidebar folds away). */
export default function MobileMenu({ open, onClose, everywhere = false }: { open: boolean; onClose: () => void; everywhere?: boolean }) {
  return (
    <Dialog open={open} onClose={onClose} className={`relative z-50 ${everywhere ? '' : 'lg:hidden'}`}>
      <DialogBackdrop transition className="fixed inset-0 bg-cocoa-900/50 transition-opacity data-closed:opacity-0" />
      <DialogPanel
        transition
        className="fixed inset-y-0 left-0 w-72 max-w-[85vw] shadow-xl transition-transform data-closed:-translate-x-full"
      >
        <CloseButton
          aria-label="Close menu"
          className="absolute top-4 right-3 rounded-lg p-2 text-cream-100/80 hover:bg-cream-50/10 focus-visible:ring-2 focus-visible:ring-gold-400 focus-visible:outline-none"
        >
          <X aria-hidden className="size-5" />
        </CloseButton>
        <Sidebar onNavigate={onClose} />
      </DialogPanel>
    </Dialog>
  )
}
