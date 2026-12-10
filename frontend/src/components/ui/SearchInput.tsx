import { useEffect, useState } from 'react'
import { Search, X } from 'lucide-react'

/**
 * A search box that reports what was typed after a short pause (so a list
 * isn't re-fetched on every key press). Esc or × clears it.
 */
export default function SearchInput({
  value,
  onChange,
  label,
  placeholder,
  delayMs = 300,
}: {
  value: string
  onChange: (value: string) => void
  label: string
  placeholder?: string
  delayMs?: number
}) {
  const [text, setText] = useState(value)
  const [outside, setOutside] = useState(value)

  // Follow changes from outside (e.g. the back button changing the address).
  if (value !== outside) {
    setOutside(value)
    setText(value)
  }

  useEffect(() => {
    if (text === value) return
    const timer = window.setTimeout(() => onChange(text.trim()), delayMs)
    return () => window.clearTimeout(timer)
  }, [text, value, onChange, delayMs])

  return (
    <div className="relative">
      <label className="sr-only" htmlFor="list-search">
        {label}
      </label>
      <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-cocoa-500" />
      <input
        id="list-search"
        type="search"
        value={text}
        placeholder={placeholder}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === 'Escape' && setText('')}
        className="h-11 w-full rounded-xl bg-white pr-10 pl-10 text-sm text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset placeholder:text-cocoa-500/70 hover:ring-cocoa-900/35 focus:ring-2 focus:ring-gold-500 focus:outline-none [&::-webkit-search-cancel-button]:hidden"
      />
      {text && (
        <button
          type="button"
          onClick={() => setText('')}
          aria-label="Clear search"
          className="absolute top-1/2 right-2 -translate-y-1/2 rounded-lg p-1.5 text-cocoa-500 hover:bg-cream-200 hover:text-cocoa-900"
        >
          <X aria-hidden className="size-4" />
        </button>
      )}
    </div>
  )
}
