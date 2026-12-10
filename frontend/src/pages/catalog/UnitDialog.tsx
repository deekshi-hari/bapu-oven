import { useState, type FormEvent } from 'react'
import { Lock } from 'lucide-react'

import { useSaveUnit } from '../../api/catalog.ts'
import type { Unit } from '../../api/catalogTypes.ts'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import Select from '../../components/ui/Select.tsx'
import Switch from '../../components/ui/Switch.tsx'
import TextField from '../../components/ui/TextField.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'
import { plural } from '../../lib/format.ts'

/**
 * Add a unit, or edit one (`unit` given). The code is fixed once created, and
 * the decimal rules are locked once any product uses the unit (the quantities
 * on its bills were entered under them).
 */
export default function UnitDialog({ open, onClose, unit }: { open: boolean; onClose: () => void; unit?: Unit }) {
  const save = useSaveUnit()
  const toast = useToast()
  const [code, setCode] = useState(unit?.code ?? '')
  const [name, setName] = useState(unit?.name ?? '')
  const [symbol, setSymbol] = useState(unit?.symbol ?? '')
  const [allowDecimal, setAllowDecimal] = useState(unit?.allow_decimal ?? false)
  const [places, setPlaces] = useState(unit?.decimal_places || 3)
  const locked = (unit?.product_count ?? 0) > 0
  const errors = fieldErrorsFrom(save.error)
  const otherError = save.isError && Object.keys(errors).length === 0 ? errorMessage(save.error) : null

  function close() {
    save.reset()
    onClose()
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const input = {
      name,
      symbol,
      allow_decimal: allowDecimal,
      decimal_places: allowDecimal ? places : 0,
      ...(unit ? {} : { code }),
    }
    save.mutate(
      { id: unit?.id, input },
      {
        onSuccess: (saved) => {
          toast.show({ title: unit ? 'Unit saved' : 'Unit added', message: `${saved.name} (${saved.code})` })
          close()
        },
      },
    )
  }

  return (
    <Dialog
      open={open}
      onClose={close}
      title={unit ? `Edit ${unit.name}` : 'Add a unit'}
      description={unit ? undefined : 'A new way of selling, e.g. BOX. Pieces and kilograms are already there.'}
    >
      <form onSubmit={submit} className="space-y-5">
        {otherError && <Alert title="Couldn't save">{otherError}</Alert>}
        {unit ? (
          <p className="text-sm text-cocoa-700">
            Code <span className="font-semibold text-cocoa-900">{unit.code}</span> (can&rsquo;t be changed)
          </p>
        ) : (
          <TextField
            label="Code"
            value={code}
            autoFocus
            maxLength={10}
            placeholder="e.g. BOX"
            hint="1–10 capital letters, digits or _. It can't be changed later."
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            error={errors.code}
          />
        )}
        <div className="grid gap-5 sm:grid-cols-2">
          <TextField label="Name" value={name} maxLength={40} placeholder="e.g. Box" onChange={(e) => setName(e.target.value)} error={errors.name} />
          <TextField
            label="Symbol"
            value={symbol}
            maxLength={10}
            placeholder="e.g. box"
            hint="Shown after quantities: 2 box"
            onChange={(e) => setSymbol(e.target.value)}
            error={errors.symbol}
          />
        </div>
        <div className="space-y-4 rounded-xl bg-white p-4 ring-1 ring-cocoa-900/10">
          <Switch
            checked={allowDecimal}
            onChange={setAllowDecimal}
            disabled={locked}
            label="Sold by weight (allows decimals)"
            description={allowDecimal ? 'Quantities like 0.347' : 'Whole numbers only, like 2 or 10'}
          />
          {allowDecimal && (
            <Select
              label="Decimals"
              value={places}
              disabled={locked}
              onChange={(e) => setPlaces(Number(e.target.value))}
              error={errors.decimal_places}
            >
              <option value={1}>1 (e.g. 0.5)</option>
              <option value={2}>2 (e.g. 0.25)</option>
              <option value={3}>3 (e.g. 0.347: grams for kg)</option>
            </Select>
          )}
          {locked && (
            <p className="flex items-start gap-2 text-sm text-cocoa-600">
              <Lock aria-hidden className="mt-0.5 size-4 shrink-0" />
              Locked: {plural(unit?.product_count ?? 0, 'product')} {unit?.product_count === 1 ? 'uses' : 'use'} this
              unit, and the quantities on their bills were entered this way.
            </p>
          )}
        </div>
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <Button type="button" variant="secondary" size="md" onClick={close}>
            Cancel
          </Button>
          <Button type="submit" size="md" loading={save.isPending} loadingText="Saving…">
            {unit ? 'Save' : 'Add unit'}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
