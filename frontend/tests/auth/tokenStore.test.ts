import { afterEach, describe, expect, it, vi } from 'vitest'

import { REFRESH_TOKEN_KEY, secondsUntilExpiry, tokenStore } from '../../src/auth/tokenStore.ts'
import { fakeJwt } from '../helpers.ts'

afterEach(() => tokenStore.clear())

describe('tokenStore', () => {
  it('keeps the access token in memory only and the refresh token in localStorage', () => {
    tokenStore.setTokens({ access: 'A1', refresh: 'R1' })
    expect(tokenStore.getAccess()).toBe('A1')
    expect(tokenStore.getRefresh()).toBe('R1')
    expect(localStorage.getItem(REFRESH_TOKEN_KEY)).toBe('R1')
    expect(Object.values({ ...localStorage })).not.toContain('A1')
    expect(Object.values({ ...sessionStorage })).not.toContain('A1')
  })

  it('reads the refresh token fresh each time (another tab may have swapped it)', () => {
    tokenStore.setTokens({ access: 'A1', refresh: 'R1' })
    localStorage.setItem(REFRESH_TOKEN_KEY, 'R2-from-another-tab')
    expect(tokenStore.getRefresh()).toBe('R2-from-another-tab')
  })

  it('clear() forgets both', () => {
    tokenStore.setTokens({ access: 'A1', refresh: 'R1' })
    tokenStore.clear()
    expect(tokenStore.getAccess()).toBeNull()
    expect(tokenStore.getRefresh()).toBeNull()
  })

  it('signs this tab out when another tab removes the refresh token', () => {
    tokenStore.setTokens({ access: 'A1', refresh: 'R1' })
    const listener = vi.fn()
    const stop = tokenStore.onSignedOutElsewhere(listener)
    window.dispatchEvent(new StorageEvent('storage', { key: REFRESH_TOKEN_KEY, newValue: null }))
    expect(listener).toHaveBeenCalledOnce()
    expect(tokenStore.getAccess()).toBeNull()
    stop()
  })
})

describe('secondsUntilExpiry', () => {
  it('reads exp from the token', () => {
    const now = Date.UTC(2026, 10, 22, 10, 0, 0)
    expect(secondsUntilExpiry(fakeJwt(now / 1000 + 90), now)).toBe(90)
    expect(secondsUntilExpiry(fakeJwt(now / 1000 - 5), now)).toBe(-5)
  })

  it('treats a malformed token as expired', () => {
    expect(secondsUntilExpiry('not-a-jwt')).toBeLessThan(0)
  })
})
