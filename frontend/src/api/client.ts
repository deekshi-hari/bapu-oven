/**
 * The one way the app talks to the backend (FRONTEND_PLAN.md §2.1, §2.3).
 *
 * Every request:
 *   1. gets the access token from memory (tokenStore) and sends it as
 *      "Authorization: Bearer …" (a token about to expire is refreshed first);
 *   2. on 401 (token expired or revoked) refreshes ONCE and repeats the request;
 *   3. turns the backend's error format {"error": {code, message, details}}
 *      into an ApiError the pages can show.
 *
 * Refreshing is "single-flight": if ten requests find the token expired at the
 * same moment, only ONE refresh call is made and all ten wait for it. Across
 * browser tabs a Web Lock makes tabs take turns, because the server rotates the
 * refresh token and blacklists the old one: two tabs using the same refresh
 * token at once would sign one of them out.
 *
 * Pages don't call this directly: each area has its hooks in src/api/
 * (e.g. dashboard.ts), which call apiFetch.
 */
import { secondsUntilExpiry, tokenStore, type TokenPair } from '../auth/tokenStore.ts'

export const API_BASE = '/api/v1'
const REFRESH_PATH = '/auth/token/refresh/'
const REFRESH_LOCK = 'bakery-token-refresh'
/** Refresh a little early, so a request doesn't reach the server with a dying token. */
const EXPIRY_MARGIN_SECONDS = 30

/** An error reply from the backend, or a network failure (status 0). */
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown>

  constructor(status: number, code: string, message: string, details: Record<string, unknown> = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

/** One page of a list (the backend's pagination). */
export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

/** The session can't continue (no refresh token, or the server refused it): sign in again. */
export class SessionEndedError extends ApiError {
  constructor() {
    super(401, 'SESSION_ENDED', 'Your session ended. Please sign in again.')
    this.name = 'SessionEndedError'
  }
}

let sessionEndedHandler: (() => void) | null = null

/** The auth provider registers what to do when the session ends (go to the login page). */
export function onSessionEnded(handler: (() => void) | null): void {
  sessionEndedHandler = handler
}

// --------------------------------------------------------------------------
// Refreshing the access token
// --------------------------------------------------------------------------
let refreshInFlight: Promise<string> | null = null

/** Get a new access token. Concurrent callers share one refresh. */
export function refreshAccessToken(): Promise<string> {
  refreshInFlight ??= withCrossTabLock(doRefresh).finally(() => {
    refreshInFlight = null
  })
  return refreshInFlight
}

async function withCrossTabLock<T>(work: () => Promise<T>): Promise<T> {
  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined
  return locks ? locks.request(REFRESH_LOCK, work) : work()
}

async function doRefresh(): Promise<string> {
  // Read inside the lock: if another tab refreshed a moment ago, this is its new token.
  const refresh = tokenStore.getRefresh()
  if (!refresh) throw endSession()

  let response: Response
  try {
    response = await fetch(API_BASE + REFRESH_PATH, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
    })
  } catch {
    throw networkError() // server unreachable: keep the tokens, try again later
  }
  // 400/401: the server refused this refresh token (expired, blacklisted, password
  // changed, account deactivated): the session is over. Anything else (e.g. 502
  // while the server restarts) is a temporary problem: keep the tokens.
  if (response.status === 400 || response.status === 401) throw endSession()
  if (!response.ok) throw networkError()

  const pair = (await response.json()) as TokenPair
  tokenStore.setTokens(pair)
  return pair.access
}

function endSession(): SessionEndedError {
  tokenStore.clear()
  sessionEndedHandler?.()
  return new SessionEndedError()
}

function networkError(): ApiError {
  return new ApiError(0, 'SERVER_UNREACHABLE', "Can't reach the shop server.")
}

/** A usable access token: the one in memory, or a fresh one if it's missing or expiring. */
async function currentAccessToken(): Promise<string> {
  const access = tokenStore.getAccess()
  if (access && secondsUntilExpiry(access) > EXPIRY_MARGIN_SECONDS) return access
  return refreshAccessToken()
}

// --------------------------------------------------------------------------
// Requests
// --------------------------------------------------------------------------
export interface ApiRequest {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  body?: unknown
  /** Query string values; empty ones are left out. */
  params?: Record<string, string | number | boolean | null | undefined>
  /** For the few endpoints that work without a login (login itself). */
  anonymous?: boolean
  signal?: AbortSignal
}

/** Call the backend and return the JSON reply (undefined for 204/205). */
export async function apiFetch<T>(path: string, request: ApiRequest = {}): Promise<T> {
  return readReply<T>(await authorizedFetch(path, request))
}

/**
 * Download a file the backend makes (e.g. a CSV export) and save it with the
 * server's file name. Same login handling as apiFetch.
 */
export async function apiDownload(path: string, request: ApiRequest = {}): Promise<string> {
  const response = await authorizedFetch(path, request)
  if (!response.ok) await readReply(response) // throws the server's ApiError
  const disposition = response.headers.get('Content-Disposition') ?? ''
  const filename = /filename="?([^";]+)"?/.exec(disposition)?.[1] ?? 'download'
  const url = URL.createObjectURL(await response.blob())
  const link = Object.assign(document.createElement('a'), { href: url, download: filename })
  document.body.append(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
  return filename
}

/** Send a request with the access token; on 401 refresh once and try again. */
async function authorizedFetch(path: string, request: ApiRequest): Promise<Response> {
  const send = async (token: string | null): Promise<Response> => {
    const headers: Record<string, string> = { Accept: 'application/json' }
    if (request.body !== undefined) headers['Content-Type'] = 'application/json'
    if (token) headers.Authorization = `Bearer ${token}`
    try {
      return await fetch(buildUrl(path, request.params), {
        method: request.method ?? 'GET',
        headers,
        body: request.body === undefined ? undefined : JSON.stringify(request.body),
        signal: request.signal,
      })
    } catch (error) {
      if ((error as Error).name === 'AbortError') throw error
      throw networkError()
    }
  }

  let response = await send(request.anonymous ? null : await currentAccessToken())
  if (response.status === 401 && !request.anonymous) {
    // The token was refused (e.g. expired while the PC slept): refresh once, try again.
    response = await send(await refreshAccessToken())
    if (response.status === 401) throw endSession()
  }
  return response
}

function buildUrl(path: string, params?: ApiRequest['params']): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== '') query.set(key, String(value))
  }
  const qs = query.toString()
  return API_BASE + path + (qs ? `?${qs}` : '')
}

async function readReply<T>(response: Response): Promise<T> {
  if (response.status === 204 || response.status === 205) return undefined as T
  const data: unknown = await response.json().catch(() => null)
  if (response.ok) return data as T
  const error = (data as { error?: { code?: string; message?: string; details?: Record<string, unknown> } } | null)?.error
  throw new ApiError(
    response.status,
    error?.code ?? `HTTP_${response.status}`,
    error?.message ?? 'Something went wrong. Please try again.',
    error?.details ?? {},
  )
}
