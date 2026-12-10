import { beforeEach, describe, expect, it } from 'vitest'

import { addOpenBill, MAX_TABS } from '../../../src/pages/billing/useOpenBills.ts'

const saved = () => JSON.parse(localStorage.getItem('bakery.openBills') ?? 'null') as { tabs: string[]; active: string }

/** The bill tabs open on this PC survive a reload (FRONTEND_PLAN.md page 5). */
describe('open bills on this PC', () => {
  beforeEach(() => localStorage.clear())

  it('adds a resumed bill as the active tab, once', () => {
    expect(addOpenBill('a')).toBe(true)
    expect(addOpenBill('b')).toBe(true)
    expect(addOpenBill('a')).toBe(true)
    expect(saved()).toEqual({ tabs: ['a', 'b'], active: 'a' })
  })

  it(`refuses more than ${MAX_TABS} open bills`, () => {
    for (let i = 0; i < MAX_TABS; i++) expect(addOpenBill(`cart-${i}`)).toBe(true)
    expect(addOpenBill('one-too-many')).toBe(false)
    expect(saved().tabs).toHaveLength(MAX_TABS)
  })

  it('ignores a damaged saved value', () => {
    localStorage.setItem('bakery.openBills', '{not json')
    expect(addOpenBill('x')).toBe(true)
    expect(saved()).toEqual({ tabs: ['x'], active: 'x' })
  })
})
