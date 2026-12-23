import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpDown, Building2, ChevronLeft, ChevronRight, Eye, Search } from 'lucide-react'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import type { SupplierDirectoryFilters, SupplierDirectoryResponse } from '../types/intelligence'

const PAGE_SIZE = 20

function riskTone(level: string | null): 'red' | 'amber' | 'green' | 'neutral' {
  const norm = (level ?? '').toUpperCase()
  if (norm === 'HIGH') return 'red'
  if (norm === 'MEDIUM') return 'amber'
  if (norm === 'LOW') return 'green'
  return 'neutral'
}

export function SupplierDirectory() {
  const [search, setSearch] = useState('')
  const [tier, setTier] = useState<string>('')
  const [region, setRegion] = useState<string>('')
  const [riskLevel, setRiskLevel] = useState<string>('')
  const [sortBy, setSortBy] = useState<string>('criticality_score_100')
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc')
  const [page, setPage] = useState(0)

  const filtersReq = useApi(() => endpoints.suppliers.filters<SupplierDirectoryFilters>(), [])

  const queryParams = useMemo(
    () => ({
      search: search.trim() || undefined,
      tier: tier ? Number(tier) : undefined,
      region: region || undefined,
      risk_level: riskLevel || undefined,
      sort_by: sortBy,
      sort_order: sortOrder,
      limit: PAGE_SIZE,
      offset: page * PAGE_SIZE,
    }),
    [search, tier, region, riskLevel, sortBy, sortOrder, page],
  )

  const dirReq = useApi(
    () => endpoints.suppliers.directory<SupplierDirectoryResponse>(queryParams),
    [queryParams.search, queryParams.tier, queryParams.region, queryParams.risk_level, queryParams.sort_by, queryParams.sort_order, queryParams.offset],
  )

  const filters = filtersReq.data?.data ?? null
  const directory = dirReq.data?.data ?? null
  const items = directory?.items ?? []
  const total = directory?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))

  const toggleSort = (field: string) => {
    setPage(0)
    if (sortBy === field) {
      setSortOrder((prev) => (prev === 'desc' ? 'asc' : 'desc'))
    } else {
      setSortBy(field)
      setSortOrder('desc')
    }
  }

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        INTELLIGENCE / SUPPLIER 360
        <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Supplier Intelligence 360</h1>
          <p>
            Search, filter, and investigate supplier profiles, risk classifications, single-source exposure, and alternative sourcing readiness.
          </p>
        </div>
        <Link to="/suppliers" className="button button-quiet" style={{ textDecoration: 'none' }}>
          Backup Sourcing
        </Link>
      </div>

      {/* Filters Bar */}
      <Card className="ne-controls">
        <div className="ne-search">
          <Search size={14} />
          <input
            type="text"
            placeholder="Search supplier ID, name, region, hub, or specialty…"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setPage(0)
            }}
          />
        </div>

        <select
          className="ne-select"
          value={tier}
          aria-label="Filter by tier"
          onChange={(e) => {
            setTier(e.target.value)
            setPage(0)
          }}
        >
          <option value="">All tiers</option>
          {(filters?.tiers ?? [1, 2, 3]).map((t) => (
            <option key={t} value={String(t)}>Tier {t}</option>
          ))}
        </select>

        <select
          className="ne-select"
          value={region}
          aria-label="Filter by region"
          onChange={(e) => {
            setRegion(e.target.value)
            setPage(0)
          }}
        >
          <option value="">All regions</option>
          {(filters?.regions ?? []).map((r) => (
            <option key={r} value={r}>{r}</option>
          ))}
        </select>

        <select
          className="ne-select"
          value={riskLevel}
          aria-label="Filter by risk classification"
          onChange={(e) => {
            setRiskLevel(e.target.value)
            setPage(0)
          }}
        >
          <option value="">All risk levels</option>
          {(filters?.risk_levels ?? ['HIGH', 'MEDIUM', 'LOW']).map((lvl) => (
            <option key={lvl} value={lvl}>{lvl}</option>
          ))}
        </select>
      </Card>

      {/* Directory Table */}
      <Card className="cc-panel">
        <div className="cc-panel-head">
          <div>
            <h2>Supplier Directory</h2>
            <p>
              Showing {items.length} of {total} suppliers · Observation period {directory?.feature_period ?? '2026-Q4'}
            </p>
          </div>
          <Badge>{total} RECORDS</Badge>
        </div>

        {dirReq.loading ? (
          <LoadingState label="Loading supplier intelligence directory…" />
        ) : dirReq.error ? (
          <ErrorState message={dirReq.error.message} onRetry={() => void dirReq.reload()} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No matching suppliers"
            detail="Adjust your search term or clear one of the active filters."
          />
        ) : (
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>
                    <button type="button" className="ne-link-btn" style={{ textDecoration: 'none' }} onClick={() => toggleSort('supplier_id')}>
                      Supplier <ArrowUpDown size={11} style={{ display: 'inline', verticalAlign: 'middle' }} />
                    </button>
                  </th>
                  <th>
                    <button type="button" className="ne-link-btn" style={{ textDecoration: 'none' }} onClick={() => toggleSort('tier')}>
                      Tier <ArrowUpDown size={11} style={{ display: 'inline', verticalAlign: 'middle' }} />
                    </button>
                  </th>
                  <th>Location</th>
                  <th>
                    <button type="button" className="ne-link-btn" style={{ textDecoration: 'none' }} onClick={() => toggleSort('risk_probability')}>
                      Risk <ArrowUpDown size={11} style={{ display: 'inline', verticalAlign: 'middle' }} />
                    </button>
                  </th>
                  <th>
                    <button type="button" className="ne-link-btn" style={{ textDecoration: 'none' }} onClick={() => toggleSort('criticality_score_100')}>
                      Criticality <ArrowUpDown size={11} style={{ display: 'inline', verticalAlign: 'middle' }} />
                    </button>
                  </th>
                  <th>
                    <button type="button" className="ne-link-btn" style={{ textDecoration: 'none' }} onClick={() => toggleSort('single_source_exposure')}>
                      Single-Source <ArrowUpDown size={11} style={{ display: 'inline', verticalAlign: 'middle' }} />
                    </button>
                  </th>
                  <th>
                    <button type="button" className="ne-link-btn" style={{ textDecoration: 'none' }} onClick={() => toggleSort('dependent_products')}>
                      Products <ArrowUpDown size={11} style={{ display: 'inline', verticalAlign: 'middle' }} />
                    </button>
                  </th>
                  <th>Backups</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.supplier_id}>
                    <td>
                      <div className="cc-primary-cell" style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <Building2 size={13} style={{ color: '#e5b869' }} />
                        {item.supplier_id}
                      </div>
                      <div className="cc-secondary-cell">{item.supplier_name}</div>
                    </td>
                    <td className="cc-mono-cell">T{item.tier ?? '—'}</td>
                    <td>
                      <div className="cc-mono-cell">{item.region_code ?? '—'}</div>
                      <div className="cc-secondary-cell">{item.hub_name ?? item.country_code ?? '—'}</div>
                    </td>
                    <td>
                      {item.risk_category ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                          <Badge tone={riskTone(item.risk_category)}>{item.risk_category}</Badge>
                          {item.risk_probability !== null && (
                            <span className="cc-mono-cell">{(item.risk_probability * 100).toFixed(1)}%</span>
                          )}
                        </div>
                      ) : (
                        <span className="cc-muted">—</span>
                      )}
                    </td>
                    <td>
                      <div className="cc-score-cell">
                        <span>{item.criticality_score_100.toFixed(1)}</span>
                        <div className="cc-bar-track">
                          <div className="cc-bar-fill" style={{ width: `${Math.min(100, item.criticality_score_100)}%` }} />
                        </div>
                      </div>
                    </td>
                    <td className="cc-mono-cell">
                      {(item.single_source_exposure * 100).toFixed(0)}%
                      {item.spof_count > 0 && (
                        <span style={{ marginLeft: 6, color: '#f5d89a' }}>({item.spof_count} SPOF)</span>
                      )}
                    </td>
                    <td className="cc-mono-cell">{item.dependent_products}</td>
                    <td className="cc-mono-cell">
                      {item.pre_qualified_alternatives} / {item.alternative_count}
                    </td>
                    <td style={{ textAlign: 'right' }}>
                      <Link
                        to={`/suppliers/${encodeURIComponent(item.supplier_id)}`}
                        className="button button-quiet"
                        style={{ textDecoration: 'none', padding: '5px 10px' }}
                      >
                        <Eye size={13} />
                        360°
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', paddingTop: 10, borderTop: '1px solid var(--line-subtle)' }}>
          <span className="cc-mono-cell">
            Page {page + 1} of {totalPages}
          </span>
          <div style={{ display: 'flex', gap: 8 }}>
            <Button
              type="button"
              disabled={page <= 0 || dirReq.loading}
              onClick={() => setPage((p) => Math.max(0, p - 1))}
            >
              <ChevronLeft size={13} /> Prev
            </Button>
            <Button
              type="button"
              disabled={page + 1 >= totalPages || dirReq.loading}
              onClick={() => setPage((p) => p + 1)}
            >
              Next <ChevronRight size={13} />
            </Button>
          </div>
        </div>
      </Card>
    </section>
  )
}
