import { Link } from 'react-router'

/** Page 30: an address that doesn't exist. */
export default function NotFoundPage() {
  return (
    <div className="mx-auto max-w-lg py-16 text-center">
      <p className="font-display text-5xl font-bold text-gold-500">404</p>
      <h1 className="mt-3 font-display text-2xl font-bold text-cocoa-900">Page not found</h1>
      <p className="mt-2 text-cocoa-700">The address may be mistyped, or the page has moved.</p>
      <Link to="/" className="mt-6 inline-flex h-11 items-center rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800">
        Go to Home
      </Link>
    </div>
  )
}
