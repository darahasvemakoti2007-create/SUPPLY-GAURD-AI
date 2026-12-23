import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { Lock, Moon, Sun } from 'lucide-react'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import { ApiError } from '../services/api'
import { SupplyChainGlobe3D } from '../components/ui/SupplyChainGlobe3D'
import { CinematicBackdrop } from '../components/ui/CinematicBackdrop'

export function Login() {
  const { login } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()
  const location = useLocation()
  const from = (location.state as { from?: string } | null)?.from || '/'

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [launching, setLaunching] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await login(email.trim(), password)
      const prefersReduced =
        window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
      if (prefersReduced) {
        navigate(from, { replace: true })
        return
      }
      setLaunching(true)
      window.setTimeout(() => {
        navigate(from, { replace: true })
      }, 1050)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Sign-in failed. Please try again.')
      setSubmitting(false)
    }
  }

  return (
    <div className={`auth-stage ${launching ? 'auth-stage-launching' : ''}`}>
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
      <div className={`auth-glass-card ${launching ? 'auth-card-exit' : ''}`}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginBottom: '22px' }}>
          <img
            src="/supplyguard-logo.jpg"
            alt="SUPPLYGUARD AI logo"
            className="auth-logo-img"
            style={{ width: 48, height: 48, borderRadius: 12, objectFit: 'cover', flexShrink: 0 }}
          />
          <div>
            <h1 style={{ fontSize: '1.25rem', fontWeight: 700, margin: 0, letterSpacing: '0.06em' }}>SUPPLYGUARD AI</h1>
            <p className="muted-copy" style={{ margin: 0, fontSize: '0.78rem' }}>Executive Risk &amp; Resilience Suite</p>
          </div>
        </div>

        <h2 style={{ fontSize: '1.05rem', marginBottom: '6px' }}>Executive Sign In</h2>
        <p className="muted-copy" style={{ fontSize: '0.84rem', marginBottom: '20px' }}>
          Enter your credentials to open your isolated intelligence brief.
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
            <span>Password</span>
            <input
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              className="control-input"
            />
          </label>

          {error && (
            <div role="alert" style={{ padding: '10px 12px', borderRadius: '8px', background: 'rgba(239,68,68,0.12)', color: '#fca5a5', fontSize: '0.82rem' }}>
              {error}
            </div>
          )}

          <button type="submit" disabled={submitting} className="btn-primary" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px', padding: '10px 14px' }}>
            <Lock size={15} />
            {submitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>

        <p className="muted-copy" style={{ fontSize: '0.82rem', marginTop: '18px', textAlign: 'center' }}>
          Need an account? <Link to="/register" style={{ color: 'var(--accent-bright)', fontWeight: 600 }}>Create analyst account</Link>
        </p>
        <p className="muted-copy" style={{ fontSize: '0.72rem', marginTop: '14px', textAlign: 'center', opacity: 0.75 }}>
          Synthetic data environment — analytical records are simulated.
        </p>
      </div>

      {launching && (
        <div className="auth-launch-overlay" role="status" aria-live="polite">
          <div className="auth-launch-rings" aria-hidden="true">
            <span className="auth-ring auth-ring-1" />
            <span className="auth-ring auth-ring-2" />
            <span className="auth-ring auth-ring-3" />
          </div>
          <div className="auth-launch-core">
            <img
              src="/supplyguard-logo.jpg"
              alt="SUPPLYGUARD AI"
              className="auth-launch-logo"
              style={{ width: 84, height: 84, borderRadius: 20, objectFit: 'cover' }}
            />
            <strong className="auth-launch-title">SUPPLYGUARD AI</strong>
            <span className="auth-launch-sub">Entering Global Command Center…</span>
            <div className="auth-launch-bar" aria-hidden="true">
              <i />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
