import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Moon, ShieldCheck, Sun, UserPlus } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { ApiError } from '../services/api'
import { SupplyChainGlobe3D } from '../components/ui/SupplyChainGlobe3D'
import { CinematicBackdrop } from '../components/ui/CinematicBackdrop'

export function Register() {
  const { register } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (password !== confirmPassword) {
      setError('Passwords do not match.')
      return
    }
    setSubmitting(true)
    try {
      await register(email.trim(), password)
      navigate('/', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Registration failed. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-stage">
      <CinematicBackdrop ambientOnly />
      <button
        type="button"
        className="theme-toggle-btn auth-theme-toggle"
        onClick={toggleTheme}
        aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
      >
        {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
        <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>
      </button>
      <div className="auth-globe-bg" aria-hidden="true">
        <SupplyChainGlobe3D interactive={false} ambient />
      </div>
      <div className="auth-glass-card">
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '22px' }}>
          <ShieldCheck size={26} style={{ color: '#e5b869' }} />
          <div>
            <h1 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, letterSpacing: '0.06em' }}>SUPPLYGUARD AI</h1>
            <p className="muted-copy" style={{ margin: 0, fontSize: '0.78rem' }}>Create Analyst Account</p>
          </div>
        </div>

        <p className="muted-copy" style={{ fontSize: '0.84rem', marginBottom: '20px' }}>
          New accounts receive the <strong>ANALYST</strong> role with isolated simulation, report, and assistant history.
        </p>

        <form onSubmit={handleSubmit} style={{ display: 'grid', gap: '14px' }}>
          <label style={{ display: 'grid', gap: '6px', fontSize: '0.84rem' }}>
            <span>Email address</span>
            <input
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="analyst@example.com"
              className="control-input"
            />
          </label>

          <label style={{ display: 'grid', gap: '6px', fontSize: '0.84rem' }}>
            <span>Password (min. 8 chars, letter + number)</span>
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Create a strong password"
              className="control-input"
            />
          </label>

          <label style={{ display: 'grid', gap: '6px', fontSize: '0.84rem' }}>
            <span>Confirm password</span>
            <input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Repeat password"
              className="control-input"
            />
          </label>

          {error && (
            <div role="alert" style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(239,68,68,0.12)', color: '#fca5a5', fontSize: '0.82rem' }}>
              {error}
            </div>
          )}

          <button type="submit" disabled={submitting} className="btn-primary" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px', padding: '10px 14px' }}>
            <UserPlus size={15} />
            {submitting ? 'Creating account…' : 'Create account'}
          </button>
        </form>

        <p className="muted-copy" style={{ fontSize: '0.82rem', marginTop: '18px', textAlign: 'center' }}>
          Already have an account? <Link to="/login" style={{ color: 'var(--accent-bright)', fontWeight: 600 }}>Sign in</Link>
        </p>
      </div>
    </div>
  )
}
