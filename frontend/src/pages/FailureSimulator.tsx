import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape from 'cytoscape'
import type { Core, ElementDefinition } from 'cytoscape'
import { Activity, AlertTriangle, Play, Search, Trash2 } from 'lucide-react'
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
import { PdfExportButton } from '../components/ui/PdfExportButton'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { useApi } from '../hooks/useApi'
import { ApiError, endpoints } from '../services/api'
import type {
  NetworkGraphData,
  SimulationResult,
  SupplierCriticality,
} from '../types/intelligence'

const VALID_PERIODS = [
  '2024-Q1', '2024-Q2', '2024-Q3', '2024-Q4',
  '2025-Q1', '2025-Q2', '2025-Q3', '2025-Q4',
  '2026-Q1', '2026-Q2', '2026-Q3', '2026-Q4',
]

const CHART_TOOLTIP_STYLE = {
  backgroundColor: 'rgba(16, 16, 20, 0.96)',
  border: '1px solid rgba(229, 184, 105, 0.28)',
  borderRadius: '8px',
  color: '#faf8f3',
  fontSize: '11px',
  fontFamily: 'JetBrains Mono, monospace',
}

function bandTone(band: string): 'red' | 'amber' | 'green' | 'neutral' {
  const b = band.toUpperCase()
  if (b === 'CRITICAL' || b === 'HIGH') return 'red'
  if (b === 'MEDIUM') return 'amber'
  if (b === 'LOW' || b === 'NONE') return 'green'
  return 'neutral'
}

function levelColor(level: string): string {
  switch (level.toUpperCase()) {
    case 'CRITICAL': return '#f87171'
    case 'HIGH': return '#f5d89a'
    case 'MEDIUM': return '#c9a96e'
    case 'LOW': return '#4ade80'
    default: return '#78716c'
  }
}

function formatSpendK(val: number): string {
  if (val >= 1000) return `$${(val / 1000).toFixed(2)}M`
  return `$${val.toFixed(1)}k`
}

export function FailureSimulator() {
  const [supplierSearch, setSupplierSearch] = useState('')
  const [supplierId, setSupplierId] = useState('SUP-095')
  const [scenarioType, setScenarioType] = useState<'supplier_shutdown' | 'supplier_disruption'>('supplier_shutdown')
  const [severity, setSeverity] = useState(100)
  const [featurePeriod, setFeaturePeriod] = useState<string>('2026-Q4')

  const [running, setRunning] = useState(false)
  const [simError, setSimError] = useState<string | null>(null)
  const [result, setResult] = useState<SimulationResult | null>(null)
  const [history, setHistory] = useState<SimulationResult[]>([])

  const graphContainerRef = useRef<HTMLDivElement | null>(null)
  const cyRef = useRef<Core | null>(null)

  const suppliersReq = useApi(() => endpoints.network.criticality<SupplierCriticality[]>(), [])
  const graphReq = useApi(() => endpoints.network.graph<NetworkGraphData>(), [])
  const simHistoryReq = useApi(
    () =>
      endpoints.simulation.history<{
        total: number
        items: Array<{
          id: string
          supplier_id: string
          scenario_type: string
          severity: number
          total_affected_entities: number
          overall_severity_band: string
          peak_downstream_impact_pct: number
          direct_annual_spend_at_risk_usd_k: number
          created_at: string
        }>
      }>({ limit: 10 }),
    [],
  )

  const allSuppliers = suppliersReq.data?.data ?? []
  const graphData = graphReq.data?.data ?? null

  const filteredSuppliers = useMemo(() => {
    const q = supplierSearch.trim().toLowerCase()
    if (!q) return allSuppliers
    return allSuppliers.filter(
      (s) =>
        s.supplier_id.toLowerCase().includes(q) ||
        (s.supplier_name ?? '').toLowerCase().includes(q),
    )
  }, [allSuppliers, supplierSearch])

  const selectedMeta = useMemo(
    () => allSuppliers.find((s) => s.supplier_id === supplierId) ?? null,
    [allSuppliers, supplierId],
  )

  const handleRun = async () => {
    if (running) return
    setRunning(true)
    setSimError(null)
    try {
      const response = await endpoints.simulation.run<SimulationResult>({
        supplier_id: supplierId,
        scenario_type: scenarioType,
        severity,
        feature_period: featurePeriod || null,
      })
      const data = response.data
      setResult(data)
      setHistory((prev) => {
        const deduped = prev.filter((item) => item.simulation_id !== data.simulation_id || item.scenario_type !== data.scenario_type)
        return [data, ...deduped].slice(0, 4)
      })
      void simHistoryReq.reload()
    } catch (err) {
      setSimError(err instanceof ApiError ? err.message : 'Simulation failed.')
    } finally {
      setRunning(false)
    }
  }

  const severityDistData = useMemo(() => {
    if (!result) return []
    const all = [
      ...result.affected_suppliers,
      ...result.affected_manufacturers,
      ...result.affected_products,
    ]
    const counts = { CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0 }
    for (const node of all) {
      const lvl = node.impact_level.toUpperCase()
      if (lvl in counts) counts[lvl as keyof typeof counts] += 1
    }
    return [
      { level: 'CRITICAL', count: counts.CRITICAL, color: '#f87171' },
      { level: 'HIGH', count: counts.HIGH, color: '#f5d89a' },
      { level: 'MEDIUM', count: counts.MEDIUM, color: '#c9a96e' },
      { level: 'LOW', count: counts.LOW, color: '#4ade80' },
    ]
  }, [result])

  // Render Cytoscape propagation subgraph strictly from real impacted nodes & live graph edges
  useEffect(() => {
    if (!graphContainerRef.current || !result || !graphData || result.total_affected_entities === 0) {
      if (cyRef.current) {
        cyRef.current.destroy()
        cyRef.current = null
      }
      return
    }

    type WaveNode = { id: string; label: string; hop: number; color: string; shape: 'round-rectangle' | 'rectangle' | 'diamond' }
    const waveNodes: WaveNode[] = [
      {
        id: result.failed_supplier.supplier_id,
        label: `${result.failed_supplier.supplier_id}\n(${result.severity}%)`,
        hop: 0,
        color: '#dc8e89',
        shape: 'round-rectangle',
      },
    ]
    for (const s of result.affected_suppliers) {
      waveNodes.push({
        id: s.supplier_id,
        label: `${s.supplier_id}\n${s.impact_score_pct.toFixed(0)}%`,
        hop: s.hop_distance,
        color: levelColor(s.impact_level),
        shape: 'round-rectangle',
      })
    }
    for (const m of result.affected_manufacturers) {
      waveNodes.push({
        id: m.manufacturer_id,
        label: `${m.manufacturer_id}\n${m.impact_score_pct.toFixed(0)}%`,
        hop: m.hop_distance,
        color: levelColor(m.impact_level),
        shape: 'rectangle',
      })
    }
    for (const p of result.affected_products) {
      waveNodes.push({
        id: p.product_id,
        label: `${p.product_id}\n${p.impact_score_pct.toFixed(0)}%`,
        hop: p.hop_distance,
        color: levelColor(p.impact_level),
        shape: 'diamond',
      })
    }

    const byHop = new Map<number, WaveNode[]>()
    for (const wn of waveNodes) {
      const list = byHop.get(wn.hop) ?? []
      list.push(wn)
      byHop.set(wn.hop, list)
    }

    const maxHopLen = Math.max(1, ...Array.from(byHop.values()).map((l) => l.length))
    const totalH = Math.max(320, maxHopLen * 62)
    const elements: ElementDefinition[] = []

    Array.from(byHop.keys())
      .sort((a, b) => a - b)
      .forEach((hop) => {
        const list = (byHop.get(hop) ?? []).sort((a, b) => a.id.localeCompare(b.id))
        const stepY = list.length > 1 ? totalH / (list.length - 1) : 0
        const startY = list.length > 1 ? 0 : totalH / 2
        list.forEach((wn, idx) => {
          elements.push({
            data: { id: wn.id, label: wn.label, borderColor: wn.color, shape: wn.shape },
            position: { x: hop * 240, y: startY + idx * stepY },
          })
        })
      })

    const nodeIds = new Set(waveNodes.map((n) => n.id))
    for (const e of graphData.edges) {
      if (nodeIds.has(e.source) && nodeIds.has(e.target)) {
        elements.push({
          data: { id: e.id, source: e.source, target: e.target },
        })
      }
    }

    const cy = cytoscape({
      container: graphContainerRef.current,
      elements,
      layout: { name: 'preset', fit: true, padding: 34 },
      minZoom: 0.25,
      maxZoom: 2.5,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'text-wrap': 'wrap',
            'text-valign': 'center',
            'text-halign': 'center',
            'font-family': 'JetBrains Mono, monospace',
            'font-size': '8px',
            color: '#faf8f3',
            width: 68,
            height: 36,
            shape: 'round-rectangle',
            'background-color': '#16161a',
            'border-width': 2,
            'border-color': 'data(borderColor)',
          },
        },
        {
          selector: 'node[shape = "diamond"]',
          style: { shape: 'diamond', width: 82, height: 48 },
        },
        {
          selector: 'node[shape = "rectangle"]',
          style: { shape: 'rectangle', width: 72, height: 38 },
        },
        {
          selector: 'edge',
          style: {
            width: 1.4,
            'line-color': '#6e4e4c',
            'target-arrow-color': '#dc8e89',
            'target-arrow-shape': 'triangle',
            'arrow-scale': 0.7,
            'curve-style': 'bezier',
          },
        },
      ],
    })
    cyRef.current = cy
    return () => {
      cy.destroy()
      cyRef.current = null
    }
  }, [result, graphData])

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 04
        <Badge tone="amber">SIMULATED OUTPUT · SYNTHETIC DATA</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Cascading Failure Simulator</h1>
          <p>Run deterministic disruption scenarios on the multi-tier graph to trace downstream impact and spend at risk.</p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-start', flexWrap: 'wrap' }}>
          <PdfExportButton
            supplierId={supplierId}
            featurePeriod={featurePeriod || '2026-Q4'}
            includeSimulation
            scenarioType={scenarioType}
            severity={severity}
            label="Export Simulation PDF"
          />
          <Button onClick={() => void handleRun()} disabled={running} className="sim-run-btn">
            <Play size={13} />
            {running ? 'Running simulation…' : 'Run Simulation'}
          </Button>
        </div>
      </div>

      {/* Scenario Configuration Control Panel */}
      <Card className="sim-config-card">
        <div className="sim-config-grid">
          <div className="sim-field">
            <label htmlFor="sim-search">Search supplier</label>
            <div className="ne-search">
              <Search size={14} />
              <input
                id="sim-search"
                type="text"
                placeholder="Filter by ID or name..."
                value={supplierSearch}
                onChange={(e) => setSupplierSearch(e.target.value)}
              />
            </div>
          </div>

          <div className="sim-field">
            <label htmlFor="sim-supplier">Originating supplier</label>
            <select
              id="sim-supplier"
              className="ne-select"
              value={supplierId}
              onChange={(e) => setSupplierId(e.target.value)}
            >
              {filteredSuppliers.length === 0 ? (
                <option value={supplierId}>{supplierId}</option>
              ) : (
                filteredSuppliers.map((s) => (
                  <option key={s.supplier_id} value={s.supplier_id}>
                    {s.supplier_id} · T{s.tier ?? '?'} · {s.region_code ?? '—'} · {s.supplier_name ?? ''}
                  </option>
                ))
              )}
            </select>
          </div>

          <div className="sim-field">
            <label htmlFor="sim-scenario">Scenario type</label>
            <select
              id="sim-scenario"
              className="ne-select"
              value={scenarioType}
              onChange={(e) => setScenarioType(e.target.value as 'supplier_shutdown' | 'supplier_disruption')}
            >
              <option value="supplier_shutdown">supplier_shutdown</option>
              <option value="supplier_disruption">supplier_disruption</option>
            </select>
          </div>

          <div className="sim-field">
            <label htmlFor="sim-period">Feature period (optional buffer context)</label>
            <select
              id="sim-period"
              className="ne-select"
              value={featurePeriod}
              onChange={(e) => setFeaturePeriod(e.target.value)}
            >
              <option value="">None</option>
              {VALID_PERIODS.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>
        </div>

        <div className="sim-slider-row">
          <div className="sim-slider-wrap">
            <div className="sim-slider-head">
              <label htmlFor="sim-severity">Disruption severity</label>
              <strong>{severity}%</strong>
            </div>
            <input
              id="sim-severity"
              type="range"
              min={0}
              max={100}
              step={1}
              value={severity}
              onChange={(e) => setSeverity(Number(e.target.value))}
            />
          </div>

          {selectedMeta && (
            <div className="sim-meta-pills">
              <Badge>T{selectedMeta.tier ?? '—'}</Badge>
              <Badge>{selectedMeta.region_code ?? '—'}</Badge>
              <Badge>Crit: {selectedMeta.criticality_score.toFixed(3)}</Badge>
              <Badge>{selectedMeta.dependent_manufacturers} MFG · {selectedMeta.dependent_products} PRD</Badge>
            </div>
          )}
        </div>
      </Card>

      {/* Error / Loading / Empty states */}
      {simError && <ErrorState message={simError} onRetry={() => void handleRun()} />}
      {running && <LoadingState label="Executing deterministic cascading propagation..." />}

      {!running && !result && !simError && (
        <EmptyState
          title="No simulation executed yet"
          detail="Configure a supplier, scenario type, and severity above, then click Run Simulation."
        />
      )}

      {/* Results Workspace */}
      {!running && result && (
        <>
          <div className="cc-kpi-grid">
            <Card className="cc-kpi-card">
              <div className="cc-kpi-head">
                <span>TOTAL AFFECTED ENTITIES</span>
                <Activity size={14} />
              </div>
              <div className="cc-kpi-value">{result.total_affected_entities}</div>
              <div className="cc-kpi-sub">
                {result.entity_impact_counts.suppliers} SUP · {result.entity_impact_counts.manufacturers} MFG · {result.entity_impact_counts.products} PRD
              </div>
            </Card>

            <Card className="cc-kpi-card">
              <div className="cc-kpi-head">
                <span>OVERALL SEVERITY BAND</span>
                <AlertTriangle size={14} />
              </div>
              <div className="cc-kpi-value">
                <Badge tone={bandTone(result.criticality_impact_summary.overall_severity_band)}>
                  {result.criticality_impact_summary.overall_severity_band}
                </Badge>
              </div>
              <div className="cc-kpi-sub">
                Peak impact: {result.criticality_impact_summary.peak_downstream_impact_pct.toFixed(1)}%
              </div>
            </Card>

            <Card className="cc-kpi-card">
              <div className="cc-kpi-head">
                <span>AVG DOWNSTREAM IMPACT</span>
                <Activity size={14} />
              </div>
              <div className="cc-kpi-value">{result.criticality_impact_summary.avg_downstream_impact_pct.toFixed(1)}%</div>
              <div className="cc-kpi-sub">
                {result.criticality_impact_summary.critical_nodes_count} critical · {result.criticality_impact_summary.high_impact_nodes_count} high
              </div>
            </Card>

            <Card className="cc-kpi-card">
              <div className="cc-kpi-head">
                <span>DIRECT SPEND AT RISK</span>
                <AlertTriangle size={14} />
              </div>
              <div className="cc-kpi-value cc-kpi-warn">
                {formatSpendK(result.criticality_impact_summary.direct_annual_spend_at_risk_usd_k)}
              </div>
              <div className="cc-kpi-sub">
                {result.criticality_impact_summary.unmitigated_single_source_components} unmitigated single-source comp.
              </div>
            </Card>
          </div>

          <div className="cc-grid-2">
            <Card className="cc-panel">
              <div className="cc-panel-head">
                <div>
                  <h2>Disruption Propagation Path</h2>
                  <p>Actual downstream nodes grouped by hop distance from {result.failed_supplier.supplier_id}.</p>
                </div>
                <Badge tone="amber">{result.simulation_id}</Badge>
              </div>
              {result.total_affected_entities === 0 ? (
                <EmptyState title="Zero downstream impact" detail="Severity 0% propagated no losses downstream." />
              ) : (
                <div className="sim-graph-box" ref={graphContainerRef} />
              )}
            </Card>

            <Card className="cc-panel">
              <div className="cc-panel-head">
                <div>
                  <h2>Impact Severity Distribution</h2>
                  <p>Downstream entity counts grouped by simulated impact band.</p>
                </div>
                <Badge>is_simulated: {String(result.is_simulated)}</Badge>
              </div>
              <div className="cc-chart-box">
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={severityDistData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                    <CartesianGrid stroke="rgba(229, 184, 105, 0.1)" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="level" tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={{ stroke: 'rgba(229, 184, 105, 0.16)' }} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                    <RechartsTooltip contentStyle={CHART_TOOLTIP_STYLE} cursor={{ fill: 'rgba(229, 184, 105, 0.06)' }} />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]} maxBarSize={44}>
                      {severityDistData.map((entry) => (
                        <Cell key={entry.level} fill={entry.color} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>

          <Card className="cc-panel">
            <div className="cc-panel-head">
              <div>
                <h2>Affected Components & Mitigation Credit</h2>
                <p>Direct outgoing component impacts and best available backup status.</p>
              </div>
              <Badge>{result.affected_components.length} COMPONENTS</Badge>
            </div>
            {result.affected_components.length === 0 ? (
              <EmptyState title="No affected components" detail="Increase severity above 0% to model component loss." />
            ) : (
              <div className="cc-table-wrap">
                <table className="cc-table">
                  <thead>
                    <tr>
                      <th>Component</th>
                      <th>Single-Source</th>
                      <th>Raw → Effective Loss</th>
                      <th>Spend</th>
                      <th>Best Alternative</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.affected_components.map((c) => (
                      <tr key={c.component_id}>
                        <td>
                          <div className="cc-primary-cell">{c.component_id}</div>
                          <div className="cc-secondary-cell">{c.component_name ?? '—'}</div>
                        </td>
                        <td>
                          <Badge tone={c.is_single_source ? 'amber' : 'neutral'}>
                            {c.is_single_source ? 'YES' : 'NO'}
                          </Badge>
                        </td>
                        <td className="cc-mono-cell">
                          {c.raw_loss_pct.toFixed(1)}% → {c.effective_loss_pct.toFixed(1)}%
                        </td>
                        <td className="cc-mono-cell">{formatSpendK(c.annual_spend_usd_k)}</td>
                        <td className="cc-mono-cell">
                          {c.best_alternative.status}
                          {c.best_alternative.best_candidate_id ? ` (${c.best_alternative.best_candidate_id})` : ''}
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
                <h2>Assumptions & Limitations</h2>
                <p>Transparent notes governing this deterministic synthetic simulation.</p>
              </div>
            </div>
            <ul className="sim-assumptions">
              {result.assumptions_and_limitations.map((line, i) => (
                <li key={i}>{line}</li>
              ))}
            </ul>
          </Card>
        </>
      )}

      {/* Session-Only Scenario Comparison */}
      {history.length > 0 && (
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Session Scenario Comparison</h2>
              <p>In-memory comparison of executed runs in this browser session (not persisted to backend).</p>
            </div>
            <Button onClick={() => setHistory([])}>
              <Trash2 size={12} /> Clear
            </Button>
          </div>
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>Simulation ID</th>
                  <th>Scenario</th>
                  <th>Severity</th>
                  <th>Affected (S/M/P)</th>
                  <th>Peak %</th>
                  <th>Spend at Risk</th>
                  <th>Band</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={`${h.simulation_id}-${h.scenario_type}`}>
                    <td className="cc-primary-cell">{h.simulation_id}</td>
                    <td className="cc-mono-cell">{h.scenario_type}</td>
                    <td className="cc-mono-cell">{h.severity}%</td>
                    <td className="cc-mono-cell">
                      {h.entity_impact_counts.suppliers} / {h.entity_impact_counts.manufacturers} / {h.entity_impact_counts.products}
                    </td>
                    <td className="cc-mono-cell">{h.criticality_impact_summary.peak_downstream_impact_pct.toFixed(1)}%</td>
                    <td className="cc-mono-cell">{formatSpendK(h.criticality_impact_summary.direct_annual_spend_at_risk_usd_k)}</td>
                    <td>
                      <Badge tone={bandTone(h.criticality_impact_summary.overall_severity_band)}>
                        {h.criticality_impact_summary.overall_severity_band}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {/* Persisted SQLite Simulation History */}
      <Card className="cc-panel">
        <div className="cc-panel-head">
          <div>
            <h2>Saved Simulation History (SQLite)</h2>
            <p>Shared local history (not user-isolated — no authentication yet). Open or delete past runs.</p>
          </div>
          <Button className="button-quiet" onClick={() => void simHistoryReq.reload()}>
            Refresh
          </Button>
        </div>
        {simHistoryReq.loading ? (
          <LoadingState label="Loading saved simulation history" />
        ) : simHistoryReq.error ? (
          <ErrorState message={simHistoryReq.error.message} onRetry={() => void simHistoryReq.reload()} />
        ) : (simHistoryReq.data?.data.items.length ?? 0) === 0 ? (
          <EmptyState title="No saved simulations yet" detail="Run a simulation above to persist it to SQLite." />
        ) : (
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>Supplier</th>
                  <th>Scenario</th>
                  <th>Severity</th>
                  <th>Affected</th>
                  <th>Band</th>
                  <th>Created (UTC)</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {simHistoryReq.data!.data.items.map((item) => (
                  <tr key={item.id}>
                    <td className="cc-primary-cell">{item.supplier_id}</td>
                    <td className="cc-mono-cell">{item.scenario_type}</td>
                    <td className="cc-mono-cell">{item.severity}%</td>
                    <td className="cc-mono-cell">{item.total_affected_entities}</td>
                    <td><Badge tone={bandTone(item.overall_severity_band)}>{item.overall_severity_band}</Badge></td>
                    <td className="cc-mono-cell">{item.created_at.slice(0, 19).replace('T', ' ')}</td>
                    <td style={{ display: 'flex', gap: '6px' }}>
                      <Button
                        onClick={async () => {
                          const detail = await endpoints.simulation.historyItem<{ result: SimulationResult }>(item.id)
                          setResult(detail.data.result)
                        }}
                      >
                        Open
                      </Button>
                      <Button
                        onClick={async () => {
                          if (!window.confirm(`Delete saved simulation for ${item.supplier_id}?`)) return
                          await endpoints.simulation.deleteHistory(item.id)
                          void simHistoryReq.reload()
                        }}
                      >
                        <Trash2 size={12} /> Delete
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </section>
  )
}
