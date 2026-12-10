import { ShieldCheck } from 'lucide-react'
import { Link } from 'react-router'

/** Page 30: shown when the person's role doesn't include this page. */
export default function NotAllowedPage() {
  return (
    <div className="mx-auto max-w-lg py-16 text-center">
      <ShieldCheck aria-hidden className="mx-auto size-12 text-gold-500" />
      <h1 className="mt-4 font-display text-2xl font-bold text-cocoa-900">You don&rsquo;t have access to this page</h1>
      <p className="mt-2 text-cocoa-700">Your role doesn&rsquo;t include it. If you need it, ask the Owner.</p>
      <Link to="/" className="mt-6 inline-flex h-11 items-center rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800">
        Go to Home
      </Link>
    </div>
  )
}
