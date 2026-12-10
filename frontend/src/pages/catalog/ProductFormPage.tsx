import { useState, type FormEvent, type ReactNode } from 'react'
import { ArrowLeft, IndianRupee } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import { useAllCategories, useAllUnits, useProduct, useProducts, useSaveProduct } from '../../api/catalog.ts'
import type { ProductDetail, ProductInput } from '../../api/catalogTypes.ts'
import { ApiError } from '../../api/client.ts'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Card from '../../components/ui/Card.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Select from '../../components/ui/Select.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import Switch from '../../components/ui/Switch.tsx'
import TextField from '../../components/ui/TextField.tsx'
import Textarea from '../../components/ui/Textarea.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { formatPackWeight } from '../../lib/catalogFormat.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'
import NotFoundPage from '../system/NotFoundPage.tsx'

const PACK_PRESETS = ['0.250', '0.500', '1.000']

/** What the form holds while someone types (text boxes hold text). */
interface FormState {
  name: string
  category: string
  unit: string
  isPack: boolean
  packOf: string
  packWeight: string
  soldRetail: boolean
  retailPrice: string
  soldWholesale: boolean
  wholesalePrice: string
  isManufactured: boolean
  trackStock: boolean
  description: string
}

function fromProduct(p: ProductDetail): FormState {
  return {
    name: p.name,
    category: String(p.category),
    unit: String(p.unit),
    isPack: p.is_pack,
    packOf: p.pack_of ? String(p.pack_of) : '',
    packWeight: p.pack_weight ?? '',
    soldRetail: p.sold_retail,
    retailPrice: p.retail_price ?? '',
    soldWholesale: p.sold_wholesale,
    wholesalePrice: p.wholesale_price ?? '',
    isManufactured: p.is_manufactured,
    trackStock: p.track_stock,
    description: p.description,
  }
}

const EMPTY: FormState = {
  name: '',
  category: '',
  unit: '',
  isPack: false,
  packOf: '',
  packWeight: '',
  soldRetail: true,
  retailPrice: '',
  soldWholesale: true,
  wholesalePrice: '',
  isManufactured: true,
  trackStock: true,
  description: '',
}

/**
 * Page 19: Add / edit product (FRONTEND_PLAN.md §6.5). Owner and Manager
 * (`catalog.manage`, checked by the route). The server checks every rule
 * (unique name, a price for each channel it's sold on, the pack rules, the
 * unit lock once billed) and its messages appear next to the right field.
 */
export default function ProductFormPage() {
  const { id } = useParams()
  const editing = id !== undefined
  const product = useProduct(editing ? Number(id) : Number.NaN)

  if (!editing) return <ProductForm />
  if (product.isError && product.error instanceof ApiError && product.error.status === 404) return <NotFoundPage />
  if (product.isError)
    return <LoadError what="this product" error={product.error} onRetry={() => void product.refetch()} />
  if (product.isPending)
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  return <ProductForm product={product.data} />
}

function ProductForm({ product }: { product?: ProductDetail }) {
  const navigate = useNavigate()
  const toast = useToast()
  const save = useSaveProduct()
  const [params] = useSearchParams()
  const { data: units } = useAllUnits()
  const { data: categories } = useAllCategories()
  // A pack is made of a product sold by weight: any unit that allows decimals (kg, g …).
  const { data: candidates } = useProducts({ is_pack: false, is_active: true, page_size: 200 })

  const [form, setForm] = useState<FormState>(() => {
    if (product) return fromProduct(product)
    const packOf = params.get('pack_of')
    return packOf ? { ...EMPTY, isPack: true, packOf } : EMPTY
  })
  const set = (changes: Partial<FormState>) => setForm((f) => ({ ...f, ...changes }))

  const pcs = units?.find((u) => u.code === 'PCS')
  const selectedUnit = units?.find((u) => String(u.id) === form.unit)
  const weighed = candidates?.results.filter((p) => units?.find((u) => u.id === p.unit)?.allow_decimal)
  const base = weighed?.find((p) => String(p.id) === form.packOf)
  const symbol = form.isPack ? 'pcs' : (selectedUnit?.symbol ?? 'unit')

  // A new pack: its category and name usually follow the weighed product's.
  const packNameSuggestion = base && form.packWeight ? `${base.name} ${formatPackWeight(form.packWeight)}` : ''

  const errors = fieldErrorsFrom(save.error)
  // The server's summary ("A price is missing.") at the top; details next to the fields.
  const topError = save.isError ? errorMessage(save.error) : null

  function submit(event: FormEvent) {
    event.preventDefault()
    const input: ProductInput = {
      name: form.name || packNameSuggestion,
      category: Number(form.category) || (base?.category ?? 0),
      unit: form.isPack ? (pcs?.id ?? 0) : Number(form.unit),
      retail_price: form.soldRetail ? form.retailPrice || null : null,
      wholesale_price: form.soldWholesale ? form.wholesalePrice || null : null,
      sold_retail: form.soldRetail,
      sold_wholesale: form.soldWholesale,
      pack_of: form.isPack ? Number(form.packOf) || null : null,
      pack_weight: form.isPack ? form.packWeight || null : null,
      is_manufactured: form.isManufactured,
      track_stock: form.trackStock,
      description: form.description,
    }
    save.mutate(
      { id: product?.id, input },
      {
        onSuccess: (saved) => {
          toast.show({ title: product ? 'Product saved' : 'Product added', message: `${saved.name} (${saved.code})` })
          for (const warning of saved.warnings) toast.show({ tone: 'warning', title: warning.message })
          navigate(`/products/${saved.id}`, { replace: !product })
        },
        onError: () => window.scrollTo({ top: 0, behavior: 'smooth' }),
      },
    )
  }

  const backTo = product ? `/products/${product.id}` : '/products'

  return (
    <form onSubmit={submit} className="mx-auto max-w-3xl space-y-6" noValidate>
      <PageHeader
        back={
          <Link to={backTo} className="inline-flex items-center gap-1 text-sm font-medium text-gold-600 hover:underline">
            <ArrowLeft aria-hidden className="size-4" /> {product ? product.name : 'Products'}
          </Link>
        }
        title={product ? `Edit ${product.name}` : form.isPack ? 'Add a pack' : 'Add a product'}
        subtitle={product ? `${product.code} · the code can't change` : 'The code (P0025 …) is given automatically.'}
      />
      {topError && <Alert title="Couldn't save">{topError}</Alert>}
      {categories && !categories.some((c) => c.is_active) && (
        <Alert tone="info" title="Add a category first">
          Every product belongs to a category (a tab on the billing screens).{' '}
          <Link to="/categories" className="font-semibold underline">
            Go to Categories
          </Link>
        </Alert>
      )}

      <Card title="The product">
        <div className="space-y-5">
          <TextField
            label="Name"
            value={form.name}
            maxLength={120}
            autoFocus={!product}
            placeholder={packNameSuggestion || 'e.g. Egg Puff'}
            hint={!form.name && packNameSuggestion ? `Leave empty to use "${packNameSuggestion}".` : 'Printed on bills. Must be unique.'}
            onChange={(e) => set({ name: e.target.value })}
            error={errors.name}
          />
          <Select
            label="Category"
            value={form.category}
            onChange={(e) => set({ category: e.target.value })}
            error={errors.category}
            hint={form.isPack && !form.category && base ? `Leave empty to use ${base.category_name}.` : 'The tab it appears under on the billing screens.'}
          >
            <option value="">Choose a category…</option>
            {categories
              ?.filter((c) => c.is_active || String(c.id) === form.category)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                  {c.is_active ? '' : ' (deactivated)'}
                </option>
              ))}
          </Select>
        </div>
      </Card>

      <Card title="How it's sold">
        <div className="space-y-5">
          <Switch
            checked={form.isPack}
            onChange={(isPack) => set({ isPack })}
            label="Fixed-weight pack"
            description="A ready-weighed piece of a product sold by weight, e.g. Plum Cake 500 g, with its own price."
          />
          {form.isPack ? (
            <div className="space-y-5 rounded-xl bg-cream-50 p-4 ring-1 ring-cocoa-900/5">
              <Select
                label="Pack of"
                value={form.packOf}
                onChange={(e) => set({ packOf: e.target.value })}
                error={errors.pack_of}
                hint="The product sold by weight that this pack is made of."
              >
                <option value="">Choose a product sold by weight…</option>
                {weighed
                  ?.filter((p) => p.id !== product?.id)
                  .map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
              </Select>
              <fieldset>
                <legend className="mb-1.5 text-sm font-medium text-cocoa-800">Weight of one pack</legend>
                <div className="flex flex-wrap items-start gap-2">
                  {PACK_PRESETS.map((kg) => (
                    <button
                      key={kg}
                      type="button"
                      aria-pressed={form.packWeight === kg}
                      onClick={() => set({ packWeight: kg })}
                      className={`h-11 rounded-xl px-4 text-sm font-semibold ring-1 ring-inset ${form.packWeight === kg ? 'bg-cocoa-900 text-cream-50 ring-cocoa-900' : 'bg-white text-cocoa-900 ring-cocoa-900/20 hover:bg-cream-100'}`}
                    >
                      {formatPackWeight(kg)}
                    </button>
                  ))}
                  <TextField
                    label="Other weight (kg)"
                    className="w-40 [&_label]:sr-only"
                    inputMode="decimal"
                    placeholder="other, in kg"
                    value={PACK_PRESETS.includes(form.packWeight) ? '' : form.packWeight}
                    onChange={(e) => set({ packWeight: e.target.value })}
                    error={errors.pack_weight}
                  />
                </div>
              </fieldset>
              <p className="text-sm text-cocoa-600">Packs are sold by the piece, so their unit is Pieces.</p>
              {errors.unit && <p className="text-sm font-medium text-red-700">{errors.unit}</p>}
            </div>
          ) : (
            <Select
              label="Sold by"
              value={form.unit}
              onChange={(e) => set({ unit: e.target.value })}
              error={errors.unit}
              hint={
                product
                  ? "Once a product is on a bill, this can't change."
                  : 'Pieces: the cashier counts. Kilogram: the cashier enters the weight.'
              }
            >
              <option value="">Choose…</option>
              {units
                ?.filter((u) => u.is_active || String(u.id) === form.unit)
                .map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name} ({u.symbol})
                  </option>
                ))}
            </Select>
          )}
        </div>
      </Card>

      <Card title="Prices">
        <div className="space-y-6">
          <PriceRow
            label="Sold at the counter"
            description="To walk-in customers, at the retail price."
            checked={form.soldRetail}
            onToggle={(soldRetail) => set({ soldRetail })}
            price={form.retailPrice}
            onPrice={(retailPrice) => set({ retailPrice })}
            priceLabel="Retail price"
            symbol={symbol}
            error={errors.retail_price}
          />
          <PriceRow
            label="Sold to wholesale customers"
            description="One wholesale rate for every wholesale customer."
            checked={form.soldWholesale}
            onToggle={(soldWholesale) => set({ soldWholesale })}
            price={form.wholesalePrice}
            onPrice={(wholesalePrice) => set({ wholesalePrice })}
            priceLabel="Wholesale price"
            symbol={symbol}
            error={errors.wholesale_price}
          />
          {errors.sold_retail && <p className="text-sm font-medium text-red-700">{errors.sold_retail}</p>}
        </div>
      </Card>

      <Card title="More">
        <div className="space-y-5">
          <Switch
            checked={form.isManufactured}
            onChange={(isManufactured) => set({ isManufactured })}
            label="Made in our kitchen"
            description={form.isManufactured ? 'Baked or made here.' : 'Bought in and resold (e.g. soft drinks).'}
          />
          <Switch
            checked={form.trackStock}
            onChange={(trackStock) => set({ trackStock })}
            label="Count stock"
            description="Used when stock counting arrives."
          />
          <Textarea
            label="Notes (optional)"
            rows={3}
            value={form.description}
            onChange={(e) => set({ description: e.target.value })}
            error={errors.description}
          />
        </div>
      </Card>

      <div className="flex flex-col-reverse gap-2 border-t border-cocoa-900/10 pt-6 sm:flex-row sm:justify-end">
        <Button type="button" variant="secondary" size="md" onClick={() => navigate(backTo)}>
          Cancel
        </Button>
        <Button type="submit" size="md" loading={save.isPending} loadingText="Saving…">
          {product ? 'Save changes' : form.isPack ? 'Add pack' : 'Add product'}
        </Button>
      </div>
    </form>
  )
}

function PriceRow({
  label,
  description,
  checked,
  onToggle,
  price,
  onPrice,
  priceLabel,
  symbol,
  error,
}: {
  label: string
  description: ReactNode
  checked: boolean
  onToggle: (checked: boolean) => void
  price: string
  onPrice: (price: string) => void
  priceLabel: string
  symbol: string
  error?: string
}) {
  return (
    <div className="space-y-3">
      <Switch checked={checked} onChange={onToggle} label={label} description={description} />
      {checked && (
        <TextField
          label={`${priceLabel} (per ${symbol})`}
          className="sm:max-w-xs"
          inputMode="decimal"
          placeholder="0.00"
          icon={<IndianRupee />}
          trailing={<span className="text-sm text-cocoa-500">/ {symbol}</span>}
          value={price}
          onChange={(e) => onPrice(e.target.value)}
          error={error}
        />
      )}
    </div>
  )
}
