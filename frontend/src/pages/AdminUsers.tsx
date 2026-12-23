import { useCallback, useEffect, useState } from 'react'
import { RefreshCw, Shield } from 'lucide-react'
import { endpoints, ApiError } from '../services/api'
import { useAuth } from '../context/AuthContext'
import type { AuthUser, UserRole } from '../types/api'
import { Button, Card, ErrorState, LoadingState } from '../components/ui/Primitives'

const ROLES: UserRole[] = ['VIEWER', 'ANALYST', 'ADMIN']

export function AdminUsers() {
  const { user: currentUser } = useAuth()
  const [users, setUsers] = useState<AuthUser[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<string | null>(null)
  const [feedback, setFeedback] = useState<string | null>(null)

  const loadUsers = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await endpoints.admin.users({ limit: 100, offset: 0 })
      setUsers(res.data.items)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to load users.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadUsers()
  }, [loadUsers])

  const updateUser = async (target: AuthUser, patch: { role?: UserRole; is_active?: boolean }) => {
    setBusyId(target.id)
    setFeedback(null)
    setError(null)
    try {
      const res = await endpoints.admin.updateUser(target.id, patch)
      setUsers((prev) => prev.map((u) => (u.id === target.id ? res.data : u)))
      setFeedback(`Updated ${res.data.email} (${res.data.role}, ${res.data.is_active ? 'active' : 'inactive'}).`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Failed to update user.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="page-wrap">
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '16px', marginBottom: '20px', flexWrap: 'wrap' }}>
        <div>
          <p className="muted-copy" style={{ fontSize: '0.75rem', letterSpacing: '0.08em', textTransform: 'uppercase', margin: '0 0 4px' }}>Administration</p>
          <h1 style={{ margin: '0 0 6px' }}>User & Role Management</h1>
          <p className="muted-copy" style={{ margin: 0 }}>Manage RBAC roles and account activation. Password hashes and token secrets are never exposed.</p>
        </div>
        <Button onClick={loadUsers} disabled={loading} style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}>
          <RefreshCw size={14} /> Refresh
        </Button>
      </div>

      {feedback && (
        <div style={{ padding: '10px 14px', borderRadius: '8px', background: 'rgba(16,185,129,0.12)', color: '#6ee7b7', fontSize: '0.84rem', marginBottom: '12px' }}>
          {feedback}
        </div>
      )}

      <Card style={{ padding: '20px' }}>
        <div style={{ marginBottom: '14px' }}>
          <h2 style={{ margin: '0 0 4px', fontSize: '1rem' }}>Registered Accounts</h2>
          <p className="muted-copy" style={{ margin: 0, fontSize: '0.82rem' }}>{users.length} account(s)</p>
        </div>
        {loading && <LoadingState label="Loading accounts…" />}
        {!loading && error && <ErrorState message={error} onRetry={loadUsers} />}
        {!loading && !error && (
          <div style={{ overflowX: 'auto' }}>
            <table className="data-table" style={{ width: '100%' }}>
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Status</th>
                  <th>Created</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {users.map((u) => {
                  const isSelf = u.id === currentUser?.id
                  const isBusy = busyId === u.id
                  return (
                    <tr key={u.id}>
                      <td>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                          <Shield size={14} />
                          <span>{u.email}</span>
                          {isSelf && <span className="badge badge-neutral" style={{ fontSize: '0.68rem' }}>YOU</span>}
                        </div>
                      </td>
                      <td>
                        <select
                          aria-label={`Role for ${u.email}`}
                          value={u.role}
                          disabled={isSelf || isBusy}
                          onChange={(e) => updateUser(u, { role: e.target.value as UserRole })}
                          className="control-input"
                          style={{ padding: '4px 8px', fontSize: '0.8rem' }}
                        >
                          {ROLES.map((r) => (
                            <option key={r} value={r}>{r}</option>
                          ))}
                        </select>
                      </td>
                      <td>{u.is_active ? 'Active' : 'Inactive'}</td>
                      <td>{new Date(u.created_at).toLocaleDateString()}</td>
                      <td>
                        <Button
                          disabled={isSelf || isBusy}
                          onClick={() => updateUser(u, { is_active: !u.is_active })}
                          style={{ fontSize: '0.78rem', padding: '4px 10px' }}
                        >
                          {u.is_active ? 'Deactivate' : 'Activate'}
                        </Button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
