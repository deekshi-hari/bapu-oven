import { useState, type DragEvent } from 'react'
import { ArrowDown, ArrowUp, GripVertical, Layers, Pencil, Plus } from 'lucide-react'
import { Link } from 'react-router'

import {
  CATALOG_PAGE_SIZE,
  useAllCategories,
  useCategoryPage,
  useReorderCategories,
  useSetCategoryActive,
} from '../../api/catalog.ts'
import type { Category } from '../../api/catalogTypes.ts'
import { usePermission } from '../../auth/useAuth.ts'
import Badge from '../../components/ui/Badge.tsx'
import Button from '../../components/ui/Button.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import IconButton from '../../components/ui/IconButton.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Pagination from '../../components/ui/Pagination.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { errorMessage } from '../../lib/errors.ts'
import { plural } from '../../lib/format.ts'
import { useBackToFirstPageIfGone, usePageParam } from '../../lib/usePageParam.ts'
import CategoryDialog from './CategoryDialog.tsx'

type DialogState = { mode: 'closed' } | { mode: 'add' } | { mode: 'rename'; category: Category }

/**
 * Page 23: Categories (FRONTEND_PLAN.md §6.5): the tabs of the billing screen.
 * Everyone can look; people with `catalog.manage` (Owner, Manager) can add,
 * rename, reorder (drag, or ↑ ↓) and deactivate/activate.
 */
export default function CategoriesPage() {
  const canManage = usePermission('catalog.manage')
  const [page, setPage] = usePageParam()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useCategoryPage(page)
  useBackToFirstPageIfGone(error, page, setPage)
  const [dialog, setDialog] = useState<DialogState>({ mode: 'closed' })

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <PageHeader
        title="Categories"
        subtitle={
          data ? `${plural(data.count, 'category', 'categories')}: the tabs on the billing screens, in this order.` : 'The tabs on the billing screens, in this order.'
        }
        actions={
          canManage && (
            <Button size="md" icon={<Plus aria-hidden className="size-5" />} onClick={() => setDialog({ mode: 'add' })}>
              Add category
            </Button>
          )
        }
      />

      {isPending ? (
        <div className="space-y-2">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-16 w-full" />
          ))}
        </div>
      ) : isError ? (
        <LoadError what="the categories" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<Layers />} title="No categories yet">
          {canManage ? 'Add the first one, e.g. Puffs or Cakes.' : 'The Owner or a Manager can add them.'}
        </EmptyState>
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
          <CategoryList
            categories={data.results}
            firstPosition={(page - 1) * CATALOG_PAGE_SIZE.categories}
            total={data.count}
            canManage={canManage}
            onRename={(c) => setDialog({ mode: 'rename', category: c })}
          />
          <Pagination page={page} pageSize={CATALOG_PAGE_SIZE.categories} count={data.count} onPage={setPage} />
        </div>
      )}

      {canManage && dialog.mode !== 'closed' && (
        <CategoryDialog
          open
          category={dialog.mode === 'rename' ? dialog.category : undefined}
          onClose={() => setDialog({ mode: 'closed' })}
        />
      )}
    </div>
  )
}

/**
 * One page of categories. `firstPosition` is how many come before this page, so
 * positions run on across pages. Moving works on the full order (every category),
 * because the server saves the whole order at once: the first one on a page can
 * move up onto the previous page.
 */
function CategoryList({
  categories,
  firstPosition,
  total,
  canManage,
  onRename,
}: {
  categories: Category[]
  firstPosition: number
  total: number
  canManage: boolean
  onRename: (category: Category) => void
}) {
  const reorder = useReorderCategories()
  const { data: everyCategory } = useAllCategories()
  const toast = useToast()
  const [dragging, setDragging] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)

  /** Move from one position to another in the full order (0 = first of all). */
  function move(from: number, to: number) {
    if (!everyCategory || from === to || to < 0 || to >= everyCategory.length) return
    const ids = everyCategory.map((c) => c.id)
    const [moved] = ids.splice(from, 1)
    ids.splice(to, 0, moved)
    reorder.mutate(ids, {
      onSuccess: () => toast.show({ title: 'Tab order saved' }),
      onError: (e) => toast.show({ tone: 'error', title: "Couldn't save the order", message: errorMessage(e) }),
    })
  }

  function onDrop(event: DragEvent, toIndex: number) {
    event.preventDefault()
    const fromIndex = categories.findIndex((c) => c.id === dragging)
    setDragging(null)
    setOver(null)
    if (fromIndex >= 0) move(firstPosition + fromIndex, firstPosition + toIndex)
  }
  const busy = reorder.isPending || !everyCategory

  return (
    <>
      {canManage && (
        <p className="text-sm text-cocoa-600">
          Drag a category by its handle to change the order, or use the arrows. The order is saved straight away.
        </p>
      )}
      <ol className="overflow-hidden rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8">
        {categories.map((category, index) => (
          <li
            key={category.id}
            draggable={canManage}
            onDragStart={(e) => {
              setDragging(category.id)
              e.dataTransfer.effectAllowed = 'move'
            }}
            onDragOver={(e) => {
              if (dragging === null) return
              e.preventDefault()
              setOver(index)
            }}
            onDragLeave={() => setOver((o) => (o === index ? null : o))}
            onDrop={(e) => onDrop(e, index)}
            onDragEnd={() => {
              setDragging(null)
              setOver(null)
            }}
            className={
              'flex items-center gap-3 border-b border-cocoa-900/8 px-4 py-3 last:border-b-0 ' +
              (dragging === category.id ? 'opacity-40 ' : '') +
              (over === index && dragging !== category.id ? 'bg-cream-100 shadow-[inset_0_3px_0_var(--color-gold-400)] ' : '')
            }
          >
            {canManage && <GripVertical aria-hidden className="size-5 shrink-0 text-cocoa-500" />}
            <span className="w-6 shrink-0 text-right text-sm text-cocoa-500 tabular-nums">{firstPosition + index + 1}</span>
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-center gap-2">
                <Link
                  to={`/products?category=${category.id}`}
                  className={`font-medium hover:underline ${category.is_active ? 'text-cocoa-900' : 'text-cocoa-500'}`}
                >
                  {category.name}
                </Link>
                {!category.is_active && <Badge tone="muted">Deactivated</Badge>}
              </p>
              <p className="text-sm text-cocoa-600">
                {plural(category.product_count, 'product')}
                {category.product_count > 0 && ` · ${category.active_product_count} on sale`}
              </p>
            </div>
            {canManage && (
              <div className="flex shrink-0 items-center gap-1">
                <IconButton
                  label={`Move ${category.name} up`}
                  disabled={firstPosition + index === 0 || busy}
                  onClick={() => move(firstPosition + index, firstPosition + index - 1)}
                >
                  <ArrowUp />
                </IconButton>
                <IconButton
                  label={`Move ${category.name} down`}
                  disabled={firstPosition + index === total - 1 || busy}
                  onClick={() => move(firstPosition + index, firstPosition + index + 1)}
                >
                  <ArrowDown />
                </IconButton>
                <IconButton label={`Rename ${category.name}`} onClick={() => onRename(category)}>
                  <Pencil />
                </IconButton>
                <ActiveToggle category={category} />
              </div>
            )}
          </li>
        ))}
      </ol>
    </>
  )
}

function ActiveToggle({ category }: { category: Category }) {
  const setActive = useSetCategoryActive()
  const toast = useToast()
  const next = !category.is_active
  return (
    <button
      type="button"
      disabled={setActive.isPending}
      onClick={() =>
        setActive.mutate(
          { id: category.id, active: next },
          {
            onSuccess: () =>
              toast.show({
                title: next ? 'Category activated' : 'Category deactivated',
                message: next ? `${category.name} is back on the billing screens.` : `${category.name} is hidden from the billing screens.`,
              }),
            onError: (e) => toast.show({ tone: 'error', title: `Couldn't ${next ? 'activate' : 'deactivate'} ${category.name}`, message: errorMessage(e) }),
          },
        )
      }
      className="ml-1 rounded-lg px-2.5 py-1.5 text-sm font-medium text-cocoa-800 ring-1 ring-cocoa-900/15 hover:bg-cream-100 disabled:opacity-50"
    >
      {next ? 'Activate' : 'Deactivate'}
    </button>
  )
}
