import { useState } from 'react'

import type { DiscountType } from '../../api/billingTypes.ts'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import TextField from '../../components/ui/TextField.tsx'
import { isDecimal } from '../../lib/decimal.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'
import { formatMoney } from '../../lib/format.ts'

/**
 * A discount on the whole bill or on one line: none, a % or a ₹ amount.
 * The server checks it (not more than the amount, the 2 % limit for people
 * without "discount above limit") and its message shows here.
 */
export default function DiscountDialog({
  title,
  base,
  type,
  value,
  limitNote,
  busy,
  error,
  onSave,
  onClose,
}: {
  title: string
  /** What the discount applies to (₹ text), shown as a reminder. */
  base: string
  type: DiscountType
  value: string
  limitNote: string
  busy: boolean
  error: unknown
  onSave: (type: DiscountType, value: string) => void
  onClose: () => void
}) {
  const [kind, setKind] = useState<DiscountType>(type)
  const [text, setText] = useState(type === 'NONE' ? '' : value.replace(/\.00$/, ''))
  const [tried, setTried] = useState(false)
  const valid = kind === 'NONE' || (isDecimal(text, 2) && Number(text) > 0 && (kind !== 'PERCENT' || Number(text) <= 100))
  const serverField = fieldErrorsFrom(error)
  const fieldError =
    (tried && !valid ? (kind === 'PERCENT' ? 'Type a % from 0.01 to 100.' : 'Type an amount in rupees.') : undefined) ??
    serverField.discount_value ??
    serverField.bill_discount_value

  return (
    <Dialog open onClose={onClose} title={title} description={`On ${formatMoney(base)}`} size="sm">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          setTried(true)
          if (valid) onSave(kind, kind === 'NONE' ? '0' : text.trim())
        }}
        className="space-y-4"
      >
        <div role="radiogroup" aria-label="Kind of discount" className="grid grid-cols-3 gap-2">
          {(
            [
              ['NONE', 'None'],
              ['PERCENT', '%'],
              ['AMOUNT', '₹'],
            ] as [DiscountType, string][]
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="radio"
              aria-checked={kind === k}
              onClick={() => setKind(k)}
              className={`h-11 rounded-xl text-sm font-semibold ring-1 ring-inset ${kind === k ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
            >
              {label}
            </button>
          ))}
        </div>
        {kind !== 'NONE' && (
          <TextField
            label={kind === 'PERCENT' ? 'Discount (%)' : 'Discount (₹)'}
            value={text}
            onChange={(e) => setText(e.target.value)}
            inputMode="decimal"
            autoComplete="off"
            error={fieldError}
            hint={limitNote}
            data-autofocus
          />
        )}
        {error != null && !fieldError && <Alert>{errorMessage(error)}</Alert>}
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Back
          </Button>
          <Button type="submit" size="md" loading={busy}>
            {kind === 'NONE' ? 'Remove discount' : 'Apply discount'}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
