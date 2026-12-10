import { coordinatesFromLink, validCoordinates, type Coordinates } from '../../lib/maps.ts'

export type LocationMethod = 'gps' | 'link' | 'typed'

/** What the person has given so far, by whichever way they chose. */
export interface LocationValue {
  method: LocationMethod
  /** From the GPS or typed. */
  latitude: string
  longitude: string
  /** A pasted Google Maps link or "lat, lng" text (sent as map_link). */
  link: string
  /** GPS accuracy in metres. */
  accuracy: number | null
}

export const NO_LOCATION: LocationValue = { method: 'gps', latitude: '', longitude: '', link: '', accuracy: null }

/** The place this value points to (for the preview), or null. */
export function resolvedPlace(value: LocationValue): Coordinates | null {
  const place = value.method === 'link' ? coordinatesFromLink(value.link) : { latitude: value.latitude.trim(), longitude: value.longitude.trim() }
  return place && validCoordinates(place.latitude, place.longitude) ? place : null
}

/** Has the person given anything at all? */
export function locationGiven(value: LocationValue): boolean {
  return value.method === 'link' ? value.link.trim() !== '' : value.latitude.trim() !== '' || value.longitude.trim() !== ''
}
