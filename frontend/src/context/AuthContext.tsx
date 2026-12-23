import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { endpoints, setAccessToken, setOnUnauthorized } from '../services/api'
import type { AuthSession, AuthUser } from '../types/api'

interface AuthContextValue {
  user: AuthUser | null
  isLoading: boolean
  isAuthenticated: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

// Deduplicate concurrent silent refresh calls (e.g., React StrictMode double-mount)
// so rotating refresh tokens are never sent twice and falsely revoked for reuse.
let inFlightRefresh: Promise<AuthSession> | null = null

function refreshSessionOnce(): Promise<AuthSession> {
  if (!inFlightRefresh) {
    inFlightRefresh = endpoints.auth
      .refresh()
      .then((res) => res.data)
      .finally(() => {
        window.setTimeout(() => {
          inFlightRefresh = null
        }, 250)
      })
  }
  return inFlightRefresh
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  const applySession = useCallback((session: AuthSession) => {
    setAccessToken(session.access_token)
    setUser(session.user)
  }, [])

  const clearSession = useCallback(() => {
    setAccessToken(null)
    setUser(null)
  }, [])

  useEffect(() => {
    setOnUnauthorized(clearSession)
    return () => setOnUnauthorized(null)
  }, [clearSession])

  useEffect(() => {
    let active = true
    ;(async () => {
      try {
        const session = await refreshSessionOnce()
        if (active) applySession(session)
      } catch {
        if (active) clearSession()
      } finally {
        if (active) setIsLoading(false)
      }
    })()
    return () => {
      active = false
    }
  }, [applySession, clearSession])

  const login = useCallback(async (email: string, password: string) => {
    const res = await endpoints.auth.login({ email, password })
    applySession(res.data)
  }, [applySession])

  const register = useCallback(async (email: string, password: string) => {
    const res = await endpoints.auth.register({ email, password })
    applySession(res.data)
  }, [applySession])

  const logout = useCallback(async () => {
    try {
      await endpoints.auth.logout()
    } finally {
      clearSession()
    }
  }, [clearSession])

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: user !== null,
      login,
      register,
      logout,
    }),
    [user, isLoading, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>.')
  return ctx
}
