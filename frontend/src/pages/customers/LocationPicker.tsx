import { useState, type ReactNode } from 'react'
import { ArrowLeftRight, ExternalLink, Keyboard, Link2, LoaderCircle, LocateFixed, MapPin, TriangleAlert } from 'lucide-react'

import TextField from '../../components/ui/TextField.tsx'
import { coordinatesFromLink, googleMapsLink, insideIndia, isShortShareLink, type Coordinates } from '../../lib/maps.ts'
import { resolvedPlace, type LocationMethod, type LocationValue } from './locationValue.ts'

const METHODS: { method: LocationMethod; label: string; short: string; icon: ReactNode }[] = [
  { method: 'gps', label: 'Use my current location', short: 'Current location', icon: <LocateFixed aria-hidden className="size-5" /> },
  { method: 'link', label: 'Paste a Google Maps link', short: 'Paste a link', icon: <Link2 aria-hidden className="size-5" /> },
  { method: 'typed', label: 'Type the coordinates', short: 'Type numbers', icon: <Keyboard aria-hidden className="size-5" /> },
]

type GpsState = { status: 'idle' } | { status: 'reading' } | { status: 'failed'; message: string }

/**
 * The map location, three ways (FRONTEND_PLAN.md page 15): the phone's GPS when
 * standing at the customer's shop (the usual way), a pasted Google Maps link,
 * or typed latitude and longitude. The chosen place is previewed with its
 * numbers and a link to look at it in Google Maps before saving.
 */
export default function LocationPicker({
  value,
  onChange,
  error,
}: {
  value: LocationValue
  onChange: (value: LocationValue) => void
  /** The server's message about the location, shown in this section. */
  error?: string
}) {
  const [gps, setGps] = useState<GpsState>({ status: 'idle' })
  const set = (changes: Partial<LocationValue>) => onChange({ ...value, ...changes })
  const place = resolvedPlace(value)

  function readGps() {
    if (!window.isSecureContext || !('geolocation' in navigator)) {
      setGps({
        status: 'failed',
        message:
          'This browser can only read the location over a secure (https) connection to the shop server. Paste a link or type the coordinates instead.',
      })
      return
    }
    setGps({ status: 'reading' })
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setGps({ status: 'idle' })
        onChange({
          ...value,
          method: 'gps',
          latitude: position.coords.latitude.toFixed(6),
          longitude: position.coords.longitude.toFixed(6),
          accuracy: Math.round(position.coords.accuracy),
        })
      },
      (failure) => {
        const message =
          failure.code === failure.PERMISSION_DENIED
            ? 'The location permission was refused. Allow it for this site in the browser settings, or use another way.'
            : failure.code === failure.TIMEOUT
              ? 'The phone took too long to find the location. Step outside or near a window and try again.'
              : 'The location is not available right now. Check that location (GPS) is switched on.'
        setGps({ status: 'failed', message })
      },
      { enableHighAccuracy: true, timeout: 20000, maximumAge: 0 },
    )
  }

  return (
    <div className="space-y-4">
      <div role="radiogroup" aria-label="How to give the location" className="grid gap-2 sm:grid-cols-3">
        {METHODS.map((m) => {
          const on = value.method === m.method
          return (
            <button
              key={m.method}
              type="button"
              role="radio"
              aria-checked={on}
              onClick={() => set({ method: m.method })}
              className={`flex h-12 items-center justify-center gap-2 rounded-xl px-3 text-sm font-semibold ring-1 ring-inset ${on ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-800 ring-cocoa-900/15 hover:bg-cream-100'}`}
            >
              {m.icon}
              <span className="sm:hidden lg:inline">{m.label}</span>
              <span className="hidden sm:inline lg:hidden">{m.short}</span>
            </button>
          )
        })}
      </div>

      {value.method === 'gps' && (
        <div className="space-y-2">
          <p className="text-sm text-cocoa-700">Stand at the customer’s shop and press the button. The phone asks once for permission.</p>
          <button
            type="button"
            onClick={readGps}
            disabled={gps.status === 'reading'}
            className="inline-flex h-12 items-center gap-2 rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800 disabled:opacity-60"
          >
            {gps.status === 'reading' ? <LoaderCircle aria-hidden className="size-5 animate-spin" /> : <LocateFixed aria-hidden className="size-5" />}
            {gps.status === 'reading' ? 'Finding the location…' : value.latitude ? 'Read the location again' : 'Read my location now'}
          </button>
          {gps.status === 'failed' && (
            <p className="flex items-start gap-2 text-sm font-medium text-red-700" role="alert">
              <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" /> {gps.message}
            </p>
          )}
        </div>
      )}

      {value.method === 'link' && (
        <TextField
          label="Google Maps link or coordinates"
          value={value.link}
          onChange={(e) => set({ link: e.target.value })}
          placeholder="https://www.google.com/maps/… or 12.975526, 77.606934"
          autoComplete="off"
          error={
            isShortShareLink(value.link)
              ? 'Short share links (maps.app.goo.gl) don’t contain the place. In Google Maps, long-press the place and copy the numbers shown, or copy the full link from the browser’s address bar.'
              : value.link.trim() && !coordinatesFromLink(value.link)
                ? 'No coordinates found in this. Paste the full link from the address bar, or the numbers Google Maps shows when you long-press a place.'
                : undefined
          }
          hint="Copy the link from the browser’s address bar, or long-press the place in Google Maps and copy the numbers."
        />
      )}

      {value.method === 'typed' && (
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField
            label="Latitude"
            value={value.latitude}
            inputMode="decimal"
            autoComplete="off"
            placeholder="12.975526"
            hint="Between 6 and 38 in India."
            onChange={(e) => {
              // "12.975526, 77.606934" pasted into one box: split it.
              const both = coordinatesFromLink(e.target.value)
              if (both && e.target.value.includes(',')) set({ latitude: both.latitude, longitude: both.longitude, accuracy: null })
              else set({ latitude: e.target.value, accuracy: null })
            }}
          />
          <TextField
            label="Longitude"
            value={value.longitude}
            inputMode="decimal"
            autoComplete="off"
            placeholder="77.606934"
            hint="Between 68 and 98 in India."
            onChange={(e) => set({ longitude: e.target.value, accuracy: null })}
          />
        </div>
      )}

      {error && (
        <p className="flex items-start gap-2 rounded-xl bg-red-50 px-4 py-3 text-sm font-medium text-red-800 ring-1 ring-red-200" role="alert">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0" /> {error}
        </p>
      )}

      <Preview
        place={place}
        accuracy={value.method === 'gps' ? value.accuracy : null}
        onSwap={
          place && !insideIndia(place.latitude, place.longitude) && insideIndia(place.longitude, place.latitude)
            ? () => onChange({ ...value, method: 'typed', latitude: place.longitude, longitude: place.latitude, accuracy: null })
            : undefined
        }
      />
    </div>
  )
}

/**
 * Where the chosen place is. The small map needs the shop's own map file,
 * which isn't installed yet (FRONTEND_PLAN.md §10); until then the numbers and
 * a link to look at the place in Google Maps let the person check it.
 */
function Preview({ place, accuracy, onSwap }: { place: Coordinates | null; accuracy: number | null; onSwap?: () => void }) {
  if (!place) {
    return (
      <div className="grid h-32 place-items-center rounded-xl border border-dashed border-cocoa-900/15 text-center text-sm text-cocoa-600">
        <p className="px-6">
          <MapPin aria-hidden className="mx-auto mb-1 size-6 text-gold-500" />
          No location yet.
        </p>
      </div>
    )
  }
  const outside = !insideIndia(place.latitude, place.longitude)
  return (
    <div className="space-y-3 rounded-xl bg-cream-100 p-4 ring-1 ring-gold-300/70 ring-inset">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm text-cocoa-700">The pin goes here</p>
          <p className="font-mono text-lg font-semibold text-cocoa-900">
            {place.latitude}, {place.longitude}
          </p>
          {accuracy !== null && <p className="text-sm text-cocoa-600">Accurate to about ± {accuracy} m</p>}
        </div>
        <a
          href={googleMapsLink(place.latitude, place.longitude)}
          target="_blank"
          rel="noreferrer"
          className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-50"
        >
          <ExternalLink aria-hidden className="size-4" /> Check on Google Maps
        </a>
      </div>
      {outside && (
        <p className="flex flex-wrap items-center gap-2 text-sm font-medium text-amber-900">
          <TriangleAlert aria-hidden className="size-4 shrink-0" /> This place is outside India. Are latitude and longitude the wrong way round?
          {onSwap && (
            <button type="button" onClick={onSwap} className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1 text-cocoa-900 ring-1 ring-cocoa-900/15">
              <ArrowLeftRight aria-hidden className="size-3.5" /> Swap them
            </button>
          )}
        </p>
      )}
      <p className="text-xs text-cocoa-600">The small map shows here once the shop’s map file is installed.</p>
    </div>
  )
}
