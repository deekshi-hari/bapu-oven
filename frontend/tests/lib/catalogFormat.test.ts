import { describe, expect, it } from 'vitest'

import { formatPackWeight, formatUnitPrice, soldByLabel } from '../../src/lib/catalogFormat.ts'
import { fieldErrorsFrom } from '../../src/lib/errors.ts'
import { ApiError } from '../../src/api/client.ts'

describe('catalogue formatting', () => {
  it.each([
    ['0.250', '250 g'],
    ['0.500', '500 g'],
    ['1.000', '1 kg'],
    ['1.500', '1.5 kg'],
  ])('pack weight %s → %s', (kg, shown) => expect(formatPackWeight(kg)).toBe(shown))

  it('prices per unit', () => {
    expect(formatUnitPrice('480.00', true, 'kg')).toBe('₹480.00 / kg')
    expect(formatUnitPrice(null, false, 'pcs')).toBe('Not sold')
  })

  it("takes the first message of each field from the server's details", () => {
    const error = new ApiError(400, 'PRICE_REQUIRED', 'A price is missing.', {
      retail_price: ['A product sold at the counter needs a retail price.'],
      count: 3,
    })
    expect(fieldErrorsFrom(error)).toEqual({ retail_price: 'A product sold at the counter needs a retail price.' })
  })
})

describe('soldByLabel: works for any unit the shop creates, not only PCS and KG', () => {
  it.each([
    [{ name: 'Pieces', symbol: 'pcs', allow_decimal: false }, 'Pieces (pcs)'],
    [{ name: 'Kilogram', symbol: 'kg', allow_decimal: true }, 'Weight (kg)'],
    [{ name: 'Grams', symbol: 'g', allow_decimal: true }, 'Weight (g)'],
    [{ name: 'Box', symbol: 'box', allow_decimal: false }, 'Box (box)'],
  ])('%o → %s', (unit, label) => expect(soldByLabel(unit)).toBe(label))
})
