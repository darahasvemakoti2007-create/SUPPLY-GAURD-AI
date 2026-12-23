import { useMemo } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  Factory,
  Globe2,
  Network,
  ShieldAlert,
} from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { Badge, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { PdfExportButton } from '../components/ui/PdfExportButton'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import type { SupplierProfile360 as ProfileData } from '../types/intelligence'

const CHART_TOOLTIP_STYLE = {
  backgroundColor: 'rgba(16, 16, 20, 0.96)',
  border: '1px solid rgba(229, 184, 105, 0.28)',
  borderRadius: '8px',
  color: '#faf8f3',
  fontSize: '11px',
  fontFamily: 'JetBrains Mono, monospace',
}

function riskTone(level: string | null | undefined): 'red' | 'amber' | 'green' | 'neutral' {
  const norm = (level ?? '').toUpperCase()
  if (norm === 'HIGH' || norm === 'CRITICAL') return 'red'
  if (norm === 'MEDIUM') return 'amber'
  if (norm === 'LOW') return 'green'
  return 'neutral'
}

export function SupplierProfile360() {
  const { supplierId = '' } = useParams<{ supplierId: string }>()
  const profileReq = useApi(
    () => endpoints.suppliers.profile<ProfileData>(supplierId),
    [supplierId],
  )

  const profile = profileReq.data?.data ?? null

  const trendData = useMemo(() => {
    if (!profile) return []
    return profile.history.map((h) => ({
      period: h.period_id ?? '—',
      otd: h.on_time_delivery_rate_pct,
      stability: h.financial_stability_score,
      geoRisk: h.geographic_risk_score,
    }))
  }, [profile])

  if (profileReq.loading) {
    return (
      <section className="page-wrap cc-page">
        <LoadingState label={`Loading Supplier Intelligence 360 for ${supplierId}…`} />
      </section>
    )
  }

  if (profileReq.error || !profile) {
    return (
      <section className="page-wrap cc-page">
        <Link to="/suppliers/directory" className="button button-quiet" style={{ alignSelf: 'flex-start', textDecoration: 'none' }}>
          <ArrowLeft size={13} /> Back to Directory
        </Link>
        <ErrorState
          message={profileReq.error?.message ?? 'Supplier profile not found.'}
          onRetry={() => void profileReq.reload()}
        />
      </section>
    )
  }

  const { supplier, criticality, risk_prediction, connected_components, single_points_of_failure, downstream_impact, alternatives, simulation_history } = profile

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SUPPLIER 360 / {supplier.supplier_id}
        <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>{supplier.supplier_name}</h1>
          <p>
            {supplier.supplier_id} · Tier {supplier.tier ?? '—'} · {supplier.specialty_category ?? 'General'} · {supplier.location.hub_name ?? supplier.location.region_code ?? '—'} ({supplier.location.country_code ?? '—'})
          </p>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <Link to="/suppliers/directory" className="button button-quiet" style={{ textDecoration: 'none' }}>
            <ArrowLeft size={13} /> Directory
          </Link>
          <PdfExportButton
            supplierId={supplier.supplier_id}
            includeSimulation={simulation_history.length > 0}
            label="Export 360 PDF"
          />
        </div>
      </div>

      {/* KPI Strip */}
      <div className="cc-kpi-grid">
        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>PREDICTED RISK</span>
            <ShieldAlert size={14} />
          </div>
          <div className="cc-kpi-value">
            {risk_prediction ? `${(risk_prediction.risk_probability * 100).toFixed(1)}%` : '—'}
          </div>
          <div className="cc-kpi-sub">
            {risk_prediction ? (
              <Badge tone={riskTone(risk_prediction.risk_category)}>
                {risk_prediction.risk_category} · {risk_prediction.prediction_period}
              </Badge>
            ) : 'Prediction unavailable'}
          </div>
        </Card>

        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>CRITICALITY SCORE</span>
            <Network size={14} />
          </div>
          <div className="cc-kpi-value">
            {criticality ? criticality.criticality_score_100.toFixed(1) : '—'}
          </div>
          <div className="cc-kpi-sub">
            {criticality ? `${(criticality.single_source_exposure * 100).toFixed(0)}% single-source exposure` : 'Not computed'}
          </div>
        </Card>

        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>DOWNSTREAM EXPOSURE</span>
            <Globe2 size={14} />
          </div>
          <div className="cc-kpi-value">{downstream_impact.affected_product_count}</div>
          <div className="cc-kpi-sub">
            {downstream_impact.affected_manufacturer_count} plants · {downstream_impact.affected_supplier_count} suppliers impacted
          </div>
        </Card>

        <Card className="cc-kpi-card">
          <div className="cc-kpi-head">
            <span>BACKUP ALTERNATIVES</span>
            <Factory size={14} />
          </div>
          <div className="cc-kpi-value">
            {alternatives.pre_qualified_count ?? 0} / {alternatives.total_candidates_found}
          </div>
          <div className="cc-kpi-sub">
            Pre-qualified / total candidates · {single_points_of_failure.length} active SPOFs
          </div>
        </Card>
      </div>

      {/* Historical Trends + Metadata */}
      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Historical Indicator Trends</h2>
              <p>Quarterly synthetic observations for on-time delivery, financial stability, and geographic risk.</p>
            </div>
            <Badge>{trendData.length} QUARTERS</Badge>
          </div>
          {trendData.length === 0 ? (
            <EmptyState title="No historical observations" detail="No quarterly indicator history found for this supplier." />
          ) : (
            <div className="cc-chart-box">
              <ResponsiveContainer width="100%" height={250}>
                <LineChart data={trendData} margin={{ top: 8, right: 14, left: -16, bottom: 4 }}>
                  <CartesianGrid stroke="rgba(229, 184, 105, 0.1)" strokeDasharray="3 3" vertical={false} />
                  <XAxis dataKey="period" tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={{ stroke: 'rgba(229, 184, 105, 0.16)' }} tickLine={false} />
                  <YAxis tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                  <RechartsTooltip contentStyle={CHART_TOOLTIP_STYLE} />
                  <Legend wrapperStyle={{ fontSize: '10px', fontFamily: 'JetBrains Mono' }} />
                  <Line type="monotone" dataKey="otd" name="OTD %" stroke="#4ade80" strokeWidth={2} dot={{ r: 2.5 }} />
                  <Line type="monotone" dataKey="stability" name="Stability" stroke="#e5b869" strokeWidth={2} dot={{ r: 2.5 }} />
                  <Line type="monotone" dataKey="geoRisk" name="Geo Risk" stroke="#f87171" strokeWidth={2} dot={{ r: 2.5 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>

        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Supplier & Location Metadata</h2>
              <p>Verified attributes from the synthetic supply-network graph.</p>
            </div>
            <Badge>{supplier.location.trade_corridor_group ?? 'N/A'}</Badge>
          </div>
          <div className="cc-stat-list">
            <div className="cc-stat-row"><span>Location Hub</span><strong>{supplier.location.hub_name ?? '—'} ({supplier.location.location_id ?? '—'})</strong></div>
            <div className="cc-stat-row"><span>Region / Country</span><strong>{supplier.location.region_code ?? '—'} / {supplier.location.country_code ?? '—'}</strong></div>
            <div className="cc-stat-row"><span>Company Size Band</span><strong>{supplier.company_size_band ?? '—'}</strong></div>
            <div className="cc-stat-row"><span>Max Monthly Capacity</span><strong>{supplier.max_monthly_capacity_units?.toLocaleString() ?? '—'} units</strong></div>
            <div className="cc-stat-row"><span>Certifications</span><strong>{supplier.certifications_count ?? '—'}</strong></div>
            <div className="cc-stat-row"><span>Geopolitical Risk Index</span><strong>{supplier.location.geopolitical_risk_index ?? '—'}</strong></div>
            <div className="cc-stat-row"><span>Natural Disaster Index</span><strong>{supplier.location.natural_disaster_risk_index ?? '—'}</strong></div>
            <div className="cc-stat-row"><span>Connected Components</span><strong>{connected_components.length}</strong></div>
          </div>
        </Card>
      </div>

      {/* Components & Downstream Products */}
      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Connected Components & SPOFs</h2>
              <p>Components linked to this supplier and single-source vulnerability status.</p>
            </div>
            <AlertTriangle size={15} style={{ color: '#e5b869' }} />
          </div>
          {connected_components.length === 0 ? (
            <EmptyState title="No connected components" detail="No component edges recorded for this supplier." />
          ) : (
            <div className="cc-table-wrap">
              <table className="cc-table">
                <thead>
                  <tr>
                    <th>Component ID</th>
                    <th>Name</th>
                    <th>Sourcing</th>
                  </tr>
                </thead>
                <tbody>
                  {connected_components.map((c) => (
                    <tr key={c.component_id}>
                      <td className="cc-primary-cell">{c.component_id}</td>
                      <td className="cc-secondary-cell">{c.component_name ?? '—'}</td>
                      <td>
                        <Badge tone={c.is_single_source ? 'amber' : 'green'}>
                          {c.is_single_source ? 'SINGLE-SOURCE' : 'DUAL / MULTI'}
                        </Badge>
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
              <h2>Alternative Suppliers</h2>
              <p>Top ranked backup candidates from the deterministic recommendation engine.</p>
            </div>
            <Link to={`/suppliers?supplier=${encodeURIComponent(supplier.supplier_id)}`} className="ne-link-btn" style={{ textDecoration: 'none' }}>
              Compare all
            </Link>
          </div>
          {alternatives.recommendations.length === 0 ? (
            <EmptyState title="No backup candidates" detail="No alternative supplier records exist for this supplier." />
          ) : (
            <div className="cc-table-wrap">
              <table className="cc-table">
                <thead>
                  <tr>
                    <th>Candidate</th>
                    <th>Component</th>
                    <th>Status</th>
                    <th>Score</th>
                  </tr>
                </thead>
                <tbody>
                  {alternatives.recommendations.map((rec) => (
                    <tr key={rec.alt_id}>
                      <td>
                        <div className="cc-primary-cell">{rec.candidate_supplier_id}</div>
                        <div className="cc-secondary-cell">{rec.candidate_supplier_name ?? '—'}</div>
                      </td>
                      <td className="cc-mono-cell">{rec.component_id}</td>
                      <td>
                        <Badge tone={rec.is_production_ready ? 'green' : 'amber'}>
                          {rec.qualification_status}
                        </Badge>
                      </td>
                      <td className="cc-mono-cell">{rec.suitability_score_100.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      {/* Simulation History (strictly current user's runs) */}
      <Card className="cc-panel">
        <div className="cc-panel-head">
          <div>
            <h2>Your Simulation Runs for {supplier.supplier_id}</h2>
            <p>Hypothetical disruption scenarios you have persisted for this supplier (private to your account).</p>
          </div>
          <Link to={`/simulation?supplier=${encodeURIComponent(supplier.supplier_id)}`} className="button button-quiet" style={{ textDecoration: 'none' }}>
            <Activity size={13} /> Run Stress Test
          </Link>
        </div>
        {simulation_history.length === 0 ? (
          <EmptyState
            title="No simulations recorded"
            detail="Run a Stress Test for this supplier to track cascading impact results here."
          />
        ) : (
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Scenario</th>
                  <th>Severity</th>
                  <th>Band</th>
                  <th>Affected</th>
                  <th>Peak Impact</th>
                </tr>
              </thead>
              <tbody>
                {simulation_history.map((run) => (
                  <tr key={run.id}>
                    <td className="cc-mono-cell">{new Date(run.created_at).toLocaleString()}</td>
                    <td className="cc-mono-cell">{run.scenario_type}</td>
                    <td className="cc-mono-cell">{run.severity}%</td>
                    <td><Badge tone={riskTone(run.overall_severity_band)}>{run.overall_severity_band}</Badge></td>
                    <td className="cc-mono-cell">{run.total_affected_entities}</td>
                    <td className="cc-mono-cell">{run.peak_downstream_impact_pct.toFixed(1)}%</td>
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
