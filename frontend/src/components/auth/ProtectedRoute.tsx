import { Navigate, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuth } from '../../context/AuthContext'
import type { UserRole } from '../../types/api'
import { Card, LoadingState } from '../ui/Primitives'

export function ProtectedRoute({
  children,
  requiredRoles,
}: {
  children: ReactNode
  requiredRoles?: UserRole[]
}) {
  const { user, isLoading, isAuthenticated } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="page-wrap" style={{ minHeight: '60vh', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <LoadingState label="Verifying session…" />
      </div>
    )
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" state={{ from: location.pathname }} replace />
  }

  if (requiredRoles && !requiredRoles.includes(user.role)) {
    return (
      <div className="page-wrap">
        <Card style={{ padding: '24px' }}>
          <h2 style={{ margin: '0 0 8px' }}>Access restricted</h2>
          <p className="muted-copy" style={{ margin: 0 }}>
            Your account role (<strong>{user.role}</strong>) does not have permission to access this view.
            Contact an administrator if you require elevated privileges.
          </p>
        </Card>
      </div>
    )
  }

  return <>{children}</>
}
