import { ChefHat, Package } from 'lucide-react'
import { Link } from 'react-router'

import Card from '../../components/ui/Card.tsx'

/** Home for kitchen staff: no money or sales figures (they don't have those permissions). */
export default function EmployeeWelcome() {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Card title="Products" icon={<Package />}>
        <p className="text-cocoa-700">See every product with its category, unit and prices.</p>
        <Link
          to="/products"
          className="mt-4 inline-flex h-11 items-center rounded-xl bg-cocoa-900 px-5 text-sm font-semibold text-cream-50 hover:bg-cocoa-800 focus-visible:ring-2 focus-visible:ring-gold-500 focus-visible:ring-offset-2 focus-visible:outline-none"
        >
          Open products
        </Link>
      </Card>
      <Card title="Kitchen screens" icon={<ChefHat />}>
        <p className="text-cocoa-700">
          Recipes, production batches and stock will appear here once those parts of the system are
          built.
        </p>
      </Card>
    </div>
  )
}
