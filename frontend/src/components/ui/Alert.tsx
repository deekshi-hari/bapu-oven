import type { ReactNode } from 'react'
import { CircleAlert, Info, TriangleAlert } from 'lucide-react'

type Tone = 'error' | 'warning' | 'info'

const TONES: Record<Tone, { box: string; icon: ReactNode }> = {
  error: {
    box: 'bg-red-50 text-red-900 ring-red-200',
    icon: <CircleAlert className="size-5 text-red-600" />,
  },
  warning: {
    box: 'bg-amber-50 text-amber-950 ring-amber-200',
    icon: <TriangleAlert className="size-5 text-amber-600" />,
  },
  info: {
    box: 'bg-cream-100 text-cocoa-900 ring-gold-300',
    icon: <Info className="size-5 text-gold-600" />,
  },
}

interface AlertProps {
  tone?: Tone
  title?: string
  children: ReactNode
}

/** A message box: server errors (red), warnings (amber) and notes (cream). */
export default function Alert({ tone = 'error', title, children }: AlertProps) {
  const { box, icon } = TONES[tone]
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`flex gap-3 rounded-xl px-4 py-3 text-sm ring-1 ring-inset ${box}`}
    >
      <span aria-hidden className="mt-0.5 shrink-0">
        {icon}
      </span>
      <div>
        {title && <p className="font-semibold">{title}</p>}
        <div className={title ? 'mt-0.5' : ''}>{children}</div>
      </div>
    </div>
  )
}
