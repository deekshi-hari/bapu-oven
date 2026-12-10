import { useState } from 'react'
import { Tag } from 'lucide-react'

import type { Cart } from '../../api/billingTypes.ts'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import TextField from '../../components/ui/TextField.tsx'
import { errorMessage } from '../../lib/errors.ts'

/** Put the bill aside with a label ("Blue shirt", "Hotel Sagar order"); anyone can resume it from Held bills. */
export default function HoldDialog({
  cart,
  busy,
  error,
  onHold,
  onClose,
}: {
  cart: Cart
  busy: boolean
  error: unknown
  onHold: (label: string) => void
  onClose: () => void
}) {
  const [label, setLabel] = useState(cart.label)
  return (
    <Dialog open onClose={onClose} title="Hold this bill" description="It moves to Held bills, where anyone can resume it." size="sm">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          onHold(label.trim())
        }}
        className="space-y-4"
      >
        <TextField
          label="Label"
          icon={<Tag />}
          value={label}
          maxLength={60}
          onChange={(e) => setLabel(e.target.value)}
          placeholder={cart.customer.is_walk_in ? 'e.g. Blue shirt' : `e.g. ${cart.customer.name} order`}
          hint="Something to recognise the bill by."
          autoComplete="off"
          data-autofocus
        />
        {error != null && <Alert>{errorMessage(error)}</Alert>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Back
          </Button>
          <Button type="submit" size="md" loading={busy}>
            Hold bill
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
