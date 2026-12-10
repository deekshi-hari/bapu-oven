import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'

import { billingApi, billingKeys } from '../../api/billing.ts'
import { useToast } from '../../components/ui/toastContext.ts'
import { errorMessage } from '../../lib/errors.ts'
import { addOpenBill, MAX_TABS } from './useOpenBills.ts'

/**
 * Resume a held (or open) bill: set it back to OPEN on the server, add it to
 * this PC's bill tabs and go to the billing screen (FRONTEND_PLAN.md page 6).
 */
export function useResumeBill() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const toast = useToast()
  const resume = useMutation({
    mutationFn: (cartId: string) => billingApi.updateCart(cartId, { status: 'OPEN' }),
    onSuccess: (cart) => {
      queryClient.setQueryData(billingKeys.cart(cart.id), cart)
      void queryClient.invalidateQueries({ queryKey: billingKeys.carts })
      void queryClient.invalidateQueries({ queryKey: ['sales', 'carts'] })
    },
  })

  return {
    resuming: resume.isPending ? resume.variables : null,
    resume: (cartId: string) => {
      if (!addOpenBill(cartId)) {
        toast.show({ tone: 'info', title: `${MAX_TABS} bills are open on this PC`, message: 'Finish or hold one first, then resume this bill.' })
        return
      }
      resume.mutate(cartId, {
        onSuccess: () => void navigate('/billing'),
        onError: (error) => toast.show({ tone: 'error', title: 'Couldn’t resume the bill', message: errorMessage(error) }),
      })
    },
  }
}
