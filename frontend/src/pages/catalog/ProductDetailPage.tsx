import { ArrowLeft, ChefHat, Package, PackagePlus, Pencil, ShoppingBag } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { useProduct, useSetProductActive, useUnitLookup } from '../../api/catalog.ts'
import type { ProductDetail } from '../../api/catalogTypes.ts'
import Can from '../../auth/Can.tsx'
import Badge from '../../components/ui/Badge.tsx'
import Button from '../../components/ui/Button.tsx'
import ButtonLink from '../../components/ui/ButtonLink.tsx'
import Card from '../../components/ui/Card.tsx'
import EmptyState from '../../components/ui/EmptyState.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatPackWeight, formatUnitPrice, soldByLabel } from '../../lib/catalogFormat.ts'
import { errorMessage } from '../../lib/errors.ts'
import { ApiError } from '../../api/client.ts'
import NotFoundPage from '../system/NotFoundPage.tsx'

const dateTime = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  hour: 'numeric',
  minute: '2-digit',
  timeZone: 'Asia/Kolkata',
})

/**
 * Page 20: Product details (FRONTEND_PLAN.md §6.5): one product in full, with
 * its fixed-weight packs (or, for a pack, the weighed product it's made of).
 * `catalog.manage` can edit, deactivate/activate and add a pack.
 */
export default function ProductDetailPage() {
  const id = Number(useParams().id)
  const { data: product, isPending, isError, error, refetch } = useProduct(id)

  if (isError && error instanceof ApiError && error.status === 404) return <NotFoundPage />

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      {isPending ? (
        <div className="space-y-4">
          <Skeleton className="h-10 w-72" />
          <Skeleton className="h-48 w-full" />
        </div>
      ) : isError ? (
        <LoadError what="this product" error={error} onRetry={() => void refetch()} />
      ) : (
        <Details product={product} />
      )}
    </div>
  )
}

function Details({ product: p }: { product: ProductDetail }) {
  const symbol = p.unit_detail.symbol
  const unit = useUnitLookup().get(p.unit)
  return (
    <>
      <PageHeader
        back={
          <Link to="/products" className="inline-flex items-center gap-1 text-sm font-medium text-gold-600 hover:underline">
            <ArrowLeft aria-hidden className="size-4" /> Products
          </Link>
        }
        title={p.name}
        subtitle={
          <span className="flex flex-wrap items-center gap-2">
            {p.code} · {p.category_name}
            {p.is_active ? <Badge tone="success">On sale</Badge> : <Badge tone="muted">Deactivated</Badge>}
            {p.is_pack && <Badge tone="gold">{formatPackWeight(p.pack_weight)} pack</Badge>}
          </span>
        }
        actions={
          <Can need="catalog.manage">
            <ActiveButton product={p} />
            <ButtonLink to={`/products/${p.id}/edit`} variant="primary" icon={<Pencil aria-hidden />}>
              Edit
            </ButtonLink>
          </Can>
        }
      />

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Prices" icon={<ShoppingBag />} className="lg:col-span-2">
          <div className="grid gap-4 sm:grid-cols-2">
            <PriceBox label="At the counter (walk-in)" price={p.retail_price} sold={p.sold_retail} symbol={symbol} />
            <PriceBox label="Wholesale customers" price={p.wholesale_price} sold={p.sold_wholesale} symbol={symbol} />
          </div>
          <p className="mt-4 text-sm text-cocoa-600">
            {p.unit_detail.allow_decimal
              ? `Sold by weight: the price is for 1 ${symbol}, and the cashier enters the weight in ${symbol} (up to ${p.unit_detail.decimal_places} decimals).`
              : `Sold by the ${symbol === 'pcs' ? 'piece' : (unit?.name.toLowerCase() ?? symbol)}: the price is for one.`}
          </p>
        </Card>

        <Card title="About" icon={<Package />}>
          <dl className="space-y-3 text-sm">
            <Fact label="Category">{p.category_name}</Fact>
            <Fact label="Sold by">{soldByLabel(unit ?? { name: p.unit_detail.code, ...p.unit_detail })}</Fact>
            <Fact label="Made">
              {p.is_manufactured ? (
                <span className="inline-flex items-center gap-1.5">
                  <ChefHat aria-hidden className="size-4 text-gold-600" /> In our kitchen
                </span>
              ) : (
                'Bought in and resold'
              )}
            </Fact>
            <Fact label="Stock">{p.track_stock ? 'Counted' : 'Not counted'}</Fact>
            {p.description && <Fact label="Notes">{p.description}</Fact>}
            <Fact label="Added">{dateTime.format(new Date(p.created_at))}</Fact>
            <Fact label="Last changed">{dateTime.format(new Date(p.updated_at))}</Fact>
          </dl>
        </Card>
      </div>

      {p.is_pack ? <PackOf product={p} /> : p.unit_detail.allow_decimal && <Packs product={p} />}
    </>
  )
}

function PriceBox({ label, price, sold, symbol }: { label: string; price: string | null; sold: boolean; symbol: string }) {
  return (
    <div className="rounded-xl bg-cream-50 p-4 ring-1 ring-cocoa-900/5">
      <p className="text-sm font-medium text-cocoa-600">{label}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${sold ? 'text-cocoa-900' : 'text-cocoa-500 text-lg italic'}`}>
        {formatUnitPrice(price, sold, symbol)}
      </p>
    </div>
  )
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex justify-between gap-4">
      <dt className="text-cocoa-600">{label}</dt>
      <dd className="text-right font-medium text-cocoa-900">{children}</dd>
    </div>
  )
}

/** A weighed product's fixed-weight packs, with "Add a pack". */
function Packs({ product: p }: { product: ProductDetail }) {
  return (
    <Card
      title="Fixed-weight packs"
      icon={<PackagePlus />}
      action={
        <Can need="catalog.manage">
          <Link to={`/products/new?pack_of=${p.id}`} className="text-sm font-medium text-gold-600 hover:underline">
            Add a pack
          </Link>
        </Can>
      }
    >
      {p.packs.length === 0 ? (
        <EmptyState icon={<PackagePlus />} title="No packs">
          Packs are ready-weighed pieces of {p.name}, e.g. 250 g or 500 g, with their own prices.
        </EmptyState>
      ) : (
        <ul className="divide-y divide-cocoa-900/8">
          {p.packs.map((pack) => (
            <li key={pack.id} className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 py-3">
              <div>
                <Link to={`/products/${pack.id}`} className="font-medium text-cocoa-900 hover:underline">
                  {pack.name}
                </Link>
                <p className="text-xs text-cocoa-500">
                  {pack.code} · {formatPackWeight(pack.pack_weight)} {!pack.is_active && '· deactivated'}
                </p>
              </div>
              <p className="text-sm text-cocoa-700 tabular-nums">
                Counter {formatUnitPrice(pack.retail_price, pack.retail_price !== null, 'pcs')} · Wholesale{' '}
                {formatUnitPrice(pack.wholesale_price, pack.wholesale_price !== null, 'pcs')}
              </p>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}

/** For a pack: the weighed product it's made of. */
function PackOf({ product: p }: { product: ProductDetail }) {
  return (
    <Card title="Pack of" icon={<Package />}>
      <p className="text-sm text-cocoa-700">
        One pack is <span className="font-semibold text-cocoa-900">{formatPackWeight(p.pack_weight)}</span> of{' '}
        <Link to={`/products/${p.pack_of}`} className="font-semibold text-gold-600 hover:underline">
          {p.pack_of_name}
        </Link>
        , sold by the piece at its own price.
      </p>
    </Card>
  )
}

function ActiveButton({ product }: { product: ProductDetail }) {
  const setActive = useSetProductActive()
  const toast = useToast()
  const next = !product.is_active
  return (
    <Button
      variant="secondary"
      size="md"
      loading={setActive.isPending}
      loadingText={next ? 'Activating…' : 'Deactivating…'}
      onClick={() =>
        setActive.mutate(
          { id: product.id, active: next },
          {
            onSuccess: (saved) => {
              toast.show({
                title: next ? 'Back on sale' : 'Deactivated',
                message: next ? `${saved.name} shows on the billing screens again.` : `${saved.name} no longer shows on the billing screens.`,
              })
              for (const warning of saved.warnings)
                toast.show({
                  tone: 'warning',
                  title: warning.message,
                  message: Array.isArray(warning.details.packs) ? (warning.details.packs as string[]).join(', ') : undefined,
                })
            },
            onError: (e) => toast.show({ tone: 'error', title: `Couldn't ${next ? 'activate' : 'deactivate'}`, message: errorMessage(e) }),
          },
        )
      }
    >
      {next ? 'Activate' : 'Deactivate'}
    </Button>
  )
}
