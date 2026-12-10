import { describe, expect, it } from 'vitest'

import { formatQuantity, parseWeight, paymentLook } from '../../src/lib/billingFormat.ts'
import { presetRange } from '../../src/lib/dateRanges.ts'
import { lineAmount, toPaise, fromPaise, divRound } from '../../src/lib/decimal.ts'

const KG = { code: 'KG', symbol: 'kg', decimal_places: 3 }
const G = { code: 'G', symbol: 'g', decimal_places: 2 }

describe('parseWeight', () => {
  it('reads kg or grams for a product sold by the kg', () => {
    expect(parseWeight('0.347', KG)).toEqual({ quantity: '0.347' })
    expect(parseWeight('347 g', KG)).toEqual({ quantity: '0.347' })
    expect(parseWeight('347g', KG)).toEqual({ quantity: '0.347' })
    expect(parseWeight('1.2 kg', KG)).toEqual({ quantity: '1.200' })
    expect(parseWeight('.5', KG)).toEqual({ quantity: '0.500' })
  })

  it('reads grams or kg for a product sold by the gram', () => {
    expect(parseWeight('350', G)).toEqual({ quantity: '350.00' })
    expect(parseWeight('0.35 kg', G)).toEqual({ quantity: '350.00' })
  })

  it('refuses what the unit can’t hold', () => {
    expect(parseWeight('0.3475', KG)).toHaveProperty('error')
    expect(parseWeight('347.5 g', KG)).toHaveProperty('error')
    expect(parseWeight('0', KG)).toHaveProperty('error')
    expect(parseWeight('abc', KG)).toHaveProperty('error')
  })
})

describe('formatQuantity', () => {
  it('drops the trailing zeros', () => {
    expect(formatQuantity('2.000', 'pcs')).toBe('2 pcs')
    expect(formatQuantity('0.347', 'kg')).toBe('0.347 kg')
    expect(formatQuantity('0.500', 'kg')).toBe('0.5 kg')
    expect(formatQuantity('1200.000', 'pcs')).toBe('1,200 pcs')
  })
})

describe('decimal money', () => {
  it('works in whole paise, half up like the backend', () => {
    expect(lineAmount('0.347', '360.00')).toBe('124.92')
    expect(lineAmount('0.125', '10.00')).toBe('1.25')
    expect(lineAmount('0.001', '5.00')).toBe('0.01') // 0.005 → 0.01 (half up)
    expect([toPaise('154.92'), fromPaise(15492), fromPaise(-50)]).toEqual([15492, '154.92', '-0.50'])
    expect(divRound(-5, 2)).toBe(-3)
  })
})

describe('paymentLook', () => {
  const date = (iso: string) => iso.slice(5)
  it('names the payment in words', () => {
    const base = { status: 'FINALIZED' as const, due_date: '2026-11-23', is_overdue: false }
    expect(paymentLook({ ...base, payment_status: 'PAID', payment_mode: 'UPI' }, date).label).toBe('Paid · UPI')
    expect(paymentLook({ ...base, payment_status: 'CREDIT', payment_mode: null }, date).label).toBe('Credit · due 11-23')
    expect(paymentLook({ ...base, payment_status: 'CREDIT', payment_mode: null, is_overdue: true }, date).label).toBe('Overdue')
  })
})

describe('presetRange', () => {
  it('works out the dates from today', () => {
    expect(presetRange('week', '2026-11-22')).toEqual({ from: '2026-11-16', to: '2026-11-22' }) // Sunday → Monday before
    expect(presetRange('month', '2026-11-22')).toEqual({ from: '2026-11-01', to: '2026-11-22' })
    expect(presetRange('fy', '2027-02-10')).toEqual({ from: '2026-04-01', to: '2027-02-10' })
    expect(presetRange('yesterday', '2026-11-01')).toEqual({ from: '2026-10-31', to: '2026-10-31' })
  })
})
