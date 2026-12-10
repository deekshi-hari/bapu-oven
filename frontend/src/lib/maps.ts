/**
 * Map links (FRONTEND_PLAN.md §10). No map service is called: these are plain
 * links that open the person's own maps app.
 */

/**
 * "Directions" for a customer: on Android a geo: link, so whichever maps app is
 * installed can answer (Google Maps, OsmAnd, Organic Maps …); elsewhere the
 * backend's `map_url` (Google Maps in the browser).
 */
export function directionsUrl(
  latitude: string,
  longitude: string,
  label: string,
  mapUrl: string | null,
  userAgent: string = typeof navigator === 'undefined' ? '' : navigator.userAgent,
): string {
  if (/Android/i.test(userAgent)) return `geo:${latitude},${longitude}?q=${latitude},${longitude}(${encodeURIComponent(label)})`
  return mapUrl ?? `https://www.google.com/maps/search/?api=1&query=${latitude},${longitude}`
}

/** "12.308603, 76.653155" */
export function formatCoordinates(latitude: string, longitude: string): string {
  return `${latitude}, ${longitude}`
}

// --- Reading a location the person pasted or typed ------------------------------
// The same patterns as the backend (parties/services.py _coordinates_from_link),
// most precise first. Used to preview the place before saving; the server
// reads the link again and has the final word.
const NUMBER = String.raw`(-?\d{1,3}(?:\.\d+)?)`
const COMMA = String.raw`[\s+]*,[\s+]*`
const LINK_PATTERNS = [
  new RegExp(String.raw`!3d` + NUMBER + String.raw`!4d` + NUMBER),
  new RegExp(String.raw`[?&](?:q|query|ll|center|destination|daddr)=(?:loc:)?` + NUMBER + COMMA + NUMBER),
  new RegExp('@' + NUMBER + ',' + NUMBER),
  new RegExp(String.raw`^\s*\(?\s*` + NUMBER + COMMA + NUMBER + String.raw`\s*\)?\s*$`),
]

export interface Coordinates {
  latitude: string
  longitude: string
}

/** Latitude and longitude from a Google Maps link or "12.975526, 77.606934" text, or null. */
export function coordinatesFromLink(text: string): Coordinates | null {
  let decoded = text.trim()
  try {
    decoded = decodeURIComponent(decoded)
  } catch {
    // keep the text as typed
  }
  for (const pattern of LINK_PATTERNS) {
    const match = pattern.exec(decoded)
    if (match) return { latitude: match[1], longitude: match[2] }
  }
  return null
}

/** Short share links (maps.app.goo.gl/…, goo.gl/maps/…) don't contain the coordinates. */
export function isShortShareLink(text: string): boolean {
  return /(^|\/\/)(maps\.app\.goo\.gl|goo\.gl\/maps)\//i.test(text.trim())
}

/** Is this a real place on Earth (in range, and not 0, 0)? */
export function validCoordinates(latitude: string, longitude: string): boolean {
  const lat = Number(latitude)
  const lng = Number(longitude)
  if (latitude.trim() === '' || longitude.trim() === '' || !Number.isFinite(lat) || !Number.isFinite(lng)) return false
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) return false
  return !(lat === 0 && lng === 0)
}

/** The backend's "inside India" box (LOCATION_OUTSIDE_INDIA is warned outside it). */
export function insideIndia(latitude: string, longitude: string): boolean {
  const lat = Number(latitude)
  const lng = Number(longitude)
  return lat >= 6 && lat <= 38 && lng >= 68 && lng <= 98
}

/** Google's plain link to look at a place (no Google service is called by the app). */
export function googleMapsLink(latitude: string, longitude: string): string {
  return `https://www.google.com/maps/search/?api=1&query=${latitude},${longitude}`
}
