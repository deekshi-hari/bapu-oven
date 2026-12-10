import type { ReactNode } from 'react'

import { errorMessage } from '../../lib/errors.ts'
import Alert from './Alert.tsx'
import Button from './Button.tsx'
import Dialog from './Dialog.tsx'

/** "Are you sure?" with the server's error shown inside if the action fails. */
export default function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  children,
  confirmLabel,
  busy = false,
  error,
  danger = false,
}: {
  open: boolean
  onClose: () => void
  onConfirm: () => void
  title: string
  children: ReactNode
  confirmLabel: string
  busy?: boolean
  error?: unknown
  /** Red confirm button, for things that can't be undone. */
  danger?: boolean
}) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      size="sm"
      footer={
        <>
          <Button variant="secondary" size="md" onClick={onClose}>
            Back
          </Button>
          <Button variant={danger ? 'danger' : 'primary'} size="md" loading={busy} onClick={onConfirm} data-autofocus>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <div className="space-y-3 text-sm text-cocoa-800">
        {children}
        {error != null && <Alert>{errorMessage(error)}</Alert>}
      </div>
    </Dialog>
  )
}
