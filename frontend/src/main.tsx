import '@fontsource-variable/inter'
import '@fontsource/playfair-display/600.css'
import '@fontsource/playfair-display/700.css'
import './index.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClientProvider } from '@tanstack/react-query'
import { RouterProvider } from 'react-router'

import { queryClient } from './api/queryClient.ts'
import AuthProvider from './auth/AuthProvider.tsx'
import ToastProvider from './components/ui/ToastProvider.tsx'
import { router } from './routes.tsx'

/**
 * The app's providers, outermost first:
 *   QueryClientProvider - the shared cache for server data
 *   AuthProvider        - who is signed in (clears the cache on sign-out)
 *   ToastProvider       - short messages in the corner ("Saved")
 *   RouterProvider      - pages and addresses
 */
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ToastProvider>
          <RouterProvider router={router} />
        </ToastProvider>
      </AuthProvider>
    </QueryClientProvider>
  </StrictMode>,
)
