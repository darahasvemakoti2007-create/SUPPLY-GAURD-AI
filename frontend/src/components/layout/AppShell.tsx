import { useEffect, useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { Activity, Bell, Bot, Building2, ChevronDown, Compass, Factory, Globe2, LayoutDashboard, LogOut, Menu, Moon, Network, Search, Settings, Shield, ShieldAlert, Sun, X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import { useGlobalScrollReveal } from '../../hooks/useGlobalScrollReveal'
import { CinematicBackdrop } from '../ui/CinematicBackdrop'
import { CommandPalette } from '../ui/CommandPalette'

const baseNav = [
  { label: 'Executive Desk', to: '/', icon: LayoutDashboard },
  { label: 'Supply Topology', to: '/network', icon: Network },
  { label: 'Risk Exposure', to: '/risk', icon: ShieldAlert },
  { label: 'Stress Testing', to: '/simulation', icon: Activity },
  { label: 'Backup Sourcing', to: '/suppliers', icon: Factory },
  { label: 'Supplier 360', to: '/suppliers/directory', icon: Building2 },
  { label: 'Global Footprint', to: '/geographic', icon: Globe2 },
  { label: 'Strategy Copilot', to: '/assistant', icon: Bot },
  { label: 'Preferences', to: '/settings', icon: Settings },
]

function initialsFromEmail(email?: string): string {
  if (!email) return 'SG'
  const local = email.split('@')[0] || 'SG'
  return local.slice(0, 2).toUpperCase()
}

export function AppShell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const [cmdOpen, setCmdOpen] = useState(false)
  const { user, logout } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const navigate = useNavigate()
  useGlobalScrollReveal()

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCmdOpen((prev) => !prev)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  const nav = user?.role === 'ADMIN'
    ? [...baseNav, { label: 'User Management', to: '/admin/users', icon: Shield }]
    : baseNav

  const initials = initialsFromEmail(user?.email)

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  return <div className="app-shell">
    <CinematicBackdrop />
    {open && <button aria-label="Close navigation" className="mobile-scrim" onClick={() => setOpen(false)}/>}
    <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
      <div className="brand"><div className="brand-symbol"><span/></div><div className="brand-copy"><strong>SUPPLYGUARD</strong><small>EXECUTIVE RISK SUITE</small></div><button className="mobile-close" onClick={() => setOpen(false)} aria-label="Close menu"><X size={18}/></button></div>
      <div className="workspace-select"><div className="workspace-icon"><Compass size={16}/></div><div><small>WORKSPACE</small><strong>Global Operations</strong></div><ChevronDown size={14}/></div>
      <div className="nav-caption">PORTFOLIO</div>
      <nav className="side-nav">{nav.map(({ label, to, icon: Icon }, i) => <NavLink key={to} end={to === '/'} to={to} onClick={() => setOpen(false)} className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}><Icon size={17} strokeWidth={1.8}/><span>{label}</span>{i === 0 && <span className="nav-key">⌘ 1</span>}</NavLink>)}</nav>
      <div className="sidebar-bottom"><div className="health-line"><span className="status-dot"/><span>Platform operational</span></div><div className="account"><div className="avatar">{initials}</div><div style={{ minWidth: 0, flex: 1 }}><strong style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{user?.email ?? 'Authenticated'}</strong><small>{user?.role ?? 'USER'}</small></div><button onClick={handleLogout} className="icon-button" aria-label="Sign out" title="Sign out"><LogOut size={16}/></button></div></div>
    </aside>
    <div className="main-column"><header className="topbar"><div className="scroll-progress-rail" aria-hidden="true" /><button className="mobile-menu" aria-label="Open menu" onClick={() => setOpen(true)}><Menu size={19}/></button><div className="breadcrumb"><span>SUPPLYGUARD</span><span className="crumb-slash">/</span><span className="crumb-current">INTELLIGENCE</span></div><div className="top-actions"><button className="theme-toggle-btn" onClick={() => setCmdOpen(true)} aria-label="Open command palette" title="Quick jump (Ctrl+K)"><Search size={14}/><span>Ctrl+K</span></button><button className="theme-toggle-btn" onClick={toggleTheme} aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}>{theme === 'dark' ? <Sun size={15}/> : <Moon size={15}/>}<span>{theme === 'dark' ? 'Light' : 'Dark'}</span></button><div className="live-indicator"><span className="status-dot"/> SYSTEM LIVE</div><button className="icon-button" aria-label="Notifications"><Bell size={17}/><i/></button><div className="top-divider"/><div className="top-profile">{initials} <ChevronDown size={13}/></div></div></header><main>{children}</main><footer className="app-footer"><span>SUPPLYGUARD AI <i/> v1.0.0</span><span className="provenance"><span className="provenance-dot"/> SYNTHETIC DATA ENVIRONMENT</span></footer></div>
    <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />
  </div>
}
