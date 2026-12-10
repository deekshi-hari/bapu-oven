import { useCallback, useEffect, useRef, useState } from 'react'
import { Dialog as HeadlessDialog, DialogPanel, DialogTitle } from '@headlessui/react'
import { useQueries } from '@tanstack/react-query'
import { ChevronUp, Plus, ShoppingBasket, X } from 'lucide-react'

import { billingApi, billingKeys, useCart, useCartChange, useCartSaving } from '../../api/billing.ts'
import type { Cart, CartLine, DiscountType, InvoiceDetail, ScreenProduct, UnavailableItem } from '../../api/billingTypes.ts'
import { ApiError } from '../../api/client.ts'
import { usePermission } from '../../auth/useAuth.ts'
import ConfirmDialog from '../../components/ui/ConfirmDialog.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatMoney, plural } from '../../lib/format.ts'
import { useMediaQuery } from '../../lib/useMediaQuery.ts'
import CartPanel, { type CartActions } from './CartPanel.tsx'
import CustomerPickerDialog from './CustomerPickerDialog.tsx'
import DiscountDialog from './DiscountDialog.tsx'
import HoldDialog from './HoldDialog.tsx'
import PayDialog from './PayDialog.tsx'
import ProductPanel from './ProductPanel.tsx'
import { MAX_TABS, useOpenBills } from './useOpenBills.ts'
import WeightDialog from './WeightDialog.tsx'

type OpenDialog =
  | { kind: 'customer' }
  | { kind: 'weight'; product: ScreenProduct }
  | { kind: 'hold' }
  | { kind: 'pay'; cart: Cart }
  | { kind: 'bill-discount' }
  | { kind: 'line-discount'; line: CartLine }
  | { kind: 'clear' }
  | { kind: 'discard' }
  | { kind: 'unavailable'; cartId: string; customerId: number | null; items: UnavailableItem[] }

/** A tab whose cart is gone (404) or no longer open here (held, paid or discarded). */
function isGone(data: Cart | undefined, error: unknown): boolean {
  return (error instanceof ApiError && error.status === 404) || (data !== undefined && data.status !== 'OPEN')
}

/** Typing in a box: the single-key shortcuts (+, −, Delete) must not fire. */
function typing(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
}

/**
 * Page 5: the billing screen (FRONTEND_PLAN.md §6.3), the most important page.
 * Products on the left, the bill on the right (a sheet on phones). Each bill
 * tab is one server cart; the server prices every change.
 * Keys: F2 search · ↑↓ Enter add · + − Delete selected line · F4 customer ·
 * F8 hold · F9 pay · F10 print · Esc close.
 */
export default function BillingPage() {
  const bills = useOpenBills()
  const toast = useToast()
  const canCounter = usePermission('sales.counter_bill')
  const canWholesale = usePermission('sales.wholesale_invoice')
  const canAboveLimit = usePermission('sales.discount_above_limit')
  const change = useCartChange()
  const saving = useCartSaving()

  const activeId = bills.active === 'new' ? null : bills.active
  const activeRef = useRef(activeId)
  useEffect(() => {
    activeRef.current = activeId
  }, [activeId])

  const { data: activeCart, isPending: cartLoading } = useCart(activeId)
  const cart = activeCart && activeCart.id === activeId && activeCart.status === 'OPEN' ? activeCart : null
  const channel = cart?.channel === 'WHOLESALE' ? 'wholesale' : 'retail'

  const [dialog, setDialog] = useState<OpenDialog | null>(null)
  const [dialogError, setDialogError] = useState<unknown>(null)
  const [problem, setProblem] = useState<unknown>(null)
  const [selectedId, setSelectedId] = useState<number | null>(null)
  const [sheetOpen, setSheetOpen] = useState(false)
  const [lastBill, setLastBill] = useState<InvoiceDetail | null>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const wide = useMediaQuery('(min-width: 768px)') // the bill beside the products, or in a sheet (phones)
  const creating = useRef<Promise<string | null> | null>(null)
  const targets = useRef(new Map<number, number>()) // line id → quantity asked for, not yet confirmed

  // --- the tabs: drop carts that are gone or were held/paid/discarded elsewhere ---
  const tabQueries = useQueries({
    queries: bills.tabs.map((id) => ({
      queryKey: billingKeys.cart(id),
      queryFn: ({ signal }: { signal: AbortSignal }) => billingApi.getCart(id, signal),
      staleTime: 10_000,
    })),
  })
  const goneIds = bills.tabs.filter((_, i) => isGone(tabQueries[i]?.data, tabQueries[i]?.error)).join(',')
  const { close: closeTab } = bills
  useEffect(() => {
    goneIds.split(',').filter(Boolean).forEach(closeTab)
  }, [goneIds, closeTab])

  const openDialog = (next: OpenDialog) => {
    setDialogError(null)
    setDialog(next)
  }
  const closeDialog = () => {
    setDialog(null)
    setDialogError(null)
  }

  /** A cart call from the screen: errors show above the lines (or close the tab if the bill is gone). */
  const act = useCallback(
    async (call: Parameters<typeof change.mutateAsync>[0], where: 'panel' | 'dialog' = 'panel'): Promise<Cart | null> => {
      try {
        const result = await change.mutateAsync(call)
        setProblem(null)
        return result
      } catch (error) {
        const cartId = 'cartId' in call ? call.cartId : null
        if (cartId && error instanceof ApiError && (error.status === 404 || error.code === 'CART_CLOSED')) {
          closeTab(cartId)
          toast.show({ tone: 'info', title: 'That bill was closed', message: 'It was paid, held or discarded elsewhere.' })
        } else if (where === 'dialog') {
          setDialogError(error)
        } else {
          setProblem(error)
        }
        return null
      }
    },
    [change, closeTab, toast],
  )

  /** The active bill's cart id, making the cart first if this is a fresh bill. */
  const ensureCart = useCallback(
    (customer?: number | null): Promise<string | null> => {
      if (activeRef.current) return Promise.resolve(activeRef.current)
      if (customer === undefined && !canCounter) {
        openDialog({ kind: 'customer' }) // may only bill wholesale customers: choose one first
        return Promise.resolve(null)
      }
      creating.current ??= act({ kind: 'create', customer })
        .then((made) => {
          if (!made) return null
          activeRef.current = made.id
          bills.open(made.id)
          return made.id
        })
        .finally(() => {
          creating.current = null
        })
      return creating.current
    },
    [act, bills, canCounter],
  )

  async function addProduct(product: ScreenProduct, quantity: string) {
    const cartId = await ensureCart()
    if (!cartId) return
    const updated = await act({ kind: 'add', cartId, item: { product: product.id, quantity } })
    if (updated) setSelectedId(updated.items.find((line) => line.product === product.id)?.id ?? null)
  }

  function pickProduct(product: ScreenProduct) {
    if (product.unit.allow_decimal) openDialog({ kind: 'weight', product })
    else void addProduct(product, '1')
  }

  async function chooseCustomer(customerId: number | null) {
    closeDialog()
    const cartId = activeRef.current ?? (creating.current ? await creating.current : null)
    if (!cartId) {
      if (customerId !== null || !canCounter) await ensureCart(customerId)
      return
    }
    const current = cart?.customer
    if (current && (customerId === null ? current.is_walk_in : current.id === customerId && !current.is_walk_in)) return
    try {
      await change.mutateAsync({ kind: 'update', cartId, changes: { customer: customerId } })
      setProblem(null)
    } catch (error) {
      if (error instanceof ApiError && error.code === 'CART_HAS_UNAVAILABLE_ITEMS') {
        openDialog({ kind: 'unavailable', cartId, customerId, items: (error.details.items as UnavailableItem[]) ?? [] })
      } else {
        setProblem(error)
      }
    }
  }

  async function removeUnavailableThenSwitch(cartId: string, customerId: number | null, items: UnavailableItem[]) {
    for (const item of items) {
      if (item.item_id !== null && !(await act({ kind: 'remove', cartId, itemId: item.item_id }, 'dialog'))) return
    }
    if (await act({ kind: 'update', cartId, changes: { customer: customerId } }, 'dialog')) closeDialog()
  }

  // --- actions ----------------------------------------------------------------------
  const payBlocked = !cart
    ? 'Add items first'
    : cart.items.length === 0
      ? 'Add items first'
      : cart.unavailable_items.length > 0
        ? 'Remove the items that can’t be billed to pay.'
        : cart.totals.bill_discount_capped
          ? 'The bill discount is more than the bill.'
          : cart.totals.above_discount_limit && !canAboveLimit
            ? `The discount is above the ${Number(cart.totals.discount_limit_pct)} % limit: ask the Owner or a Manager.`
            : null

  const print = useCallback(
    (bill: InvoiceDetail | null) =>
      toast.show({
        tone: 'info',
        title: bill ? `Printing ${bill.number}` : 'No bill to print yet',
        message: bill ? 'Printing isn’t set up yet (planned: page 31). The bill is saved; it is in Bills.' : 'Make a bill first.',
      }),
    [toast],
  )

  const actions: CartActions = {
    onSelect: (line) => setSelectedId((id) => (id === line.id ? null : line.id)),
    onQuantity: (line, quantity) => {
      if (cart) void act({ kind: 'item', cartId: cart.id, itemId: line.id, changes: { quantity } })
    },
    onStep: (line, delta) => {
      if (!cart) return
      // Build on the quantity already asked for, so quick presses add up before the replies come back.
      const next = (targets.current.get(line.id) ?? Number(line.quantity)) + delta
      if (next < 1) return
      targets.current.set(line.id, next)
      void act({ kind: 'item', cartId: cart.id, itemId: line.id, changes: { quantity: String(next) } }).finally(() => {
        if (targets.current.get(line.id) === next) targets.current.delete(line.id)
      })
    },
    onLineDiscount: (line) => openDialog({ kind: 'line-discount', line }),
    onRemove: (line) => {
      if (!cart) return
      if (selectedId === line.id) setSelectedId(null)
      void act({ kind: 'remove', cartId: cart.id, itemId: line.id })
    },
    onCustomer: () => openDialog({ kind: 'customer' }),
    onBillDiscount: () => {
      if (cart) openDialog({ kind: 'bill-discount' })
    },
    onHold: () => {
      if (cart && cart.items.length > 0) openDialog({ kind: 'hold' })
    },
    onClear: () => {
      if (cart) openDialog({ kind: 'clear' })
    },
    onDiscard: () => {
      if (cart) openDialog({ kind: 'discard' })
    },
    onPay: () => {
      if (cart && payBlocked === null) openDialog({ kind: 'pay', cart })
    },
  }

  // --- keyboard (FRONTEND_PLAN.md page 5) -----------------------------------------------
  const keyHandler = useRef<(e: KeyboardEvent) => void>(() => {})
  useEffect(() => {
    keyHandler.current = (e: KeyboardEvent) => {
      if (dialog) return // the open dialog has the keyboard (Esc closes it)
      const line = cart?.items.find((l) => l.id === selectedId)
      switch (e.key) {
        case 'F2':
          e.preventDefault()
          setSheetOpen(false)
          searchRef.current?.focus()
          return
        case 'F4':
          e.preventDefault()
          actions.onCustomer()
          return
        case 'F8':
          e.preventDefault()
          actions.onHold()
          return
        case 'F9':
          e.preventDefault()
          actions.onPay()
          return
        case 'F10':
          e.preventDefault()
          print(lastBill)
          return
      }
      // In the product search box only while it is empty (F2, name, Enter, then + + works).
      const emptySearch = e.target === searchRef.current && searchRef.current?.value === ''
      if ((typing(e.target) && !emptySearch) || !line || !cart) return
      if ((e.key === '+' || e.key === '=') && !line.unit.allow_decimal && line.available) {
        e.preventDefault()
        actions.onStep(line, 1)
      } else if (e.key === '-' && !line.unit.allow_decimal && line.available) {
        e.preventDefault()
        actions.onStep(line, -1)
      } else if (e.key === 'Delete') {
        e.preventDefault()
        actions.onRemove(line)
      }
    }
  })
  useEffect(() => {
    const listener = (e: KeyboardEvent) => keyHandler.current(e)
    window.addEventListener('keydown', listener)
    return () => window.removeEventListener('keydown', listener)
  }, [])

  // --- layout --------------------------------------------------------------------------
  const panel = (
    <CartPanel
      cart={cart}
      loading={activeId !== null && cartLoading}
      saving={saving}
      problem={problem}
      onDismissProblem={() => setProblem(null)}
      selectedId={selectedId}
      payBlocked={payBlocked}
      canAboveLimit={canAboveLimit}
      actions={actions}
    />
  )

  return (
    // Fills the window under the top bar; on tablets it also leaves room for the bottom menu bar (61.5 px).
    <div className="flex flex-col md:h-[calc(100dvh-4rem-61.5px-env(safe-area-inset-bottom))] md:flex-row lg:h-[calc(100dvh-4rem)]">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-3 px-4 pt-4 pb-36 sm:px-6 md:pb-4">
        <BillTabs
          tabs={bills.tabs}
          active={bills.active}
          carts={tabQueries.map((q) => q.data)}
          onShow={(id) => {
            setSelectedId(null)
            bills.show(id)
          }}
        />
        <ProductPanel channel={channel} onPick={pickProduct} searchRef={searchRef} />
      </div>

      {wide && <aside className="flex w-[22rem] shrink-0 flex-col border-l border-cocoa-900/10 bg-cream-100/60 p-4 xl:w-[26rem]">{panel}</aside>}

      {/* Phones: a bar with the total that opens the bill. */}
      {!wide && (
        <button
          type="button"
          onClick={() => setSheetOpen(true)}
          className="fixed inset-x-3 bottom-[calc(4.25rem+env(safe-area-inset-bottom))] z-20 flex h-14 items-center justify-between rounded-2xl bg-cocoa-900 px-4 text-cream-50 shadow-lg md:hidden"
        >
          <span className="inline-flex items-center gap-2 font-semibold">
            <ShoppingBasket aria-hidden className="size-5 text-gold-300" />
            Bill ({cart?.items.length ?? 0})
          </span>
          <span className="inline-flex items-center gap-2 text-lg font-bold tabular-nums">
            {formatMoney(cart?.totals.grand_total ?? '0.00')} <ChevronUp aria-hidden className="size-5" />
          </span>
        </button>
      )}
      <HeadlessDialog open={sheetOpen && !wide} onClose={() => setSheetOpen(false)} className="relative z-40">
        <div className="fixed inset-0 bg-cocoa-900/40" aria-hidden />
        <DialogPanel className="fixed inset-x-0 top-6 bottom-0 flex flex-col rounded-t-2xl bg-cream-50 p-4 shadow-xl">
          <div className="mb-3 flex items-center justify-between">
            <DialogTitle className="font-display text-xl font-bold text-cocoa-900">This bill</DialogTitle>
            <button type="button" onClick={() => setSheetOpen(false)} aria-label="Back to products" className="rounded-lg p-2 text-cocoa-600 hover:bg-cream-200">
              <X aria-hidden className="size-5" />
            </button>
          </div>
          <div className="min-h-0 flex-1">{panel}</div>
        </DialogPanel>
      </HeadlessDialog>

      {dialog?.kind === 'weight' && (
        <WeightDialog
          product={dialog.product}
          onClose={closeDialog}
          onAdd={(quantity) => {
            closeDialog()
            void addProduct(dialog.product, quantity)
          }}
        />
      )}
      {dialog?.kind === 'customer' && (
        <CustomerPickerDialog
          current={cart?.customer ?? null}
          canCounter={canCounter}
          canWholesale={canWholesale}
          onChoose={(id) => void chooseCustomer(id)}
          onClose={closeDialog}
        />
      )}
      {dialog?.kind === 'unavailable' && (
        <ConfirmDialog
          open
          title="Some items aren’t sold to this customer"
          confirmLabel="Remove them and switch"
          busy={change.isPending}
          error={dialogError}
          onClose={closeDialog}
          onConfirm={() => void removeUnavailableThenSwitch(dialog.cartId, dialog.customerId, dialog.items)}
        >
          <ul className="list-disc space-y-1 pl-5">
            {dialog.items.map((item) => (
              <li key={item.product_id}>
                <span className="font-medium">{item.product_name}</span>: {item.message}
              </li>
            ))}
          </ul>
          <p>Remove {dialog.items.length === 1 ? 'it' : 'them'} to change the customer, or go back and keep the bill as it is.</p>
        </ConfirmDialog>
      )}
      {dialog?.kind === 'hold' && cart && (
        <HoldDialog
          cart={cart}
          busy={change.isPending}
          error={dialogError}
          onClose={closeDialog}
          onHold={(label) =>
            void act({ kind: 'update', cartId: cart.id, changes: { status: 'HELD', label } }, 'dialog').then((held) => {
              if (!held) return
              closeDialog()
              setSheetOpen(false)
              bills.close(held.id)
              toast.show({ title: 'Bill held', message: `${held.label || 'No label'} · ${formatMoney(held.totals.grand_total)}. Resume it from Held bills.` })
            })
          }
        />
      )}
      {dialog?.kind === 'bill-discount' && cart && (
        <DiscountDialog
          title="Discount on the whole bill"
          base={cart.totals.subtotal}
          type={cart.bill_discount_type}
          value={cart.bill_discount_value}
          limitNote={limitNote(cart, canAboveLimit)}
          busy={change.isPending}
          error={dialogError}
          onClose={closeDialog}
          onSave={(type: DiscountType, value) =>
            void act({ kind: 'update', cartId: cart.id, changes: { bill_discount_type: type, bill_discount_value: value } }, 'dialog').then(
              (done) => done && closeDialog(),
            )
          }
        />
      )}
      {dialog?.kind === 'line-discount' && cart && (
        <DiscountDialog
          title={`Discount on ${dialog.line.product_name}`}
          base={dialog.line.gross_amount}
          type={dialog.line.discount_type}
          value={dialog.line.discount_value}
          limitNote={limitNote(cart, canAboveLimit)}
          busy={change.isPending}
          error={dialogError}
          onClose={closeDialog}
          onSave={(type, value) =>
            void act({ kind: 'item', cartId: cart.id, itemId: dialog.line.id, changes: { discount_type: type, discount_value: value } }, 'dialog').then(
              (done) => done && closeDialog(),
            )
          }
        />
      )}
      {dialog?.kind === 'clear' && cart && (
        <ConfirmDialog
          open
          title="Clear all items?"
          confirmLabel="Clear the bill"
          busy={change.isPending}
          error={dialogError}
          onClose={closeDialog}
          onConfirm={() =>
            void act({ kind: 'clear', cartId: cart.id }, 'dialog').then((done) => {
              if (!done) return
              setSelectedId(null)
              closeDialog()
            })
          }
        >
          <p>
            {plural(cart.items.length, 'item')} will be removed. The customer{cart.label ? ', label' : ''} and bill discount stay.
          </p>
        </ConfirmDialog>
      )}
      {dialog?.kind === 'discard' && cart && (
        <ConfirmDialog
          open
          danger
          title="Discard this bill?"
          confirmLabel="Discard bill"
          busy={change.isPending}
          error={dialogError}
          onClose={closeDialog}
          onConfirm={() =>
            void act({ kind: 'discard', cartId: cart.id }, 'dialog').then((done) => {
              if (!done) return
              closeDialog()
              setSheetOpen(false)
              bills.close(cart.id)
              toast.show({ tone: 'info', title: 'Bill discarded', message: 'Nothing was saved and no bill number was used.' })
            })
          }
        >
          <p>It is thrown away: nothing is saved and no bill number is used.</p>
        </ConfirmDialog>
      )}
      {dialog?.kind === 'pay' && (
        <PayDialog
          cart={dialog.cart}
          onClose={closeDialog}
          onPrint={print}
          onPaid={(bill) => {
            setLastBill(bill)
            setSelectedId(null)
            setSheetOpen(false)
            bills.close(dialog.cart.id)
          }}
          onNewBill={() => {
            closeDialog()
            bills.show('new')
            window.setTimeout(() => searchRef.current?.focus(), 50)
          }}
        />
      )}
    </div>
  )
}

/** "You can give up to 2 %." / "Above 2 % is allowed for you." */
function limitNote(cart: Cart, canAboveLimit: boolean): string {
  const limit = Number(cart.totals.discount_limit_pct)
  return canAboveLimit
    ? `The whole bill's discount may go above ${limit} % for you.`
    : `The whole bill's discount can be at most ${limit} %.`
}

/** Bill 1 | Bill 2 | + : the bills open on this PC (each is a cart on the server). */
function BillTabs({
  tabs,
  active,
  carts,
  onShow,
}: {
  tabs: string[]
  active: string
  carts: (Cart | undefined)[]
  onShow: (id: string) => void
}) {
  const tab = (selected: boolean) =>
    `inline-flex h-10 shrink-0 items-center gap-2 rounded-xl px-3.5 text-sm font-semibold whitespace-nowrap ring-1 ring-inset ${selected ? 'bg-white text-cocoa-900 ring-gold-500 shadow-sm' : 'bg-cream-100 text-cocoa-700 ring-cocoa-900/10 hover:bg-white'}`
  return (
    <div className="flex items-center gap-2">
      <div role="tablist" aria-label="Open bills" className="-mx-1 flex min-w-0 flex-1 items-center gap-1.5 overflow-x-auto px-1 py-0.5">
        {tabs.map((id, i) => {
          const cart = carts[i]
          const name = cart?.label || (cart && !cart.customer.is_walk_in ? cart.customer.name : `Bill ${i + 1}`)
          return (
            <button key={id} type="button" role="tab" aria-selected={active === id} onClick={() => onShow(id)} className={tab(active === id)}>
              <span className="max-w-[9rem] truncate">{name}</span>
              {cart && cart.items.length > 0 && (
                <span className="rounded-full bg-cream-200 px-1.5 text-[11px] font-semibold text-cocoa-700">{cart.items.length}</span>
              )}
            </button>
          )
        })}
        {active === 'new' && (
          <span role="tab" aria-selected className={tab(true)}>
            New bill
          </span>
        )}
        {active !== 'new' && tabs.length < MAX_TABS && (
          <button type="button" onClick={() => onShow('new')} className={tab(false)} aria-label="Start another bill">
            <Plus aria-hidden className="size-4" /> New
          </button>
        )}
      </div>
    </div>
  )
}
