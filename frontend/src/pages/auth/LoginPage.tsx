import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Eye, EyeOff, Info, LockKeyhole, LogIn, TriangleAlert, UserRound } from 'lucide-react'
import { Navigate, useLocation, useNavigate } from 'react-router'

import AnimatedLogo from '../../components/brand/AnimatedLogo.tsx'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import TextField from '../../components/ui/TextField.tsx'
import { useAuth } from '../../auth/useAuth.ts'
import { describeProblem, problemFromError, type LoginProblem } from './loginProblems.ts'

const REMEMBERED_USERNAME_KEY = 'bakery.lastUsername'
const LOGO_ALT = "Bapu's Oven: baked with tradition, made with love. Est. 2025"

interface FieldErrors {
  username?: string
  password?: string
}

/**
 * Page 1: Login (FRONTEND_PLAN.md §6.1).
 *
 * Signs in with POST auth/login/ through useAuth().signIn, which stores the
 * tokens (src/auth/tokenStore.ts) and the user. Then it goes back to the page
 * the person wanted, or Home. Server errors become a `LoginProblem`.
 */
export default function LoginPage() {
  const { status, signIn } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const returnTo = (location.state as { from?: string } | null)?.from ?? '/'

  const [username, setUsername] = useState(() => readRememberedUsername())
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(() => readRememberedUsername() !== '')
  const [showPassword, setShowPassword] = useState(false)
  const [capsLockOn, setCapsLockOn] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})
  const [problem, setProblem] = useState<LoginProblem | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [secondsLeft, setSecondsLeft] = useState(0)

  const usernameRef = useRef<HTMLInputElement>(null)
  const passwordRef = useRef<HTMLInputElement>(null)

  // Runs once, on first load: a remembered username means only the password is needed.
  useEffect(() => {
    ;(usernameRef.current?.value ? passwordRef : usernameRef).current?.focus()
  }, [])

  // "Too many tries": count down, then allow signing in again.
  useEffect(() => {
    if (secondsLeft <= 0) return
    const timer = window.setTimeout(() => setSecondsLeft((s) => s - 1), 1000)
    return () => window.clearTimeout(timer)
  }, [secondsLeft])

  function showProblem(next: LoginProblem | null) {
    setProblem(next)
    setSecondsLeft(next?.code === 'THROTTLED' ? next.retryAfterSeconds : 0)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting || secondsLeft > 0) return

    const errors: FieldErrors = {}
    if (!username.trim()) errors.username = 'Enter your username.'
    if (!password) errors.password = 'Enter your password.'
    setFieldErrors(errors)
    if (errors.username || errors.password) {
      ;(errors.username ? usernameRef : passwordRef).current?.focus()
      return
    }

    saveRememberedUsername(remember ? username.trim() : '')
    showProblem(null)
    setSubmitting(true)
    try {
      await signIn(username.trim(), password)
      navigate(returnTo, { replace: true })
    } catch (error) {
      setSubmitting(false)
      setPassword('')
      showProblem(problemFromError(error))
      passwordRef.current?.focus()
    }
  }

  function trackCapsLock(event: KeyboardEvent<HTMLInputElement>) {
    setCapsLockOn(event.getModifierState('CapsLock'))
  }

  // Already signed in (e.g. the back button): go to the app instead.
  if (status === 'signed-in' && !submitting) return <Navigate to={returnTo} replace />

  const problemText = problem ? describeProblem(problem, secondsLeft) : null
  const waiting = secondsLeft > 0

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[1.15fr_1fr]">
      {/* Brand panel (shop PC and large tablets). Its colour is the logo's own background. */}
      <aside className="relative hidden flex-col items-center justify-center overflow-hidden bg-cream-100 bg-[radial-gradient(circle_at_center,var(--color-cream-100)_52%,var(--color-cream-200)_100%)] px-10 py-12 lg:flex">
        <AnimatedLogo label={LOGO_ALT} className="w-full max-w-[30rem]" />
        <div className="logo-after mt-2 flex items-center gap-4 text-cocoa-700">
          <span aria-hidden className="h-px w-12 bg-gradient-to-r from-transparent to-gold-400" />
          <p className="text-xs font-semibold tracking-[0.3em] uppercase">Billing · Credit · Customers</p>
          <span aria-hidden className="h-px w-12 bg-gradient-to-l from-transparent to-gold-400" />
        </div>
      </aside>

      {/* Sign-in side */}
      <main className="flex min-h-dvh flex-col bg-cream-100 px-5 py-8 sm:px-8 lg:border-l lg:border-gold-300/50 lg:bg-cream-50">
        <div className="flex flex-1 flex-col items-center justify-center">
          {/* Phones and small tablets: the logo sits above the form. */}
          <AnimatedLogo label={LOGO_ALT} className="mb-4 w-48 sm:w-60 lg:hidden" />

          <div className="w-full max-w-sm rounded-3xl bg-cream-50 p-6 shadow-xl ring-1 shadow-cocoa-900/5 ring-cocoa-900/5 sm:p-8 lg:max-w-[24rem] lg:bg-transparent lg:p-0 lg:shadow-none lg:ring-0">
            <h1 className="font-display text-3xl font-bold text-cocoa-900 sm:text-4xl">
              Welcome back
            </h1>
            <p className="mt-2 text-cocoa-700">Sign in with your own account to start billing.</p>

            {problemText && (
              <div className="mt-6">
                <Alert tone={problemText.tone} title={problemText.title}>
                  {problemText.message}
                </Alert>
              </div>
            )}

            <form noValidate onSubmit={handleSubmit} className="mt-6 space-y-5">
              <TextField
                ref={usernameRef}
                label="Username"
                name="username"
                autoComplete="username"
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
                placeholder="e.g. ravi"
                icon={<UserRound />}
                value={username}
                error={fieldErrors.username}
                onChange={(e) => {
                  setUsername(e.target.value)
                  if (fieldErrors.username) setFieldErrors((f) => ({ ...f, username: undefined }))
                }}
              />

              <TextField
                ref={passwordRef}
                label="Password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="Your password"
                icon={<LockKeyhole />}
                value={password}
                error={fieldErrors.password}
                hint={
                  capsLockOn ? (
                    <span className="inline-flex items-center gap-1.5 font-medium text-amber-700">
                      <TriangleAlert aria-hidden className="size-4" /> Caps Lock is on
                    </span>
                  ) : undefined
                }
                onKeyDown={trackCapsLock}
                onKeyUp={trackCapsLock}
                onChange={(e) => {
                  setPassword(e.target.value)
                  if (fieldErrors.password) setFieldErrors((f) => ({ ...f, password: undefined }))
                }}
                trailing={
                  <button
                    type="button"
                    onClick={() => setShowPassword((s) => !s)}
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                    aria-pressed={showPassword}
                    className="-mr-1.5 rounded-lg p-1.5 text-cocoa-500 hover:bg-cream-200 hover:text-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none"
                  >
                    {showPassword ? <EyeOff className="size-5" /> : <Eye className="size-5" />}
                  </button>
                }
              />

              <label className="flex items-center gap-2.5 text-sm text-cocoa-800 select-none">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                  className="size-4 rounded accent-cocoa-900"
                />
                Remember my username on this computer
              </label>

              <Button
                type="submit"
                fullWidth
                loading={submitting}
                loadingText="Signing in…"
                disabled={waiting}
                icon={<LogIn aria-hidden className="size-5" />}
              >
                {waiting ? `Try again in ${secondsLeft} s` : 'Sign in'}
              </Button>
            </form>

            <p className="mt-6 flex gap-2 text-sm text-cocoa-600">
              <Info aria-hidden className="mt-0.5 size-4 shrink-0 text-gold-500" />
              <span>Forgot your password? Ask the Owner to reset it.</span>
            </p>
          </div>
        </div>

        <footer className="mt-10 text-center text-xs text-cocoa-600">
          Bapu&rsquo;s Oven · Bakery management
        </footer>
      </main>

    </div>
  )
}

function readRememberedUsername(): string {
  try {
    return localStorage.getItem(REMEMBERED_USERNAME_KEY) ?? ''
  } catch {
    return '' // storage blocked (private mode): just don't remember
  }
}

function saveRememberedUsername(value: string) {
  try {
    if (value) localStorage.setItem(REMEMBERED_USERNAME_KEY, value)
    else localStorage.removeItem(REMEMBERED_USERNAME_KEY)
  } catch {
    // storage blocked: nothing to do
  }
}
