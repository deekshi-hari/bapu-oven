/**
 * What can go wrong when signing in, and how each case is shown.
 *
 * The codes are the backend's error codes (BACKEND_PLAN.md → F1.9);
 * `problemFromError` turns the server's reply into one of these.
 */
import { ApiError } from '../../api/client.ts'

export type LoginProblem =
  | { code: 'INVALID_CREDENTIALS' }
  | { code: 'ACCOUNT_LOCKED'; lockedUntil: Date }
  | { code: 'THROTTLED'; retryAfterSeconds: number }
  | { code: 'SERVER_UNREACHABLE' }
  | { code: 'UNEXPECTED'; message: string }

export type Tone = 'error' | 'warning' | 'info'

export interface ProblemText {
  tone: Tone
  title: string
  message: string
}

const timeFormat = new Intl.DateTimeFormat('en-IN', {
  hour: 'numeric',
  minute: '2-digit',
  hour12: true,
  timeZone: 'Asia/Kolkata', // shop time, whatever the PC's clock zone is
})

/** The title and message for a problem. `secondsLeft` is the live throttle countdown. */
export function describeProblem(problem: LoginProblem, secondsLeft = 0): ProblemText {
  switch (problem.code) {
    case 'INVALID_CREDENTIALS':
      return {
        tone: 'error',
        title: 'Wrong username or password',
        message: 'Check both and try again. Capital letters matter in passwords.',
      }
    case 'ACCOUNT_LOCKED':
      return {
        tone: 'error',
        title: 'This account is locked',
        message:
          'Too many wrong passwords in a row. Try again after ' +
          `${timeFormat.format(problem.lockedUntil).toLowerCase()}, or ask the Owner to unlock it.`,
      }
    case 'THROTTLED':
      return {
        tone: 'warning',
        title: 'Too many tries from this computer',
        message:
          secondsLeft > 0
            ? `Please wait ${secondsLeft} second${secondsLeft === 1 ? '' : 's'} before trying again.`
            : 'You can try again now.',
      }
    case 'UNEXPECTED':
      return { tone: 'error', title: "Couldn't sign in", message: problem.message }
    case 'SERVER_UNREACHABLE':
      return {
        tone: 'error',
        title: "Can't reach the shop server",
        message: 'Check that the shop computer is switched on and connected, then try again.',
      }
  }
}

/** Turn what the server (or the network) answered into a sign-in problem. */
export function problemFromError(error: unknown): LoginProblem {
  if (error instanceof ApiError) {
    switch (error.code) {
      case 'INVALID_CREDENTIALS':
        return { code: 'INVALID_CREDENTIALS' }
      case 'ACCOUNT_LOCKED': {
        const until = new Date(String(error.details.locked_until ?? ''))
        return { code: 'ACCOUNT_LOCKED', lockedUntil: Number.isNaN(until.getTime()) ? new Date() : until }
      }
      case 'THROTTLED':
        return { code: 'THROTTLED', retryAfterSeconds: Number(error.details.retry_after) || 60 }
      case 'SERVER_UNREACHABLE':
        return { code: 'SERVER_UNREACHABLE' }
    }
    if (error.status >= 500) return { code: 'SERVER_UNREACHABLE' }
    return { code: 'UNEXPECTED', message: error.message }
  }
  return { code: 'UNEXPECTED', message: 'Something went wrong. Please try again.' }
}
