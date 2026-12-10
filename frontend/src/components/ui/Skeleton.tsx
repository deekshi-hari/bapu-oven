/** A grey placeholder shown while data loads. */
export default function Skeleton({ className = '' }: { className?: string }) {
  return <div aria-hidden className={`animate-pulse rounded-lg bg-cream-200/70 ${className}`} />
}
