/**
 * Shop details used across the app (and printed on bills, FRONTEND_PLAN.md §9)
 * until the backend has a BusinessProfile.
 */
export const SHOP = {
  name: "Bapu's Oven",
  /** All dates and times are shown in shop time, whatever the device's own zone. */
  timeZone: 'Asia/Kolkata',
} as const
