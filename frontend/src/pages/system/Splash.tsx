import logo from '../../assets/brand/bapus-oven-logo.webp'

/** Shown for a moment while the app starts (checking a saved session, loading a page). */
export default function Splash() {
  return (
    <div className="grid min-h-dvh place-items-center bg-cream-100" role="status" aria-label="Loading">
      <img src={logo} alt="" className="size-40 animate-pulse select-none" draggable={false} />
    </div>
  )
}
