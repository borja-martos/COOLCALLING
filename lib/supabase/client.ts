import { createBrowserClient } from '@supabase/ssr'

export function createClient() {
  // Si el usuario eligió NO recordar sesión, usamos sessionStorage
  // (se borra al cerrar el navegador). Si no, localStorage por defecto.
  const useSession =
    typeof window !== 'undefined' &&
    !!window.sessionStorage.getItem('cc_session_only')

  return createBrowserClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    useSession
      ? { auth: { storage: window.sessionStorage, persistSession: true } }
      : {}
  )
}
