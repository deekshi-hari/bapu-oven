/**
 * Exact money and quantity arithmetic on the API's text values, for the few
 * places the screen must work something out before the server answers (the
 * weight dialog's line amount, the change to give back) and for the sample
 * data. Amounts are whole paise and quantities whole thousandths, so nothing
 * is lost to floating point; rounding is "half up" like the backend's q2().
 */

/** "154.92" → 15492 paise. */
export function toPaise(amount: string): number {
  return scaled(amount, 2)
}

/** 15492 → "154.92"; −50 → "-0.50". */
export function fromPaise(paise: number): string {
  return unscaled(paise, 2)
}

/** "0.347" → 347 thousandths. */
export function toMilli(quantity: string): number {
  return scaled(quantity, 3)
}

/** 347 → "0.347". */
export function fromMilli(milli: number): string {
  return unscaled(milli, 3)
}

/** a ÷ b rounded half up (away from zero at .5), for whole numbers; b > 0. */
export function divRound(a: number, b: number): number {
  const sign = a < 0 ? -1 : 1
  const abs = Math.abs(a)
  return sign * Math.floor((2 * abs + b) / (2 * b))
}

/** Line amount = quantity × unit price, to the paisa (0.347 kg × ₹360 = ₹124.92). */
export function lineAmount(quantity: string, unitPrice: string): string {
  return fromPaise(divRound(toMilli(quantity) * toPaise(unitPrice), 1000))
}

/** Is `text` a plain positive or zero number with at most `places` decimals? */
export function isDecimal(text: string, places: number): boolean {
  const pattern = places > 0 ? new RegExp(`^\\d+(\\.\\d{0,${places}})?$`) : /^\d+$/
  return pattern.test(text.trim())
}

function scaled(text: string, places: number): number {
  const t = text.trim()
  const negative = t.startsWith('-')
  const [whole = '0', fraction = ''] = t.replace(/^[-+]/, '').split('.')
  if (!/^\d*$/.test(whole) || !/^\d*$/.test(fraction)) throw new Error(`Not a number: ${text}`)
  const digits = fraction.padEnd(places, '0')
  let value = Number(whole || '0') * 10 ** places + Number(digits.slice(0, places) || '0')
  // More decimals than kept: round half up on the first dropped digit.
  if (digits.length > places && Number(digits[places]) >= 5) value += 1
  return negative ? -value : value
}

function unscaled(value: number, places: number): string {
  const negative = value < 0
  const abs = Math.abs(Math.round(value))
  const factor = 10 ** places
  const text = `${Math.floor(abs / factor)}.${String(abs % factor).padStart(places, '0')}`
  return negative && abs !== 0 ? `-${text}` : text
}
