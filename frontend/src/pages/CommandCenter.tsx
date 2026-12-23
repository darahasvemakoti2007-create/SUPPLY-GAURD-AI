import { useMemo } from 'react'
import {
  Activity,
  AlertTriangle,
  Download,
  Globe2,
  Network,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { SupplyChainGlobe3D } from '../components/ui/SupplyChainGlobe3D'
import { downloadCsv, downloadJson } from '../utils/exportData'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import type {
  GeographicSummary,
  NetworkSummary,
  SinglePointOfFailure,
  SupplierCriticality,
} from '../types/intelligence'

const CHART_TOOLTIP_STYLE = {
  backgroundColor: 'rgba(16, 16, 20, 0.96)',
  border: '1px solid rgba(229, 184, 105, 0.28)',
  borderRadius: '8px',
  color: '#faf8f3',
  fontSize: '11px',
  fontFamily: 'JetBrains Mono, monospace',
}

function formatSpendK(value: number): string {
  if (value >= 1000) return `$${(value / 1000).toFixed(2)}M`
  return `$${value.toFixed(1)}k`
}

function critTone(level: string | null): 'red' | 'amber' | 'neutral' {
  const norm = (level || '').toUpperCase()
  if (norm === 'CRITICAL') return 'red'
  if (norm === 'HIGH') return 'amber'
  return 'neutral'
}

export function CommandCenter() {
  const networkReq = useApi(() => endpoints.network.summary<NetworkSummary>(), [])
  const geoReq = useApi(() => endpoints.geographic.summary<GeographicSummary>(), [])
  const criticalityReq = useApi(() => endpoints.network.criticality<SupplierCriticality[]>(), [])
  const spofReq = useApi(() => endpoints.network.singlePointsOfFailure<SinglePointOfFailure[]>(), [])

  const network = networkReq.data?.data ?? null
  const geo = geoReq.data?.data ?? null
  const criticality = criticalityReq.data?.data ?? []
  const spofs = spofReq.data?.data ?? []

  const isAnyLoading =
    networkReq.loading || geoReq.loading || criticalityReq.loading || spofReq.loading

  const reloadAll = () => {
    void networkReq.reload()
    void geoReq.reload()
    void criticalityReq.reload()
    void spofReq.reload()
  }

  const compositionData = useMemo(() => {
    if (!network) return []
    return [
      { label: 'Tier 3', count: network.tier_distribution.tier_3, color: '#78716c' },
      { label: 'Tier 2', count: network.tier_distribution.tier_2, color: '#c9a96e' },
      { label: 'Tier 1', count: network.tier_distribution.tier_1, color: '#e5b869' },
      { label: 'Plants', count: network.entity_counts.manufacturer, color: '#f5d89a' },
      { label: 'Products', count: network.entity_counts.product, color: '#a8a29e' },
    ]
  }, [network])

  const corridorData = useMemo(() => {
    if (!geo) return []
    return Object.entries(geo.dependency_count_by_corridor).map(([corridor, count]) => ({
      corridor,
      count,
    }))
  }, [geo])

  const topCritical = useMemo(() => criticality.slice(0, 10), [criticality])
  const topSpofs = useMemo(() => spofs.slice(0, 8), [spofs])

  const hasSyntheticOrigin =
    Boolean(networkReq.data?.is_synthetic) ||
    Boolean(geoReq.data?.is_synthetic) ||
    Boolean(criticalityReq.data?.is_synthetic) ||
    Boolean(spofReq.data?.is_synthetic)

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 01
        {hasSyntheticOrigin && <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>}
      </div>

      <div className="page-heading">
        <div>
          <h1>Executive Risk Brief</h1>
          <p>Board-ready visibility into multi-tier bottlenecks, financial exposure, and sourcing resilience.</p>
        </div>
        <Button className="button-quiet" onClick={reloadAll} disabled={isAnyLoading}>
          <RefreshCw size={13} className={isAnyLoading ? 'spin' : ''} />
          Sync Brief
        </Button>
      </div>

      {/* 3D Orbital Supply-Chain Hero */}
      <div className="hero-3d-banner">
        <div className="hero-3d-copy">
          <div className="hero-3d-pill">
            <span className="status-dot" />
            EXECUTIVE OVERVIEW
          </div>
          <h2>Command Your Global Value Chain</h2>
          <p>
            Inspect critical transit corridors from Tier-3 raw materials to finished goods. Rotate the live globe to review global concentration.
          </p>
          <div className="hero-3d-metrics">
            <div><span>NODES</span><strong>{network?.node_count ?? '—'}</strong></div>
            <div><span>EDGES</span><strong>{network?.edge_count ?? '—'}</strong></div>
            <div><span>ACTIVE HUBS</span><strong>{geo?.active_locations ?? '—'}</strong></div>
            <div><span>SPOFS</span><strong style={{ color: '#fbbf24' }}>{spofs.length || '—'}</strong></div>
          </div>
        </div>
        <div className="hero-3d-stage">
          <SupplyChainGlobe3D interactive />
          <span className="hero-3d-hint">Drag to rotate 3D globe</span>
        </div>
      </div>

      {/* Section A: Overview Metrics */}
      <div className="cc-kpi-grid">
        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>TOTAL NETWORK NODES</span>
            <Network size={14} />
          </div>
          {networkReq.loading ? (
            <div className="cc-kpi-skeleton">Loading…</div>
          ) : networkReq.error ? (
            <div className="cc-kpi-err">Unavailable</div>
          ) : network ? (
            <>
              <div className="cc-kpi-value">{network.node_count}</div>
              <div className="cc-kpi-sub">
                {network.entity_counts.supplier} suppliers · {network.entity_counts.manufacturer} plants · {network.entity_counts.product} products
              </div>
            </>
          ) : (
            <div className="cc-kpi-sub">No data</div>
          )}
        </Card>

        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>NETWORK CONNECTIONS</span>
            <Activity size={14} />
          </div>
          {networkReq.loading ? (
            <div className="cc-kpi-skeleton">Loading…</div>
          ) : networkReq.error ? (
            <div className="cc-kpi-err">Unavailable</div>
          ) : network ? (
            <>
              <div className="cc-kpi-value">{network.edge_count}</div>
              <div className="cc-kpi-sub">
                {network.single_source_edge_pct.toFixed(1)}% single-source · {network.is_dag ? 'Acyclic DAG' : 'Cycles detected'}
              </div>
            </>
          ) : (
            <div className="cc-kpi-sub">No data</div>
          )}
        </Card>

        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>MONITORED SUPPLIERS</span>
            <ShieldAlert size={14} />
          </div>
          {networkReq.loading ? (
            <div className="cc-kpi-skeleton">Loading…</div>
          ) : networkReq.error ? (
            <div className="cc-kpi-err">Unavailable</div>
          ) : network ? (
            <>
              <div className="cc-kpi-value">{network.entity_counts.supplier}</div>
              <div className="cc-kpi-sub">
                T1: {network.tier_distribution.tier_1} · T2: {network.tier_distribution.tier_2} · T3: {network.tier_distribution.tier_3}
              </div>
            </>
          ) : (
            <div className="cc-kpi-sub">No data</div>
          )}
        </Card>

        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>SINGLE POINTS OF FAILURE</span>
            <AlertTriangle size={14} />
          </div>
          {spofReq.loading ? (
            <div className="cc-kpi-skeleton">Loading…</div>
          ) : spofReq.error ? (
            <div className="cc-kpi-err">Unavailable</div>
          ) : (
            <>
              <div className="cc-kpi-value cc-kpi-warn">{spofs.length}</div>
              <div className="cc-kpi-sub">
                Single-source links lacking pre-qualified backup
              </div>
            </>
          )}
        </Card>
      </div>

      {/* Section B: Network Intelligence */}
      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Network Composition</h2>
              <p>Distribution of nodes across tiers, assembly plants, and final products.</p>
            </div>
            <Badge>{network?.graph_type ?? 'MultiDiGraph'}</Badge>
          </div>
          {networkReq.loading ? (
            <LoadingState label="Loading network composition" />
          ) : networkReq.error ? (
            <ErrorState message={networkReq.error.message} onRetry={() => void networkReq.reload()} />
          ) : compositionData.length === 0 ? (
            <EmptyState title="No network nodes" detail="The network summary returned no node counts." />
          ) : (
            <div className="cc-chart-box">
              <ResponsiveContainer width="100%" height={230}>
                <BarChart data={compositionData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(229, 184, 105, 0.1)" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="label" tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={{ stroke: 'rgba(229, 184, 105, 0.16)' }} tickLine={false} />
                  <YAxis tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                  <RechartsTooltip contentStyle={CHART_TOOLTIP_STYLE} cursor={{ fill: 'rgba(229, 184, 105, 0.06)' }} />
                  <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={44}>
                    {compositionData.map((entry) => (
                      <Cell key={entry.label} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Connectivity Overview</h2>
              <p>Structural graph integrity and dependency concentration.</p>
            </div>
            {network && (
              <Badge tone={network.is_dag && network.isolated_node_count === 0 ? 'green' : 'amber'}>
                {network.is_dag ? 'VALID DAG' : 'REVIEW'}
              </Badge>
            )}
          </div>
          {networkReq.loading ? (
            <LoadingState label="Loading connectivity metrics" />
          ) : networkReq.error ? (
            <ErrorState message={networkReq.error.message} onRetry={() => void networkReq.reload()} />
          ) : !network ? (
            <EmptyState />
          ) : (
            <div className="cc-stat-list">
              <div className="cc-stat-row">
                <span>Supplier-to-supplier links</span>
                <strong>{network.edge_type_counts.supplies_supplier ?? 0}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Tier 1-to-manufacturer links</span>
                <strong>{network.edge_type_counts.supplies_manufacturer ?? 0}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Manufacturer-to-product BOM links</span>
                <strong>{network.edge_type_counts.produces_product ?? 0}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Parallel multi-component pairs</span>
                <strong>{network.parallel_edge_pairs}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Single-source dependency links</span>
                <strong>{network.single_source_edge_count} ({network.single_source_edge_pct.toFixed(1)}%)</strong>
              </div>
              <div className="cc-stat-row">
                <span>Connected components / isolated</span>
                <strong>{network.weakly_connected_components} / {network.isolated_node_count}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Self-loops</span>
                <strong>{network.self_loop_count}</strong>
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Section C: Supplier Risk Intelligence & Section D: SPOFs */}
      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Priority Suppliers by Exposure</h2>
              <p>Top 10 suppliers requiring executive monitoring by composite criticality.</p>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
              <Badge>{criticality.length} RANKED</Badge>
              {criticality.length > 0 && (
                <>
                  <Button
                    className="button-quiet"
                    style={{ padding: '4px 8px', fontSize: '9px' }}
                    onClick={() => downloadCsv('supplyguard-criticality', criticality as unknown as Array<Record<string, unknown>>)}
                    title="Export criticality rankings as CSV"
                  >
                    <Download size={11} /> CSV
                  </Button>
                  <Button
                    className="button-quiet"
                    style={{ padding: '4px 8px', fontSize: '9px' }}
                    onClick={() => downloadJson('supplyguard-criticality', criticality)}
                    title="Export criticality rankings as JSON"
                  >
                    <Download size={11} /> JSON
                  </Button>
                </>
              )}
            </div>
          </div>
          {criticalityReq.loading ? (
            <LoadingState label="Loading supplier criticality" />
          ) : criticalityReq.error ? (
            <ErrorState message={criticalityReq.error.message} onRetry={() => void criticalityReq.reload()} />
          ) : topCritical.length === 0 ? (
            <EmptyState title="No supplier rankings" detail="No criticality records returned by the API." />
          ) : (
            <div className="cc-table-wrap">
              <table className="cc-table">
                <thead>
                  <tr>
                    <th>Supplier</th>
                    <th>Tier</th>
                    <th>Region</th>
                    <th>Score</th>
                    <th>MFG / PRD</th>
                  </tr>
                </thead>
                <tbody>
                  {topCritical.map((row) => (
                    <tr key={row.supplier_id}>
                      <td>
                        <div className="cc-primary-cell">{row.supplier_id}</div>
                        <div className="cc-secondary-cell">{row.supplier_name ?? '—'}</div>
                      </td>
                      <td>
                        <Badge>T{row.tier ?? '—'}</Badge>
                      </td>
                      <td className="cc-mono-cell">{row.region_code ?? '—'}</td>
                      <td>
                        <div className="cc-score-cell">
                          <span>{row.criticality_score.toFixed(3)}</span>
                          <div className="cc-bar-track">
                            <div
                              className="cc-bar-fill"
                              style={{ width: `${Math.min(100, row.criticality_score_100)}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="cc-mono-cell">
                        {row.dependent_manufacturers} / {row.dependent_products}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Unprotected Bottlenecks</h2>
              <p>Single-source dependencies lacking pre-qualified backup capacity.</p>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
              <Badge tone={spofs.length > 0 ? 'amber' : 'green'}>{spofs.length} ACTIVE</Badge>
              {spofs.length > 0 && (
                <>
                  <Button
                    className="button-quiet"
                    style={{ padding: '4px 8px', fontSize: '9px' }}
                    onClick={() => downloadCsv('supplyguard-spofs', spofs as unknown as Array<Record<string, unknown>>)}
                    title="Export single points of failure as CSV"
                  >
                    <Download size={11} /> CSV
                  </Button>
                  <Button
                    className="button-quiet"
                    style={{ padding: '4px 8px', fontSize: '9px' }}
                    onClick={() => downloadJson('supplyguard-spofs', spofs)}
                    title="Export single points of failure as JSON"
                  >
                    <Download size={11} /> JSON
                  </Button>
                </>
              )}
            </div>
          </div>
          {spofReq.loading ? (
            <LoadingState label="Loading single points of failure" />
          ) : spofReq.error ? (
            <ErrorState message={spofReq.error.message} onRetry={() => void spofReq.reload()} />
          ) : topSpofs.length === 0 ? (
            <EmptyState title="No active SPOFs" detail="All single-source dependencies have pre-qualified alternatives." />
          ) : (
            <div className="cc-table-wrap">
              <table className="cc-table">
                <thead>
                  <tr>
                    <th>Dependency</th>
                    <th>Severity</th>
                    <th>Products</th>
                    <th>Spend</th>
                    <th>Backups</th>
                  </tr>
                </thead>
                <tbody>
                  {topSpofs.map((row) => (
                    <tr key={`${row.supplier_id}-${row.component_id}`}>
                      <td>
                        <div className="cc-primary-cell">
                          {row.supplier_id} <span className="cc-muted">·</span> {row.component_id}
                        </div>
                        <div className="cc-secondary-cell">{row.component_name ?? '—'}</div>
                      </td>
                      <td>
                        <Badge tone={critTone(row.component_criticality)}>
                          {row.component_criticality ?? 'UNKNOWN'}
                        </Badge>
                      </td>
                      <td className="cc-mono-cell">{row.downstream_product_count}</td>
                      <td className="cc-mono-cell">{formatSpendK(row.annual_spend_usd_k)}</td>
                      <td className="cc-mono-cell">
                        {row.in_review_alternatives} rev / {row.unqualified_alternatives} unq
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      {/* Section E: Geographic Intelligence */}
      <Card className="cc-panel">
        <div className="cc-panel-head">
          <div>
            <h2>Geographic Exposure & Corridor Distribution</h2>
            <p>Active trade corridor dependency counts and regional concentration summary.</p>
          </div>
          <div className="cc-geo-badge">
            <Globe2 size={14} />
            {geo ? `${geo.total_regions} Regions · ${geo.active_locations}/${geo.total_locations} Active Hubs` : 'Geographic Summary'}
          </div>
        </div>
        {geoReq.loading ? (
          <LoadingState label="Loading geographic summary" />
        ) : geoReq.error ? (
          <ErrorState message={geoReq.error.message} onRetry={() => void geoReq.reload()} />
        ) : !geo ? (
          <EmptyState />
        ) : (
          <div className="cc-geo-layout">
            <div className="cc-chart-box">
              {corridorData.length === 0 ? (
                <EmptyState title="No corridor data" detail="No trade corridor dependency counts returned." />
              ) : (
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart
                    data={corridorData}
                    layout="vertical"
                    margin={{ top: 4, right: 20, left: 22, bottom: 4 }}
                  >
                    <CartesianGrid stroke="rgba(229, 184, 105, 0.1)" strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={{ stroke: 'rgba(229, 184, 105, 0.16)' }} tickLine={false} />
                    <YAxis type="category" dataKey="corridor" width={92} tick={{ fill: '#d6cfc2', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                    <RechartsTooltip contentStyle={CHART_TOOLTIP_STYLE} cursor={{ fill: 'rgba(229, 184, 105, 0.06)' }} />
                    <Bar dataKey="count" fill="#e5b869" radius={[0, 4, 4, 0]} maxBarSize={20} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>

            <div className="cc-stat-list">
              <div className="cc-stat-row">
                <span>Top supplier region</span>
                <strong>
                  {geo.top_region_by_supplier_count ?? '—'} ({geo.top_region_share_pct.toFixed(1)}%)
                </strong>
              </div>
              <div className="cc-stat-row">
                <span>High-risk location suppliers</span>
                <strong className="cc-text-amber">{geo.high_risk_location_suppliers} / {geo.total_suppliers}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Regional concentration (HHI)</span>
                <strong>{geo.regional_concentration_hhi.toFixed(1)}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Valid coordinate hubs</span>
                <strong>{geo.valid_coordinate_locations} / {geo.total_locations}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Total manufacturing plants</span>
                <strong>{geo.total_manufacturers}</strong>
              </div>
              <div className="cc-stat-row">
                <span>Unused locations</span>
                <strong>{geo.unused_location_ids.length ? geo.unused_location_ids.join(', ') : 'None'}</strong>
              </div>
            </div>
          </div>
        )}
      </Card>
    </section>
  )
}
