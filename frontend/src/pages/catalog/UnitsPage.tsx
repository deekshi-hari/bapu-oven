import { useState } from 'react'
import { Pencil, Plus, Ruler } from 'lucide-react'

import { CATALOG_PAGE_SIZE, useSetUnitActive, useUnitPage } from '../../api/catalog.ts'
import type { Unit } from '../../api/catalogTypes.ts'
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
import UnitDialog from './UnitDialog.tsx'

type DialogState = { mode: 'closed' } | { mode: 'add' } | { mode: 'edit'; unit: Unit }

/** "Whole numbers" or "Up to 3 decimals". */
function quantities(unit: Unit): string {
  return unit.allow_decimal ? `Up to ${unit.decimal_places} decimals` : 'Whole numbers'
}

/**
 * Page 24: Units (FRONTEND_PLAN.md §6.5): how products are sold (pieces, kg …).
 * Everyone can look; `catalog.manage` (Owner, Manager) can add, edit and
 * deactivate/activate.
 */
export default function UnitsPage() {
  const canManage = usePermission('catalog.manage')
  const [page, setPage] = usePageParam()
  const { data, isPending, isError, error, refetch, isPlaceholderData } = useUnitPage(page)
  useBackToFirstPageIfGone(error, page, setPage)
  const [dialog, setDialog] = useState<DialogState>({ mode: 'closed' })

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Units"
        subtitle={data ? `${plural(data.count, 'unit')}: how products are sold (by the piece, by weight …)` : 'How products are sold'}
        actions={
          canManage && (
            <Button size="md" icon={<Plus aria-hidden className="size-5" />} onClick={() => setDialog({ mode: 'add' })}>
              Add unit
            </Button>
          )
        }
      />

      {isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : isError ? (
        <LoadError what="the units" error={error} onRetry={() => void refetch()} />
      ) : data.results.length === 0 ? (
        <EmptyState icon={<Ruler />} title="No units yet" />
      ) : (
        <div className={`space-y-4 transition-opacity ${isPlaceholderData ? 'opacity-60' : ''}`}>
        <div className="overflow-x-auto rounded-2xl bg-white shadow-sm ring-1 ring-cocoa-900/8">
          <table className="w-full min-w-[40rem] text-sm">
            <thead className="border-b border-cocoa-900/10 bg-cream-50 text-left text-cocoa-600">
              <tr>
                <th className="px-4 py-3 font-medium">Code</th>
                <th className="px-4 py-3 font-medium">Name</th>
                <th className="px-4 py-3 font-medium">Symbol</th>
                <th className="px-4 py-3 font-medium">Quantities</th>
                <th className="px-4 py-3 text-right font-medium">Products</th>
                <th className="px-4 py-3 font-medium">Status</th>
                {canManage && (
                  <th className="px-4 py-3">
                    <span className="sr-only">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody className="divide-y divide-cocoa-900/8">
              {data.results.map((unit) => (
                <tr key={unit.id} className={unit.is_active ? '' : 'text-cocoa-500'}>
                  <td className="px-4 py-3 font-semibold">{unit.code}</td>
                  <td className="px-4 py-3">{unit.name}</td>
                  <td className="px-4 py-3">{unit.symbol}</td>
                  <td className="px-4 py-3">{quantities(unit)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">{unit.product_count}</td>
                  <td className="px-4 py-3">
                    {unit.is_active ? <Badge tone="success">Active</Badge> : <Badge tone="muted">Deactivated</Badge>}
                  </td>
                  {canManage && (
                    <td className="px-4 py-2">
                      <div className="flex items-center justify-end gap-1">
                        <IconButton label={`Edit ${unit.name}`} onClick={() => setDialog({ mode: 'edit', unit })}>
                          <Pencil />
                        </IconButton>
                        <ActiveToggle unit={unit} />
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pagination page={page} pageSize={CATALOG_PAGE_SIZE.units} count={data.count} onPage={setPage} />
        </div>
      )}

      {canManage && dialog.mode !== 'closed' && (
        <UnitDialog open unit={dialog.mode === 'edit' ? dialog.unit : undefined} onClose={() => setDialog({ mode: 'closed' })} />
      )}
    </div>
  )
}

function ActiveToggle({ unit }: { unit: Unit }) {
  const setActive = useSetUnitActive()
  const toast = useToast()
  const next = !unit.is_active
  return (
    <button
      type="button"
      disabled={setActive.isPending}
      onClick={() =>
        setActive.mutate(
          { id: unit.id, active: next },
          {
            onSuccess: () => toast.show({ title: next ? 'Unit activated' : 'Unit deactivated', message: unit.name }),
            onError: (e) =>
              toast.show({ tone: 'error', title: `Couldn't ${next ? 'activate' : 'deactivate'} ${unit.name}`, message: errorMessage(e) }),
          },
        )
      }
      className="ml-1 rounded-lg px-2.5 py-1.5 text-sm font-medium text-cocoa-800 ring-1 ring-cocoa-900/15 hover:bg-cream-100 disabled:opacity-50"
    >
      {next ? 'Activate' : 'Deactivate'}
    </button>
  )
}
