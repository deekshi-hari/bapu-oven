import { Link } from 'react-router'

import logo from '../assets/brand/bapus-oven-logo.webp'
import { SHOP } from '../config/shop.ts'
import NavList from './NavList.tsx'

/** The shop's name and the menu, on a chocolate background (desktop). */
export default function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <div className="flex h-full flex-col bg-sidebar text-cream-100">
      <Link
        to="/"
        onClick={onNavigate}
        className="flex items-center gap-3 px-5 pt-4 pb-4 focus-visible:outline-none"
      >
        <img src={logo} alt="" className="size-12 shrink-0" draggable={false} />
        <span>
          <span className="block font-display text-xl leading-tight font-bold text-cream-50">{SHOP.name}</span>
          <span className="block text-[10px] tracking-[0.14em] whitespace-nowrap text-gold-300 uppercase">Bakery management</span>
        </span>
      </Link>
      {/* The menu scrolls only if the window is very short (or zoomed in); its slim
          scrollbar shows only while the mouse is over the sidebar (index.css). */}
      <div className="sidebar-scroll min-h-0 flex-1 overflow-x-hidden overflow-y-auto px-3 pb-4">
        <NavList onNavigate={onNavigate} />
      </div>
    </div>
  )
}
