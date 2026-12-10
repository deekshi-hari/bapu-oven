import { useState, type FormEvent } from 'react'
import { ArrowLeft, CircleCheck, ExternalLink, IndianRupee, MapPin, Phone, TriangleAlert, User } from 'lucide-react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'

import type { WithWarnings } from '../../api/catalogTypes.ts'
import { ApiError } from '../../api/client.ts'
import { useCustomer, useSaveCustomer } from '../../api/customers.ts'
import type { CustomerDetail, CustomerInput } from '../../api/customerTypes.ts'
import Alert from '../../components/ui/Alert.tsx'
import Button from '../../components/ui/Button.tsx'
import Card from '../../components/ui/Card.tsx'
import LoadError from '../../components/ui/LoadError.tsx'
import PageHeader from '../../components/ui/PageHeader.tsx'
import Skeleton from '../../components/ui/Skeleton.tsx'
import TextField from '../../components/ui/TextField.tsx'
import Textarea from '../../components/ui/Textarea.tsx'
import { useToast } from '../../components/ui/toastContext.ts'
import { errorMessage, fieldErrorsFrom } from '../../lib/errors.ts'
import { googleMapsLink } from '../../lib/maps.ts'
import NotFoundPage from '../system/NotFoundPage.tsx'
import LocationPicker from './LocationPicker.tsx'
import { locationGiven, NO_LOCATION, type LocationValue } from './locationValue.ts'

/** The text boxes (everything is text while typing). */
interface FormState {
  name: string
  phone: string
  contact_person: string
  alt_phone: string
  address: string
  notes: string
  credit_limit: string
}

const TEXT_FIELDS = ['name', 'phone', 'contact_person', 'alt_phone', 'address', 'notes'] as const

function fromCustomer(c?: CustomerDetail): FormState {
  return {
    name: c?.name ?? '',
    phone: c?.phone ?? '',
    contact_person: c?.contact_person ?? '',
    alt_phone: c?.alt_phone ?? '',
    address: c?.address ?? '',
    notes: c?.notes ?? '',
    credit_limit: '0',
  }
}

/**
 * Page 15: Add / edit customer (FRONTEND_PLAN.md §6.4). Owner and Manager
 * (`customers.manage`, checked by the route). A wholesale customer needs a
 * name, phone, text address and map location; the server checks everything
 * and its messages appear next to the right field. Warnings after saving
 * (same phone as another customer, a place outside India) are shown with
 * what to do; the customer is saved either way.
 */
export default function CustomerFormPage() {
  const { id } = useParams()
  const editing = id !== undefined
  const customer = useCustomer(editing ? Number(id) : undefined)

  if (!editing) return <CustomerForm />
  if (customer.isError && customer.error instanceof ApiError && customer.error.status === 404) return <NotFoundPage />
  if (customer.isError) return <LoadError what="this customer" error={customer.error} onRetry={() => void customer.refetch()} />
  if (customer.isPending)
    return (
      <div className="mx-auto max-w-3xl space-y-4">
        <Skeleton className="h-10 w-64" />
        <Skeleton className="h-64 w-full" />
      </div>
    )
  return <CustomerForm customer={customer.data} />
}

function CustomerForm({ customer }: { customer?: CustomerDetail }) {
  const navigate = useNavigate()
  const toast = useToast()
  const [params] = useSearchParams()
  const save = useSaveCustomer()
  const walkIn = customer?.is_walk_in === true
  const hasLocation = Boolean(customer?.latitude && customer.longitude)
  const [form, setForm] = useState<FormState>(() => fromCustomer(customer))
  const [location, setLocation] = useState<LocationValue>(NO_LOCATION)
  const [changingLocation, setChangingLocation] = useState(!hasLocation || params.get('location') === '1')
  const [saved, setSaved] = useState<WithWarnings<CustomerDetail> | null>(null)
  const [missing, setMissing] = useState<Record<string, string>>({})
  const set = (changes: Partial<FormState>) => {
    setForm((f) => ({ ...f, ...changes }))
    setMissing((m) => Object.fromEntries(Object.entries(m).filter(([field]) => !(field in changes))))
  }

  // What's missing is checked here first (all at once); everything else by the server.
  const errors = { ...fieldErrorsFrom(save.error), ...missing }
  const code = save.error instanceof ApiError ? save.error.code : ''
  // The location messages: the server's own words for a bad link or place (they say what to do).
  const locationError =
    code === 'MAP_LINK_NO_COORDINATES' || code === 'INVALID_LOCATION'
      ? errorMessage(save.error)
      : (errors.location ?? errors.map_link ?? errors.latitude ?? errors.longitude)

  function checkRequired(): boolean {
    const needed: Record<string, string> = {}
    if (!form.name.trim()) needed.name = walkIn ? 'Type a name.' : "Type the customer's name."
    if (!walkIn) {
      if (!form.phone.trim()) needed.phone = 'A wholesale customer needs a phone number.'
      if (!form.address.trim()) needed.address = 'A wholesale customer needs an address.'
      if (changingLocation && !customer && !locationGiven(location)) {
        needed.location = 'A wholesale customer needs a map location: use your current location, paste a Google Maps link, or type the coordinates.'
      }
    }
    setMissing(needed)
    return Object.keys(needed).length === 0
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    save.reset()
    if (!checkRequired()) {
      window.scrollTo({ top: 0, behavior: 'smooth' })
      return
    }
    const input: CustomerInput = {}
    for (const field of walkIn ? (['name'] as const) : TEXT_FIELDS) {
      if (!customer || form[field].trim() !== (customer[field] ?? '')) input[field] = form[field].trim()
    }
    if (!customer) input.credit_limit = form.credit_limit.trim() || '0'
    if (!walkIn && changingLocation && (locationGiven(location) || !customer)) {
      if (location.method === 'link') input.map_link = location.link.trim()
      else if (locationGiven(location)) {
        input.latitude = location.latitude.trim()
        input.longitude = location.longitude.trim()
      }
    }
    if (customer && Object.keys(input).length === 0) {
      toast.show({ tone: 'info', title: 'Nothing changed' })
      navigate('/customers')
      return
    }
    save.mutate(
      { id: customer?.id, input },
      {
        onSuccess: (result) => {
          if (result.warnings.length) {
            setSaved(result)
            window.scrollTo({ top: 0, behavior: 'smooth' })
            return
          }
          toast.show({ title: customer ? 'Customer saved' : 'Customer added', message: `${result.name} (${result.code})` })
          navigate('/customers')
        },
        onError: () => window.scrollTo({ top: 0, behavior: 'smooth' }),
      },
    )
  }

  if (saved) {
    return (
      <SavedWithWarnings
        customer={saved}
        added={!customer}
        onEditLocation={() => {
          setSaved(null)
          setChangingLocation(true)
          setLocation(NO_LOCATION)
          if (!customer) navigate(`/customers/${saved.id}/edit?location=1`, { replace: true })
        }}
      />
    )
  }

  const back = (
    <Link to="/customers" className="inline-flex items-center gap-1 text-sm font-medium text-gold-600 hover:underline">
      <ArrowLeft aria-hidden className="size-4" /> Customers
    </Link>
  )

  return (
    <form onSubmit={submit} className="mx-auto max-w-3xl space-y-6" noValidate>
      <PageHeader
        back={back}
        title={customer ? `Edit ${customer.name}` : 'Add a customer'}
        subtitle={
          customer
            ? `${customer.code} · the code can't change`
            : 'A wholesale customer. The code (C0001 …) is given automatically.'
        }
      />
      {save.isError && <Alert title="Couldn't save">{errorMessage(save.error)}</Alert>}
      {Object.keys(missing).length > 0 && (
        <Alert title="Some details are missing">Fill in the boxes marked in red.</Alert>
      )}

      {walkIn ? (
        <Card title="The walk-in customer">
          <TextField
            label="Name shown on counter bills"
            value={form.name}
            maxLength={120}
            onChange={(e) => set({ name: e.target.value })}
            error={errors.name}
            hint="Counter bills are for this one anonymous customer; only its name can change."
          />
        </Card>
      ) : (
        <>
          <Card title="Details">
            <div className="grid gap-5 sm:grid-cols-2">
              <TextField
                className="sm:col-span-2"
                label="Name"
                icon={<User />}
                value={form.name}
                maxLength={120}
                autoFocus={!customer}
                placeholder="e.g. Hotel Sagar"
                onChange={(e) => set({ name: e.target.value })}
                error={errors.name}
                hint="The shop or business name, printed on bills. Must be unique."
              />
              <TextField
                label="Phone"
                icon={<Phone />}
                type="tel"
                inputMode="tel"
                autoComplete="off"
                value={form.phone}
                placeholder="98450 12345"
                onChange={(e) => set({ phone: e.target.value })}
                error={errors.phone}
                hint="10 digits. +91, spaces or a leading 0 are fine."
              />
              <TextField
                label="Contact person (optional)"
                value={form.contact_person}
                maxLength={80}
                placeholder="e.g. Ramesh"
                onChange={(e) => set({ contact_person: e.target.value })}
                error={errors.contact_person}
              />
              <TextField
                label="Other phone (optional)"
                icon={<Phone />}
                type="tel"
                inputMode="tel"
                autoComplete="off"
                value={form.alt_phone}
                onChange={(e) => set({ alt_phone: e.target.value })}
                error={errors.alt_phone}
              />
              <Textarea
                className="sm:col-span-2"
                label="Notes (optional)"
                rows={2}
                value={form.notes}
                onChange={(e) => set({ notes: e.target.value })}
                error={errors.notes}
                placeholder="e.g. Delivery before 7 am, back door"
              />
            </div>
          </Card>

          <Card title="Address">
            <Textarea
              label="Address"
              rows={3}
              value={form.address}
              onChange={(e) => set({ address: e.target.value })}
              error={errors.address}
              placeholder="Door number, street, area, town"
              hint="As it should appear on bills."
            />
          </Card>

          <Card title="Map location" icon={<MapPin />}>
            {changingLocation ? (
              <div className="space-y-3">
                <LocationPicker
                  value={location}
                  onChange={(next) => {
                    setLocation(next)
                    setMissing(({ location: _done, ...rest }) => rest)
                  }}
                  error={locationError}
                />
                {hasLocation && (
                  <button
                    type="button"
                    onClick={() => {
                      setChangingLocation(false)
                      setLocation(NO_LOCATION)
                    }}
                    className="text-sm font-medium text-gold-600 hover:underline"
                  >
                    Keep the saved location
                  </button>
                )}
              </div>
            ) : (
              <SavedLocation customer={customer as CustomerDetail} onChange={() => setChangingLocation(true)} />
            )}
          </Card>

          {!customer && (
            <Card title="Credit">
              <TextField
                label="Credit limit"
                className="sm:max-w-xs"
                icon={<IndianRupee />}
                inputMode="decimal"
                value={form.credit_limit}
                onChange={(e) => set({ credit_limit: e.target.value })}
                error={errors.credit_limit}
                hint="0 means they normally pay cash. A bill on credit is still possible, with a warning to tick."
              />
              <p className="mt-3 text-sm text-cocoa-600">
                Credit bills are due the next day. Later changes to the limit need a reason and are kept in the audit log.
              </p>
            </Card>
          )}
        </>
      )}

      <div className="flex flex-col-reverse gap-2 border-t border-cocoa-900/10 pt-6 sm:flex-row sm:justify-end">
        <Button type="button" variant="secondary" size="md" onClick={() => navigate('/customers')}>
          Cancel
        </Button>
        <Button type="submit" size="md" loading={save.isPending} loadingText="Saving…">
          {customer ? 'Save changes' : 'Add customer'}
        </Button>
      </div>
    </form>
  )
}

/** Editing: the location already saved, with a way to change it (it can't be removed). */
function SavedLocation({ customer, onChange }: { customer: CustomerDetail; onChange: () => void }) {
  const lat = customer.latitude ?? ''
  const lng = customer.longitude ?? ''
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-cream-100 p-4 ring-1 ring-gold-300/70 ring-inset">
      <div>
        <p className="text-sm text-cocoa-700">Saved location</p>
        <p className="font-mono text-lg font-semibold text-cocoa-900">
          {lat}, {lng}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <a
          href={googleMapsLink(lat, lng)}
          target="_blank"
          rel="noreferrer"
          className="inline-flex h-11 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-cocoa-900 ring-1 ring-cocoa-900/15 ring-inset hover:bg-cream-50"
        >
          <ExternalLink aria-hidden className="size-4" /> Check on Google Maps
        </a>
        <button
          type="button"
          onClick={onChange}
          className="inline-flex h-11 items-center gap-2 rounded-xl bg-cocoa-900 px-4 text-sm font-semibold text-cream-50 hover:bg-cocoa-800"
        >
          <MapPin aria-hidden className="size-4" /> Change location
        </button>
      </div>
    </div>
  )
}

/** Saved, but with something to check: the same phone as another customer, or a place outside India. */
function SavedWithWarnings({
  customer,
  added,
  onEditLocation,
}: {
  customer: WithWarnings<CustomerDetail>
  added: boolean
  onEditLocation: () => void
}) {
  const navigate = useNavigate()
  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader title={added ? 'Customer added' : 'Customer saved'} subtitle={`${customer.name} · ${customer.code}`} />
      <div className="flex items-start gap-3 rounded-2xl bg-green-50 px-5 py-4 text-green-900 ring-1 ring-green-200">
        <CircleCheck aria-hidden className="mt-0.5 size-5 shrink-0 text-paid" />
        <p>
          <span className="font-semibold">{customer.name}</span> is saved. Please check {customer.warnings.length === 1 ? 'this' : 'these'}:
        </p>
      </div>
      <ul className="space-y-3">
        {customer.warnings.map((w) => (
          <li key={w.code} className="rounded-2xl bg-amber-50 px-5 py-4 text-sm text-amber-950 ring-1 ring-amber-200">
            <p className="flex items-start gap-2 font-medium">
              <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-credit" />
              {w.code === 'POSSIBLE_DUPLICATE'
                ? 'Another customer has the same phone number. Check it isn’t the same customer added twice.'
                : w.code === 'LOCATION_OUTSIDE_INDIA'
                  ? 'This location is outside India. Are latitude and longitude the wrong way round?'
                  : w.message}
            </p>
            {w.code === 'POSSIBLE_DUPLICATE' && Array.isArray(w.details.matches) && (
              <ul className="mt-2 ml-6 list-disc space-y-0.5">
                {(w.details.matches as { id: number; code: string; name: string }[]).map((m) => (
                  <li key={m.id}>
                    <Link to={`/customers?q=${encodeURIComponent(m.code)}`} className="font-semibold underline">
                      {m.name}
                    </Link>{' '}
                    ({m.code})
                  </li>
                ))}
              </ul>
            )}
            {w.code === 'LOCATION_OUTSIDE_INDIA' && (
              <button
                type="button"
                onClick={onEditLocation}
                className="mt-3 ml-6 inline-flex h-10 items-center gap-2 rounded-xl bg-cocoa-900 px-4 text-sm font-semibold text-cream-50 hover:bg-cocoa-800"
              >
                <MapPin aria-hidden className="size-4" /> Edit location
              </button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex justify-end border-t border-cocoa-900/10 pt-6">
        <Button size="md" onClick={() => navigate('/customers')}>
          Done
        </Button>
      </div>
    </div>
  )
}
