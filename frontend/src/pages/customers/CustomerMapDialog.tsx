import { MapPin, Navigation } from 'lucide-react'

import type { CustomerListItem } from '../../api/customerTypes.ts'
import Dialog from '../../components/ui/Dialog.tsx'
import { directionsUrl, formatCoordinates } from '../../lib/maps.ts'

/**
 * A customer's location (FRONTEND_PLAN.md §10). The small map needs the shop's
 * own map tiles, which aren't installed yet, so for now the box says so and the
 * address, coordinates and Directions link carry on working.
 */
export default function CustomerMapDialog({ customer, onClose }: { customer: CustomerListItem; onClose: () => void }) {
  const { latitude, longitude } = customer
  return (
    <Dialog open onClose={onClose} title={customer.name} description={customer.address} size="lg">
      <div className="grid aspect-[16/9] place-items-center rounded-xl bg-[repeating-linear-gradient(45deg,var(--color-cream-100),var(--color-cream-100)_12px,var(--color-cream-200)_12px,var(--color-cream-200)_24px)] text-center ring-1 ring-cocoa-900/10">
        <div className="px-6">
          <MapPin aria-hidden className="mx-auto size-8 text-gold-600" />
          <p className="mt-2 font-medium text-cocoa-900">Map not installed yet</p>
          <p className="mt-1 text-sm text-cocoa-600">The small map appears here once the shop&rsquo;s map file is added.</p>
        </div>
      </div>
      {latitude && longitude ? (
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm text-cocoa-700">
            Location <span className="font-medium text-cocoa-900 tabular-nums">{formatCoordinates(latitude, longitude)}</span>
          </p>
          <a
            href={directionsUrl(latitude, longitude, customer.name, customer.map_url)}
            target="_blank"
            rel="noreferrer"
            className="inline-flex h-11 items-center gap-2 rounded-xl bg-cocoa-900 px-4 text-sm font-semibold text-cream-50 hover:bg-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none"
          >
            <Navigation aria-hidden className="size-4" /> Directions
          </a>
        </div>
      ) : (
        <p className="mt-4 text-sm text-cocoa-600">No location saved for this customer.</p>
      )}
    </Dialog>
  )
}
