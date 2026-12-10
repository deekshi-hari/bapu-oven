import { RefreshCw } from 'lucide-react'

import { ApiError } from '../../api/client.ts'

/** "Couldn't load …" with a Try again button, inside a card. */
export default function LoadError({ what, error, onRetry }: { what: string; error: unknown; onRetry: () => void }) {
  const message =
    error instanceof ApiError && error.code === 'SERVER_UNREACHABLE'
      ? "Can't reach the shop server."
      : 'Something went wrong.'
  return (
    <div role="alert" className="flex flex-col items-start gap-3 rounded-xl bg-red-50 p-4 text-sm text-red-900 ring-1 ring-red-200 ring-inset">
      <p>
        <span className="font-semibold">Couldn&rsquo;t load {what}.</span> {message}
      </p>
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex items-center gap-1.5 rounded-lg bg-white px-3 py-1.5 font-medium text-red-800 ring-1 ring-red-200 hover:bg-red-100 focus-visible:ring-2 focus-visible:ring-red-500 focus-visible:outline-none"
      >
        <RefreshCw aria-hidden className="size-4" /> Try again
      </button>
    </div>
  )
}
