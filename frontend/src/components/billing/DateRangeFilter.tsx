import { useEffect, useState } from 'react'

import { DATE_PRESET_LABEL, DATE_PRESETS, type DatePreset } from '../../lib/dateRanges.ts'
import { shopToday } from '../../lib/dates.ts'
import Select from '../ui/Select.tsx'

const DATE = /^\d{4}-\d{2}-\d{2}$/

/**
 * Today / Yesterday / This week / This month / This financial year / Any date /
 * Custom (two date boxes). The boxes keep what is typed and report it after a
 * short pause (typing a date digit by digit isn't disturbed); dates typed the
 * wrong way round are swapped.
 */
export default function DateRangeFilter({
  preset,
  from,
  to,
  onChange,
}: {
  preset: DatePreset
  from: string
  to: string
  onChange: (changes: { preset?: DatePreset; from?: string; to?: string }) => void
}) {
  const today = shopToday()
  const [typed, setTyped] = useState({ from, to })
  const [outside, setOutside] = useState({ from, to })

  // Follow changes from outside (the back button, another preset).
  if (outside.from !== from || outside.to !== to) {
    setOutside({ from, to })
    setTyped({ from, to })
  }

  useEffect(() => {
    if (typed.from === from && typed.to === to) return
    if (!DATE.test(typed.from) || !DATE.test(typed.to)) return // still typing
    const timer = window.setTimeout(() => {
      const [start, end] = typed.from <= typed.to ? [typed.from, typed.to] : [typed.to, typed.from]
      onChange({ from: start, to: end })
    }, 500)
    return () => window.clearTimeout(timer)
  }, [typed, from, to, onChange])

  const box =
    'h-11 rounded-xl bg-white px-3 text-sm text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset hover:ring-cocoa-900/35 focus:ring-2 focus:ring-gold-500 focus:outline-none'
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select
        label="Dates"
        hideLabel
        value={preset}
        onChange={(e) => {
          const next = e.target.value as DatePreset
          onChange(next === 'custom' ? { preset: next, from: from || today, to: to || today } : { preset: next, from: '', to: '' })
        }}
        className="min-w-44"
      >
        {DATE_PRESETS.map((p) => (
          <option key={p} value={p}>
            {DATE_PRESET_LABEL[p]}
          </option>
        ))}
      </Select>
      {preset === 'custom' && (
        <>
          <label className="sr-only" htmlFor="date-from">
            From
          </label>
          <input
            id="date-from"
            type="date"
            value={typed.from}
            max={today}
            onChange={(e) => setTyped((t) => ({ ...t, from: e.target.value }))}
            className={box}
          />
          <span className="text-sm text-cocoa-600">to</span>
          <label className="sr-only" htmlFor="date-to">
            To
          </label>
          <input
            id="date-to"
            type="date"
            value={typed.to}
            max={today}
            onChange={(e) => setTyped((t) => ({ ...t, to: e.target.value }))}
            className={box}
          />
        </>
      )}
    </div>
  )
}
