import { RefreshCw, WifiOff } from 'lucide-react'

import { useAuth } from '../../auth/useAuth.ts'

/** A saved session exists, but the shop server doesn't answer: try again or sign out. */
export default function ServerUnreachablePage() {
  const { retry, signOut } = useAuth()
  return (
    <div className="grid min-h-dvh place-items-center bg-cream-100 px-6">
      <div className="max-w-md text-center">
        <WifiOff aria-hidden className="mx-auto size-12 text-overdue" />
        <h1 className="mt-4 font-display text-2xl font-bold text-cocoa-900">Can&rsquo;t reach the shop server</h1>
        <p className="mt-2 text-cocoa-700">
          Check that the shop computer is switched on and connected, then try again.
        </p>
        <div className="mt-6 flex justify-center gap-3">
          <button
            type="button"
            onClick={retry}
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none"
          >
            <RefreshCw aria-hidden className="size-4" /> Try again
          </button>
          <button
            type="button"
            onClick={() => void signOut()}
            className="inline-flex h-11 items-center rounded-xl bg-white px-5 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 hover:bg-cream-200"
          >
            Sign out
          </button>
        </div>
      </div>
    </div>
  )
}
