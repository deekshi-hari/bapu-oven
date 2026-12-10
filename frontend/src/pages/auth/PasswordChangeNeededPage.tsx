import { KeyRound } from 'lucide-react'

import { useAuth } from '../../auth/useAuth.ts'

/**
 * Placeholder for page 2 (forced password change, FRONTEND_PLAN.md §6.1), which
 * is the next page to build. Accounts with a temporary password land here.
 */
export default function PasswordChangeNeededPage() {
  const { user, signOut } = useAuth()
  return (
    <div className="grid min-h-dvh place-items-center bg-cream-100 px-6">
      <div className="max-w-md text-center">
        <KeyRound aria-hidden className="mx-auto size-12 text-gold-500" />
        <h1 className="mt-4 font-display text-2xl font-bold text-cocoa-900">Choose your own password</h1>
        <p className="mt-2 text-cocoa-700">
          {user?.fullName}, you signed in with a temporary password. The screen for choosing your own
          password is coming next. Until then, it can be changed in the API docs (Swagger):
          POST /api/v1/auth/change-password/.
        </p>
        <button
          type="button"
          onClick={() => void signOut()}
          className="mt-6 inline-flex h-11 items-center rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800"
        >
          Sign out
        </button>
      </div>
    </div>
  )
}
