import { ApiError } from '../api/client.ts'

/**
 * The server's field errors ({"name": ["… already used."]}) as one message per
 * field, for showing under form fields. Non-field details are left out.
 */
export function fieldErrorsFrom(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {}
  const out: Record<string, string> = {}
  for (const [field, value] of Object.entries(error.details)) {
    if (Array.isArray(value) && typeof value[0] === 'string') out[field] = value[0]
  }
  return out
}

/** A sentence to show for any error (the server's message, or a plain fallback). */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'SERVER_UNREACHABLE') return "Can't reach the shop server. Please try again."
    return error.message
  }
  return 'Something went wrong. Please try again.'
}
