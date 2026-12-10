import { useState } from 'react'
import { Scale } from 'lucide-react'

import type { ScreenProduct } from '../../api/billingTypes.ts'
import Button from '../../components/ui/Button.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import TextField from '../../components/ui/TextField.tsx'
import { formatQuantity, parseWeight } from '../../lib/billingFormat.ts'
import { lineAmount } from '../../lib/decimal.ts'
import { formatMoney } from '../../lib/format.ts'

/** Quick weights, in the way people ask for them. */
const QUICK: Record<string, { label: string; text: string }[]> = {
  KG: [
    { label: '100 g', text: '100 g' },
    { label: '250 g', text: '250 g' },
    { label: '500 g', text: '500 g' },
    { label: '1 kg', text: '1' },
  ],
  G: [
    { label: '100 g', text: '100' },
    { label: '250 g', text: '250' },
    { label: '500 g', text: '500' },
    { label: '1 kg', text: '1 kg' },
  ],
}

/**
 * A weighed product was picked: type the weight from the scale, in kg
 * ("0.347") or grams ("347 g"). The line amount is worked out the way the
 * server does it (to the paisa, half up), before adding.
 */
export default function WeightDialog({
  product,
  onClose,
  onAdd,
}: {
  product: ScreenProduct
  onClose: () => void
  onAdd: (quantity: string) => void
}) {
  const [text, setText] = useState('')
  const [tried, setTried] = useState(false)
  const unit = product.unit
  const parsed = text.trim() ? parseWeight(text, unit) : null
  const quantity = parsed && 'quantity' in parsed ? parsed.quantity : null
  const error = tried && !quantity ? (parsed && 'error' in parsed ? parsed.error : 'Type the weight from the scale.') : undefined
  const hint = unit.code.toUpperCase() === 'KG' ? 'In kg (0.347) or grams (347 g).' : unit.code.toUpperCase() === 'G' ? 'In grams (347) or kg (0.347 kg).' : `In ${unit.symbol}.`

  return (
    <Dialog
      open
      onClose={onClose}
      title={product.name}
      description={`${formatMoney(product.price)} per ${unit.symbol}`}
      size="sm"
    >
      <form
        onSubmit={(e) => {
          e.preventDefault()
          setTried(true)
          if (quantity) onAdd(quantity)
        }}
        className="space-y-4"
      >
        <TextField
          label="Weight"
          icon={<Scale />}
          value={text}
          onChange={(e) => setText(e.target.value)}
          inputMode="decimal"
          autoComplete="off"
          placeholder={unit.code.toUpperCase() === 'G' ? '347' : '0.347'}
          error={error}
          hint={hint}
          data-autofocus
        />
        {QUICK[unit.code.toUpperCase()] && (
          <div className="flex flex-wrap gap-2">
            {QUICK[unit.code.toUpperCase()].map((q) => (
              <button
                key={q.label}
                type="button"
                onClick={() => setText(q.text)}
                className="h-9 rounded-lg bg-white px-3 text-sm font-medium text-cocoa-800 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-100"
              >
                {q.label}
              </button>
            ))}
          </div>
        )}
        <div className="flex items-baseline justify-between rounded-xl bg-cream-100 px-4 py-3" aria-live="polite">
          <span className="text-sm text-cocoa-700">
            {quantity ? `${formatQuantity(quantity, unit.symbol)} × ${formatMoney(product.price)}` : 'Line amount'}
          </span>
          <span className="text-xl font-semibold text-cocoa-900 tabular-nums">
            {quantity ? formatMoney(lineAmount(quantity, product.price)) : '–'}
          </span>
        </div>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" size="md">
            Add to bill
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
