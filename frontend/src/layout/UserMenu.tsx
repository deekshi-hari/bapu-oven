import { Menu, MenuButton, MenuItem, MenuItems, MenuSeparator } from '@headlessui/react'
import { ChevronDown, LogOut, Printer, UserRound } from 'lucide-react'
import { Link } from 'react-router'

import { useAuth } from '../auth/useAuth.ts'

const ITEM =
  'flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm text-cocoa-800 data-disabled:opacity-50 data-focus:bg-cream-100'

/** The person's name and role, with My profile, Print settings and Sign out. */
export default function UserMenu() {
  const { user, signOut } = useAuth()
  if (!user) return null
  const initials = user.fullName
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  return (
    <Menu>
      <MenuButton className="flex items-center gap-2.5 rounded-xl py-1 pr-2 pl-1 hover:bg-cream-100 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:outline-none">
        <span aria-hidden className="grid size-9 place-items-center rounded-full bg-cocoa-900 text-sm font-semibold text-cream-50">
          {initials}
        </span>
        <span className="hidden text-left sm:block">
          <span className="block text-sm leading-tight font-semibold text-cocoa-900">{user.fullName}</span>
          <span className="block text-xs text-cocoa-600">{user.roleLabel}</span>
        </span>
        <ChevronDown aria-hidden className="hidden size-4 text-cocoa-500 sm:block" />
      </MenuButton>
      <MenuItems
        anchor="bottom end"
        transition
        className="z-40 mt-2 w-60 rounded-xl bg-white p-1.5 shadow-lg ring-1 ring-cocoa-900/10 transition duration-100 ease-out focus:outline-none data-closed:scale-95 data-closed:opacity-0"
      >
        <div className="px-3 py-2 sm:hidden">
          <p className="text-sm font-semibold text-cocoa-900">{user.fullName}</p>
          <p className="text-xs text-cocoa-600">{user.roleLabel}</p>
        </div>
        <MenuItem>
          <Link to="/profile" className={ITEM}>
            <UserRound aria-hidden className="size-4 text-cocoa-500" /> My profile
          </Link>
        </MenuItem>
        <MenuItem disabled>
          <span className={ITEM}>
            <Printer aria-hidden className="size-4 text-cocoa-500" /> Print settings
            <span className="ml-auto rounded-md bg-cream-100 px-1.5 py-0.5 text-[11px] text-cocoa-600">Soon</span>
          </span>
        </MenuItem>
        <MenuSeparator className="my-1 h-px bg-cocoa-900/10" />
        <MenuItem>
          <button type="button" onClick={() => void signOut()} className={ITEM}>
            <LogOut aria-hidden className="size-4 text-cocoa-500" /> Sign out
          </button>
        </MenuItem>
      </MenuItems>
    </Menu>
  )
}
