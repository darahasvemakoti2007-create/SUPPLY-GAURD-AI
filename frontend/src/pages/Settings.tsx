import { useState } from 'react'
import type { FormEvent } from 'react'
import { KeyRound, ShieldCheck } from 'lucide-react'
import { Badge, Button, Card } from '../components/ui/Primitives'
import { useAuth } from '../context/AuthContext'
import { ApiError, endpoints, setAccessToken } from '../services/api'

export function Settings() {
  const { user } = useAuth()
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setSuccess(null)
    if (newPassword !== confirmPassword) {
      setError('New passwords do not match.')
      return
    }
    setSubmitting(true)
    try {
      const res = await endpoints.auth.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
      })
      setAccessToken(res.data.access_token)
      setCurrentPassword('')
      setNewPassword('')
      setConfirmPassword('')
      setSuccess('Password updated successfully. All other active sessions have been revoked.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to update password.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        ACCOUNT / SETTINGS
        <Badge tone="green">{user?.role ?? 'USER'}</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Account Settings</h1>
          <p>Review your authenticated profile and manage your Argon2id-protected password.</p>
        </div>
      </div>

      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Profile</h2>
              <p>Authenticated session metadata (read-only).</p>
            </div>
            <ShieldCheck size={16} style={{ color: '#e5b869' }} />
          </div>
          <div className="cc-stat-list">
            <div className="cc-stat-row">
              <span>Email</span>
              <strong>{user?.email ?? '—'}</strong>
            </div>
            <div className="cc-stat-row">
              <span>Role</span>
              <strong>{user?.role ?? '—'}</strong>
            </div>
            <div className="cc-stat-row">
              <span>Status</span>
              <strong>{user?.is_active ? 'Active' : 'Inactive'}</strong>
            </div>
            <div className="cc-stat-row">
              <span>Member since</span>
              <strong>{user?.created_at ? new Date(user.created_at).toLocaleDateString() : '—'}</strong>
            </div>
          </div>
        </Card>

        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Change Password</h2>
              <p>Minimum 8 characters with at least one letter and one number.</p>
            </div>
            <KeyRound size={16} style={{ color: '#e5b869' }} />
          </div>

          <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '12px' }}>
            <label style={{ display: 'grid', gap: '6px', fontSize: '0.82rem' }}>
              <span>Current password</span>
              <input
                type="password"
                required
                autoComplete="current-password"
                className="control-input"
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
              />
            </label>
            <label style={{ display: 'grid', gap: '6px', fontSize: '0.82rem' }}>
              <span>New password</span>
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                className="control-input"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </label>
            <label style={{ display: 'grid', gap: '6px', fontSize: '0.82rem' }}>
              <span>Confirm new password</span>
              <input
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                className="control-input"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </label>

            {error && (
              <div role="alert" style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(239,68,68,0.12)', color: '#fca5a5', fontSize: '0.82rem' }}>
                {error}
              </div>
            )}
            {success && (
              <div role="status" style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(16,185,129,0.12)', color: '#6ee7b7', fontSize: '0.82rem' }}>
                {success}
              </div>
            )}

            <div>
              <Button type="submit" className="btn-primary" disabled={submitting} style={{ padding: '9px 16px' }}>
                {submitting ? 'Updating…' : 'Update password'}
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </section>
  )
}
