import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Activity,
  Bot,
  Factory,
  Globe2,
  LayoutDashboard,
  Moon,
  Network,
  Search,
  Settings,
  Shield,
  ShieldAlert,
  Sun,
  X,
} from 'lucide-react'
import { useAuth } from '../../context/AuthContext'
import { useTheme } from '../../context/ThemeContext'
import { endpoints } from '../../services/api'
import type { SupplierCriticality } from '../../types/intelligence'

interface PaletteItem {
  id: string
  group: string
  label: string
  subtitle?: string
  icon: typeof LayoutDashboard
  action: () => void
}

export function CommandPalette({
  open,
  onClose,
}: {
  open: boolean
  onClose: () => void
}) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const { theme, toggleTheme } = useTheme()
  const [query, setQuery] = useState('')
  const [suppliers, setSuppliers] = useState<SupplierCriticality[]>([])
  const inputRef = useRef<HTMLInputElement | null>(null)

  useEffect(() => {
    if (!open) return
    setQuery('')
    window.setTimeout(() => inputRef.current?.focus(), 20)
    if (suppliers.length === 0) {
      endpoints.network
        .criticality<SupplierCriticality[]>()
        .then((res) => setSuppliers(res.data ?? []))
        .catch(() => { /* keep navigation items available even if network fetch fails */ })
    }
  }, [open, suppliers.length])

  const items = useMemo<PaletteItem[]>(() => {
    const go = (to: string) => () => {
      navigate(to)
      onClose()
    }
    const navItems: PaletteItem[] = [
      { id: 'nav-home', group: 'Navigate', label: 'Executive Desk', subtitle: 'Overview & 3D globe', icon: LayoutDashboard, action: go('/') },
      { id: 'nav-net', group: 'Navigate', label: 'Supply Topology', subtitle: 'Interactive supply graph', icon: Network, action: go('/network') },
      { id: 'nav-risk', group: 'Navigate', label: 'Risk Exposure', subtitle: 'ML predictions & explanations', icon: ShieldAlert, action: go('/risk') },
      { id: 'nav-sim', group: 'Navigate', label: 'Stress Testing', subtitle: 'Cascading disruption scenarios', icon: Activity, action: go('/simulation') },
      { id: 'nav-sup', group: 'Navigate', label: 'Backup Sourcing', subtitle: 'Alternative supplier candidates', icon: Factory, action: go('/suppliers') },
      { id: 'nav-sup360', group: 'Navigate', label: 'Supplier Intelligence 360', subtitle: 'Directory & full 360 profiles', icon: Factory, action: go('/suppliers/directory') },
      { id: 'nav-geo', group: 'Navigate', label: 'Global Footprint', subtitle: 'Hub map & concentration', icon: Globe2, action: go('/geographic') },
      { id: 'nav-asst', group: 'Navigate', label: 'Strategy Copilot', subtitle: 'Grounded Gemini chat', icon: Bot, action: go('/assistant') },
      { id: 'nav-set', group: 'Navigate', label: 'Preferences', subtitle: 'Profile & password', icon: Settings, action: go('/settings') },
    ]
    if (user?.role === 'ADMIN') {
      navItems.push({ id: 'nav-admin', group: 'Navigate', label: 'User Management', subtitle: 'RBAC roles & accounts', icon: Shield, action: go('/admin/users') })
    }

    const actions: PaletteItem[] = [
      {
        id: 'act-theme',
        group: 'Actions',
        label: theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode',
        subtitle: 'Toggle Ivory & Bronze / Graphite & Gold theme',
        icon: theme === 'dark' ? Sun : Moon,
        action: () => {
          toggleTheme()
          onClose()
        },
      },
    ]

    const q = query.trim().toLowerCase()
    const base = [...navItems, ...actions].filter(
      (item) =>
        !q ||
        item.label.toLowerCase().includes(q) ||
        (item.subtitle ?? '').toLowerCase().includes(q),
    )

    const matchedSuppliers: PaletteItem[] = q
      ? suppliers
          .filter(
            (s) =>
              s.supplier_id.toLowerCase().includes(q) ||
              (s.supplier_name ?? '').toLowerCase().includes(q),
          )
          .slice(0, 6)
          .map((s) => ({
            id: `sup-${s.supplier_id}`,
            group: 'Suppliers',
            label: `${s.supplier_id} · ${s.supplier_name}`,
            subtitle: `Tier ${s.tier} · Criticality ${s.criticality_score?.toFixed?.(1) ?? '—'}`,
            icon: ShieldAlert,
            action: go(`/risk?supplier=${encodeURIComponent(s.supplier_id)}`),
          }))
      : []

    return [...base, ...matchedSuppliers]
  }, [navigate, onClose, query, suppliers, theme, toggleTheme, user?.role])

  if (!open) return null

  return (
    <div
      className="cmd-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      onClick={onClose}
    >
      <div className="cmd-modal" onClick={(e) => e.stopPropagation()}>
        <div className="cmd-input-row">
          <Search size={16} />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to a page, toggle theme, or search supplier (e.g. SUP-095)…"
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose()
              if (e.key === 'Enter' && items[0]) items[0].action()
            }}
          />
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close command palette">
            <X size={16} />
          </button>
        </div>
        <div className="cmd-list">
          {items.length === 0 ? (
            <div className="cmd-empty">No matching commands or suppliers.</div>
          ) : (
            items.map((item) => {
              const Icon = item.icon
              return (
                <button
                  key={item.id}
                  type="button"
                  className="cmd-item"
                  onClick={item.action}
                >
                  <Icon size={15} />
                  <div className="cmd-item-copy">
                    <strong>{item.label}</strong>
                    {item.subtitle && <small>{item.subtitle}</small>}
                  </div>
                  <span className="cmd-group-tag">{item.group}</span>
                </button>
              )
            })
          )}
        </div>
      </div>
    </div>
  )
}
