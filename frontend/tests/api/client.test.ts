import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError, apiFetch, onSessionEnded, SessionEndedError } from '../../src/api/client.ts'
import { tokenStore } from '../../src/auth/tokenStore.ts'
import { fakeJwt } from '../helpers.ts'

const inMinutes = (m: number) => Math.floor(Date.now() / 1000) + m * 60
const json = (status: number, body: unknown) =>
  new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

let fetchMock: ReturnType<typeof vi.fn>

beforeEach(() => {
  fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
})

afterEach(() => {
  vi.unstubAllGlobals()
  tokenStore.clear()
  onSessionEnded(null)
})

const authHeader = (call: unknown[]) => (call[1] as RequestInit).headers as Record<string, string>

describe('apiFetch', () => {
  it('sends the access token from memory', async () => {
    const access = fakeJwt(inMinutes(20))
    tokenStore.setTokens({ access, refresh: 'R1' })
    fetchMock.mockResolvedValueOnce(json(200, { ok: true }))

    await expect(apiFetch('/sales/outstanding/')).resolves.toEqual({ ok: true })
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/sales/outstanding/')
    expect(authHeader(fetchMock.mock.calls[0]).Authorization).toBe(`Bearer ${access}`)
  })

  it('refreshes first when the access token is missing (e.g. after a page reload)', async () => {
    localStorage.setItem('bakery.refreshToken', 'R1')
    const fresh = fakeJwt(inMinutes(30))
    fetchMock
      .mockResolvedValueOnce(json(200, { access: fresh, refresh: 'R2' })) // refresh
      .mockResolvedValueOnce(json(200, { id: 1 })) // the real call

    await apiFetch('/auth/profile/')
    expect(fetchMock.mock.calls[0][0]).toBe('/api/v1/auth/token/refresh/')
    expect(JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string)).toEqual({ refresh: 'R1' })
    expect(authHeader(fetchMock.mock.calls[1]).Authorization).toBe(`Bearer ${fresh}`)
    expect(tokenStore.getRefresh()).toBe('R2') // the rotated refresh token is kept
  })

  it('makes only ONE refresh call when many requests need it at the same time', async () => {
    tokenStore.setTokens({ access: fakeJwt(inMinutes(-1)), refresh: 'R1' }) // expired
    const fresh = fakeJwt(inMinutes(30))
    fetchMock.mockImplementation(async (url: string) =>
      url.endsWith('/auth/token/refresh/') ? json(200, { access: fresh, refresh: 'R2' }) : json(200, { url }),
    )

    await Promise.all([apiFetch('/a/'), apiFetch('/b/'), apiFetch('/c/')])
    const refreshes = fetchMock.mock.calls.filter(([url]) => String(url).endsWith('/auth/token/refresh/'))
    expect(refreshes).toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledTimes(4)
  })

  it('on 401, refreshes once and repeats the request', async () => {
    tokenStore.setTokens({ access: fakeJwt(inMinutes(20)), refresh: 'R1' }) // looks fine, but revoked
    const fresh = fakeJwt(inMinutes(30))
    fetchMock
      .mockResolvedValueOnce(json(401, { error: { code: 'TOKEN_NOT_VALID', message: 'x', details: {} } }))
      .mockResolvedValueOnce(json(200, { access: fresh, refresh: 'R2' }))
      .mockResolvedValueOnce(json(200, { done: true }))

    await expect(apiFetch('/sales/carts/')).resolves.toEqual({ done: true })
    expect(authHeader(fetchMock.mock.calls[2]).Authorization).toBe(`Bearer ${fresh}`)
  })

  it('ends the session when the server refuses the refresh token', async () => {
    tokenStore.setTokens({ access: fakeJwt(inMinutes(-1)), refresh: 'R-blacklisted' })
    const ended = vi.fn()
    onSessionEnded(ended)
    fetchMock.mockResolvedValueOnce(json(401, { error: { code: 'TOKEN_NOT_VALID' } }))

    await expect(apiFetch('/sales/carts/')).rejects.toBeInstanceOf(SessionEndedError)
    expect(ended).toHaveBeenCalledOnce()
    expect(tokenStore.getRefresh()).toBeNull()
  })

  it('keeps the session when the server fails while refreshing (e.g. restarting)', async () => {
    tokenStore.setTokens({ access: fakeJwt(inMinutes(-1)), refresh: 'R1' })
    const ended = vi.fn()
    onSessionEnded(ended)
    fetchMock.mockResolvedValueOnce(new Response('Bad gateway', { status: 502 }))

    await expect(apiFetch('/sales/carts/')).rejects.toMatchObject({ code: 'SERVER_UNREACHABLE' })
    expect(ended).not.toHaveBeenCalled()
    expect(tokenStore.getRefresh()).toBe('R1')
  })

  it("turns the backend's error format into an ApiError", async () => {
    tokenStore.setTokens({ access: fakeJwt(inMinutes(20)), refresh: 'R1' })
    fetchMock.mockResolvedValueOnce(
      json(409, { error: { code: 'CUSTOMER_HAS_DUES', message: 'Still owes ₹1200.00.', details: { outstanding: '1200.00' } } }),
    )
    const error = await apiFetch('/customers/3/deactivate/', { method: 'POST' }).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 409, code: 'CUSTOMER_HAS_DUES', details: { outstanding: '1200.00' } })
  })

  it('reports an unreachable server without signing out', async () => {
    tokenStore.setTokens({ access: fakeJwt(inMinutes(20)), refresh: 'R1' })
    fetchMock.mockRejectedValueOnce(new TypeError('Failed to fetch'))
    await expect(apiFetch('/health/')).rejects.toMatchObject({ status: 0, code: 'SERVER_UNREACHABLE' })
    expect(tokenStore.getRefresh()).toBe('R1')
  })
})
