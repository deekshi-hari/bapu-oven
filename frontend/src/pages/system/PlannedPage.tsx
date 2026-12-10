import { Construction } from 'lucide-react'
import { Link } from 'react-router'

/** A page that is planned but not built yet (its number in FRONTEND_PLAN.md §5). */
export default function PlannedPage({ page, title }: { page: number; title: string }) {
  return (
    <div className="mx-auto max-w-lg py-16 text-center">
      <Construction aria-hidden className="mx-auto size-12 text-gold-500" />
      <h1 className="mt-4 font-display text-2xl font-bold text-cocoa-900">{title}</h1>
      <p className="mt-2 text-cocoa-700">
        This page is planned (page {page} in the frontend plan) and will be built soon.
      </p>
      <Link to="/" className="mt-6 inline-flex h-11 items-center rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800">
        Go to Home
      </Link>
    </div>
  )
}
