import { describe, expect, it } from 'vitest'

import { coordinatesFromLink, directionsUrl, insideIndia, isShortShareLink, validCoordinates } from '../../src/lib/maps.ts'

describe('directionsUrl', () => {
  const mapUrl = 'https://www.google.com/maps/search/?api=1&query=12.3,76.6'
  it("opens the phone's own maps app on Android (geo: link)", () => {
    expect(directionsUrl('12.3', '76.6', 'Hotel Sagar', mapUrl, 'Mozilla/5.0 (Linux; Android 14)')).toBe(
      'geo:12.3,76.6?q=12.3,76.6(Hotel%20Sagar)',
    )
  })
  it('uses the map link elsewhere', () => {
    expect(directionsUrl('12.3', '76.6', 'Hotel Sagar', mapUrl, 'Mozilla/5.0 (Windows NT 10.0)')).toBe(mapUrl)
  })
})

describe('reading a pasted location (same rules as the backend)', () => {
  it('finds the coordinates in Google Maps links and plain text', () => {
    const place = 'https://www.google.com/maps/place/Hotel/@12.3080,76.6520,17z/data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d12.308603!4d76.653155'
    expect(coordinatesFromLink(place)).toEqual({ latitude: '12.308603', longitude: '76.653155' }) // the pin wins over the map centre
    expect(coordinatesFromLink('https://www.google.com/maps/search/?api=1&query=12.97,77.59')).toEqual({ latitude: '12.97', longitude: '77.59' })
    expect(coordinatesFromLink('https://www.google.com/maps/@12.9716,77.5946,15z')).toEqual({ latitude: '12.9716', longitude: '77.5946' })
    expect(coordinatesFromLink('12.975526, 77.606934')).toEqual({ latitude: '12.975526', longitude: '77.606934' })
    expect(coordinatesFromLink('https://maps.app.goo.gl/AbC123')).toBeNull()
  })

  it('spots short links, impossible places and places outside India', () => {
    expect(isShortShareLink('https://maps.app.goo.gl/AbC123')).toBe(true)
    expect(isShortShareLink('https://www.google.com/maps/@12.9,77.5,15z')).toBe(false)
    expect([validCoordinates('0', '0'), validCoordinates('91', '10'), validCoordinates('12.3', '76.6')]).toEqual([false, false, true])
    expect([insideIndia('12.3', '76.6'), insideIndia('76.6', '12.3')]).toEqual([true, false])
  })
})
