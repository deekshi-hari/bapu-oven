import { describe, expect, it } from 'vitest'

import { ApiError } from '../../../src/api/client.ts'
import { describeProblem, problemFromError } from '../../../src/pages/auth/loginProblems.ts'

describe('problemFromError: the server reply → what the login page shows', () => {
  it('wrong username or password', () => {
    const problem = problemFromError(new ApiError(401, 'INVALID_CREDENTIALS', 'x'))
    expect(describeProblem(problem).title).toBe('Wrong username or password')
  })

  it('locked account, with the unlock time in shop time', () => {
    const problem = problemFromError(
      new ApiError(403, 'ACCOUNT_LOCKED', 'x', { locked_until: '2026-11-22T10:45:00+05:30' }),
    )
    expect(describeProblem(problem).message).toContain('10:45 am')
  })

  it('too many tries, counting down', () => {
    const problem = problemFromError(new ApiError(429, 'THROTTLED', 'x', { retry_after: 42 }))
    expect(problem).toEqual({ code: 'THROTTLED', retryAfterSeconds: 42 })
    expect(describeProblem(problem, 42).message).toBe('Please wait 42 seconds before trying again.')
    expect(describeProblem(problem, 0).message).toBe('You can try again now.')
  })

  it.each([
    new ApiError(0, 'SERVER_UNREACHABLE', 'x'),
    new ApiError(502, 'HTTP_502', 'x'),
  ])('server down or restarting → "Can\'t reach the shop server"', (error) => {
    expect(describeProblem(problemFromError(error)).title).toBe("Can't reach the shop server")
  })

  it("anything else shows the server's own message", () => {
    const problem = problemFromError(new ApiError(400, 'VALIDATION_ERROR', 'Some fields are invalid.'))
    expect(describeProblem(problem)).toMatchObject({ tone: 'error', message: 'Some fields are invalid.' })
  })
})
