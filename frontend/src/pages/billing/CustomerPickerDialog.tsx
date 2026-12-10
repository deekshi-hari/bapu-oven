import { useState } from 'react'
import { Search, Store, UserRound } from 'lucide-react'

import { useQueryClient } from '@tanstack/react-query'

import { fetchCustomers, useCustomers } from '../../api/customers.ts'
import type { CustomerBrief } from '../../api/billingTypes.ts'
import type { CustomerListItem } from '../../api/customerTypes.ts'
import CreditStatusBadge from '../../components/customers/CreditStatusBadge.tsx'
import Dialog from '../../components/ui/Dialog.tsx'
import Money from '../../components/ui/Money.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useDebounced } from '../../lib/useDebounced.ts'

type Choice = { kind: 'walk-in' } | { kind: 'customer'; customer: CustomerListItem }

/**
 * Who the bill is for (F4): the walk-in customer (counter prices), or a
 * wholesale customer found by name, phone or code (wholesale prices). Each
 * wholesale customer shows their credit status and what they owe. Credit is
 * information only: nobody is blocked here.
 */
export default function CustomerPickerDialog({
  current,
  canCounter,
  canWholesale,
  onChoose,
  onClose,
}: {
  current: CustomerBrief | null
  canCounter: boolean
  canWholesale: boolean
  onChoose: (customerId: number | null) => void
  onClose: () => void
}) {
  const [text, setText] = useState('')
  const [highlight, setHighlight] = useState(0)
  const search = useDebounced(text.trim(), 200)
  const queryFor = (words: string) => ({ search: words || undefined, is_active: true, ordering: 'name', page_size: 8 })
  const { data, isPending, isPlaceholderData } = useCustomers(queryFor(search))
  const queryClient = useQueryClient()
  const customers = canWholesale ? (data?.results ?? []) : []
  const choices: Choice[] = [...(canCounter && !search ? [{ kind: 'walk-in' as const }] : []), ...customers.map((customer) => ({ kind: 'customer' as const, customer }))]
  const active = Math.min(highlight, Math.max(0, choices.length - 1))

  function choose(choice: Choice) {
    onChoose(choice.kind === 'walk-in' ? null : choice.customer.id)
  }

  return (
    <Dialog open onClose={onClose} title="Who is this bill for?" description="Walk-in bills use counter prices; wholesale customers get wholesale prices.">
      <div className="space-y-3">
        {canWholesale && (
          <div className="relative">
            <label htmlFor="customer-search" className="sr-only">
              Search customers
            </label>
            <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3.5 size-5 -translate-y-1/2 text-cocoa-500" />
            <input
              id="customer-search"
              type="search"
              value={text}
              autoComplete="off"
              data-autofocus
              placeholder="Name, phone or code"
              onChange={(e) => {
                setText(e.target.value)
                setHighlight(0)
              }}
              onKeyDown={(e) => {
                if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
                  e.preventDefault()
                  const step = e.key === 'ArrowDown' ? 1 : -1
                  setHighlight((h) => (choices.length ? (Math.min(h, choices.length - 1) + step + choices.length) % choices.length : 0))
                } else if (e.key === 'Enter') {
                  e.preventDefault()
                  const typed = text.trim()
                  if (!typed && search && canCounter) {
                    onChoose(null) // cleared the box: the walk-in customer is first
                  } else if (typed !== search || isPlaceholderData) {
                    // The list hasn't caught up with the typing: look up exactly what was typed.
                    void fetchCustomers(queryClient, queryFor(typed)).then((page) => {
                      if (page.results[0]) onChoose(page.results[0].id)
                    })
                  } else if (choices[active]) {
                    choose(choices[active])
                  }
                }
              }}
              className="h-12 w-full rounded-xl bg-white pr-3 pl-11 text-base text-cocoa-900 ring-1 ring-cocoa-900/20 ring-inset placeholder:text-cocoa-500/70 focus:ring-2 focus:ring-gold-500 focus:outline-none"
            />
          </div>
        )}

        <ul className="max-h-[22rem] space-y-1.5 overflow-y-auto" aria-label="Customers">
          {choices.map((choice, i) => {
            const selected =
              choice.kind === 'walk-in' ? current?.is_walk_in === true : current?.id === choice.customer.id && !current.is_walk_in
            return (
              <li key={choice.kind === 'walk-in' ? 'walk-in' : choice.customer.id}>
                <button
                  type="button"
                  onClick={() => choose(choice)}
                  onMouseEnter={() => setHighlight(i)}
                  className={`flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left ring-1 ring-inset ${i === active ? 'bg-cream-100 ring-gold-400' : 'bg-white ring-cocoa-900/10'}`}
                >
                  <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-lg bg-cream-200 text-cocoa-700">
                    {choice.kind === 'walk-in' ? <Store className="size-5" /> : <UserRound className="size-5" />}
                  </span>
                  {choice.kind === 'walk-in' ? (
                    <span className="min-w-0 flex-1">
                      <span className="block font-medium text-cocoa-900">Walk-in customer</span>
                      <span className="block text-sm text-cocoa-600">Counter prices, paid now</span>
                    </span>
                  ) : (
                    <span className="min-w-0 flex-1">
                      <span className="flex flex-wrap items-center gap-2">
                        <span className="font-medium text-cocoa-900">{choice.customer.name}</span>
                        <CreditStatusBadge status={choice.customer.credit_status} />
                      </span>
                      <span className="block text-sm text-cocoa-600">
                        {choice.customer.code} · {choice.customer.phone}
                        {Number(choice.customer.outstanding_balance) > 0 && (
                          <>
                            {' '}
                            · owes <Money value={choice.customer.outstanding_balance} />
                          </>
                        )}
                      </span>
                    </span>
                  )}
                  {selected && <span className="text-xs font-semibold text-gold-600">Current</span>}
                </button>
              </li>
            )
          })}
          {canWholesale && isPending && (
            <li>
              <Skeleton className="h-14 w-full" />
            </li>
          )}
          {canWholesale && !isPending && search && customers.length === 0 && (
            <li className="px-3 py-4 text-center text-sm text-cocoa-600">No active customer matches “{search}”.</li>
          )}
        </ul>
        {!canWholesale && <p className="text-sm text-cocoa-600">You can make counter bills only.</p>}
      </div>
    </Dialog>
  )
}
