import type { ReactNode } from 'react'
import { Field, Label, Description, Switch as HeadlessSwitch } from '@headlessui/react'

interface SwitchProps {
  checked: boolean
  onChange: (checked: boolean) => void
  label: string
  description?: ReactNode
  disabled?: boolean
}

/** An on/off switch with its label (and an optional line of explanation). */
export default function Switch({ checked, onChange, label, description, disabled }: SwitchProps) {
  return (
    <Field disabled={disabled} className="flex items-start justify-between gap-4">
      <span className="min-w-0">
        <Label className="text-sm font-medium text-cocoa-900">{label}</Label>
        {description && <Description className="mt-0.5 text-sm text-cocoa-600">{description}</Description>}
      </span>
      <HeadlessSwitch
        checked={checked}
        onChange={onChange}
        className="group relative inline-flex h-6 w-11 shrink-0 rounded-full bg-cocoa-900/20 transition-colors focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none data-checked:bg-cocoa-900 data-disabled:opacity-50"
      >
        <span
          aria-hidden
          className="pointer-events-none absolute top-0.5 left-0.5 size-5 rounded-full bg-white shadow transition-transform group-data-checked:translate-x-5"
        />
      </HeadlessSwitch>
    </Field>
  )
}
