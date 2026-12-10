import { describe, expect, it } from 'vitest'

import { formatDate, formatDateTime, formatHour, formatLongDate, formatMoney, formatRupeesShort, formatTime, greeting, plural } from '../../src/lib/format.ts'

describe('formatMoney', () => {
  it.each([
    ['0.00', '₹0.00'],
    ['15.00', '₹15.00'],
    ['154.92', '₹154.92'],
    ['1580.00', '₹1,580.00'],
    ['108000.00', '₹1,08,000.00'],
    ['10800000.50', '₹1,08,00,000.50'],
    ['1234567890.05', '₹1,23,45,67,890.05'],
    ['-154.92', '−₹154.92'],
    ['7', '₹7.00'],
  ])('%s → %s', (amount, shown) => {
    expect(formatMoney(amount)).toBe(shown)
  })

  it('never rounds: it works on the text, not a floating-point number', () => {
    expect(formatMoney('0.10')).toBe('₹0.10')
    expect(formatMoney('99999999999.99')).toBe('₹99,99,99,99,999.99')
  })

  it('can leave out the ₹ sign', () => {
    expect(formatMoney('1580.00', { symbol: false })).toBe('1,580.00')
  })
})

describe('formatRupeesShort (chart axes)', () => {
  it.each([
    [0, '₹0'],
    [950, '₹950'],
    [1500, '₹1.5K'],
    [125000, '₹1.25L'],
    [25000000, '₹2.5Cr'],
  ])('%d → %s', (value, shown) => {
    expect(formatRupeesShort(value)).toBe(shown)
  })
})

describe('plural', () => {
  it('uses the word once for 1', () => {
    expect(plural(1, 'bill')).toBe('1 bill')
    expect(plural(138, 'bill')).toBe('138 bills')
  })
})

describe('dates and times (always shop time, Asia/Kolkata)', () => {
  // 22 Nov 2026, 18:45 UTC = 23 Nov 2026, 00:15 in the shop
  const justAfterMidnightInShop = new Date(Date.UTC(2026, 10, 22, 18, 45))

  it('uses the shop date, whatever the device time zone', () => {
    expect(formatLongDate(justAfterMidnightInShop)).toBe('Monday, 23 November 2026')
  })

  it('greets by shop time', () => {
    expect(greeting(justAfterMidnightInShop)).toBe('Good morning')
    expect(greeting(new Date(Date.UTC(2026, 10, 22, 9, 0)))).toBe('Good afternoon') // 14:30
    expect(greeting(new Date(Date.UTC(2026, 10, 22, 13, 0)))).toBe('Good evening') // 18:30
  })

  it('formats hours', () => {
    expect([0, 7, 12, 15].map(formatHour)).toEqual(['12 am', '7 am', '12 pm', '3 pm'])
  })
})

describe('times and dates for bills', () => {
  it('shows shop time', () => {
    expect(formatTime('2026-11-22T09:38:00Z')).toBe('3:08 pm')
    expect(formatTime('2026-11-22T01:35:00Z')).toBe('7:05 am')
    expect(formatDateTime('2026-11-22T09:38:00Z')).toBe('22 Nov, 3:08 pm')
    expect(formatDate('2026-04-01')).toBe('1 Apr 2026')
  })
})
