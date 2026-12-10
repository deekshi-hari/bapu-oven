import { ChevronLeft, ChevronRight } from 'lucide-react'

/** "Showing 51–100 of 124" with Previous / Next. Hidden when everything fits on one page. */
export default function Pagination({
  page,
  pageSize,
  count,
  onPage,
}: {
  page: number
  pageSize: number
  count: number
  onPage: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(count / pageSize))
  if (pages <= 1) return null
  const first = (page - 1) * pageSize + 1
  const last = Math.min(count, page * pageSize)
  const button =
    'inline-flex h-10 items-center gap-1 rounded-xl px-3 text-sm font-medium text-cocoa-800 ring-1 ring-cocoa-900/15 hover:bg-cream-100 disabled:opacity-40 disabled:hover:bg-transparent'
  return (
    <nav aria-label="Pages" className="flex items-center justify-between gap-3 text-sm text-cocoa-700">
      <p>
        Showing <span className="font-medium">{first}</span>–<span className="font-medium">{last}</span> of{' '}
        <span className="font-medium">{count}</span>
      </p>
      <div className="flex gap-2">
        <button type="button" className={button} disabled={page <= 1} onClick={() => onPage(page - 1)}>
          <ChevronLeft aria-hidden className="size-4" /> Previous
        </button>
        <button type="button" className={button} disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next <ChevronRight aria-hidden className="size-4" />
        </button>
      </div>
    </nav>
  )
}
