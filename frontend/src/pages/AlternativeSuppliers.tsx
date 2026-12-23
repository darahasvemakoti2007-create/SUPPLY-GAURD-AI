import { useEffect, useMemo, useState } from 'react'
import { AlertTriangle, CheckSquare, Factory, RefreshCw, Search, Square } from 'lucide-react'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import type {
  RecommendationCandidate,
  RecommendationsResponse,
  SupplierCriticality,
} from '../types/intelligence'

function qualTone(status: string): 'green' | 'amber' | 'red' | 'neutral' {
  if (status === 'PRE_QUALIFIED') return 'green'
  if (status === 'IN_REVIEW') return 'amber'
  if (status === 'UNQUALIFIED') return 'red'
  return 'neutral'
}

function formatWeightLabel(key: string): string {
  return key.replace(/_/g, ' ')
}

export function AlternativeSuppliers() {
  const [supplierSearch, setSupplierSearch] = useState('')
  const [supplierId, setSupplierId] = useState('SUP-095')
  const [componentId, setComponentId] = useState('')
  const [topK, setTopK] = useState(5)
  const [compareKeys, setCompareKeys] = useState<string[]>([])

  const suppliersReq = useApi(() => endpoints.network.criticality<SupplierCriticality[]>(), [])
  const recsReq = useApi(
    () =>
      endpoints.recommendations.suppliers<RecommendationsResponse>(supplierId, {
        component_id: componentId || undefined,
        top_k: topK,
      }),
    [supplierId, componentId, topK],
  )

  const allSuppliers = suppliersReq.data?.data ?? []
  const response = recsReq.data?.data ?? null
  const recs = response?.recommendations ?? []

  // Auto-select up to 2 top candidates for side-by-side comparison whenever results change
  useEffect(() => {
    setCompareKeys(recs.slice(0, 2).map((r) => r.alt_id))
  }, [recs])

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

  const toggleCompare = (altId: string) => {
    setCompareKeys((prev) =>
      prev.includes(altId) ? prev.filter((k) => k !== altId) : [...prev, altId],
    )
  }

  const comparedCandidates: RecommendationCandidate[] = useMemo(
    () => recs.filter((r) => compareKeys.includes(r.alt_id)),
    [recs, compareKeys],
  )

  const maxSuitability = useMemo(
    () => Math.max(0, ...comparedCandidates.map((c) => c.suitability_score_100)),
    [comparedCandidates],
  )

  const suppliedComponents = response?.primary_supplier.supplied_component_ids ?? []

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 05
        <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Alternative Supplier Intelligence</h1>
          <p>Ranked backup supplier candidates evaluated on qualification, compatibility, spare capacity, switching time, cost, and geographic diversification.</p>
        </div>
        <Button className="button-quiet" onClick={() => void recsReq.reload()} disabled={recsReq.loading}>
          <RefreshCw size={13} className={recsReq.loading ? 'spin' : ''} />
          Refresh candidates
        </Button>
      </div>

      {/* Supplier & Component Selector */}
      <Card className="ne-controls">
        <div className="ne-search">
          <Search size={14} />
          <input
            type="text"
            placeholder="Filter supplier dropdown by ID or name..."
            value={supplierSearch}
            onChange={(e) => setSupplierSearch(e.target.value)}
          />
        </div>
        <select
          className="ne-select ri-supplier-select"
          aria-label="Select primary supplier"
          value={supplierId}
          onChange={(e) => {
            setSupplierId(e.target.value)
            setComponentId('')
          }}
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
        <select
          className="ne-select"
          aria-label="Select component"
          value={componentId}
          onChange={(e) => setComponentId(e.target.value)}
        >
          <option value="">All supplied components</option>
          {suppliedComponents.map((cid) => (
            <option key={cid} value={cid}>{cid}</option>
          ))}
        </select>
        <select
          className="ne-select"
          aria-label="Select top K candidates"
          value={String(topK)}
          onChange={(e) => setTopK(Number(e.target.value))}
        >
          {[5, 10, 20].map((k) => (
            <option key={k} value={String(k)}>Top {k}</option>
          ))}
        </select>
      </Card>

      {/* Primary Supplier Context Strip */}
      {selectedMeta && (
        <div className="ne-strip ri-strip">
          <div><span>PRIMARY SUPPLIER</span><strong>{selectedMeta.supplier_id}</strong></div>
          <div><span>TIER</span><strong>Tier {selectedMeta.tier ?? '—'}</strong></div>
          <div><span>REGION</span><strong>{selectedMeta.region_code ?? '—'}</strong></div>
          <div><span>CRITICALITY</span><strong>{selectedMeta.criticality_score.toFixed(3)}</strong></div>
          <div><span>CANDIDATES</span><strong>{response?.total_candidates_found ?? '—'}</strong></div>
          <div>
            <span>PRE-QUALIFIED</span>
            <strong style={{ color: (response?.pre_qualified_count ?? 0) > 0 ? '#4ade80' : '#f5d89a' }}>
              {response?.pre_qualified_count ?? 0} / {response?.total_candidates_found ?? 0}
            </strong>
          </div>
        </div>
      )}

      {/* Results */}
      {recsReq.loading ? (
        <LoadingState label="Ranking alternative supplier candidates" />
      ) : recsReq.error ? (
        <ErrorState message={recsReq.error.message} onRetry={() => void recsReq.reload()} />
      ) : !response || recs.length === 0 ? (
        <EmptyState
          title="No compatible alternatives found"
          detail={response?.message ?? 'No backup supplier candidates exist for this selection.'}
        />
      ) : (
        <>
          {/* Ranked Candidate Cards */}
          <div className="alt-cards-grid">
            {recs.map((rec) => {
              const isSelected = compareKeys.includes(rec.alt_id)
              return (
                <Card key={rec.alt_id} className={`alt-card ${isSelected ? 'alt-card-selected' : ''}`}>
                  <div className="alt-card-head">
                    <div>
                      <div className="alt-rank-line">
                        <span className="alt-rank">#{rec.rank}</span>
                        <strong>{rec.candidate_supplier_id}</strong>
                        <Badge>T{rec.candidate_tier ?? '—'}</Badge>
                        <Badge tone={qualTone(rec.qualification_status)}>{rec.qualification_status}</Badge>
                      </div>
                      <div className="alt-cand-name">{rec.candidate_supplier_name ?? '—'}</div>
                      <div className="alt-comp-line">
                        {rec.component_id} · {rec.component_name ?? '—'}
                      </div>
                    </div>
                    <div className="alt-score-box">
                      <span>SUITABILITY</span>
                      <strong>{rec.suitability_score_100.toFixed(1)}</strong>
                    </div>
                  </div>

                  <div className="alt-ready-line">
                    {rec.is_production_ready ? (
                      <Badge tone="green">PRODUCTION-READY (PRE_QUALIFIED)</Badge>
                    ) : (
                      <Badge tone="amber">NOT PRODUCTION-READY ({rec.qualification_status})</Badge>
                    )}
                    <button
                      type="button"
                      className="alt-compare-toggle"
                      onClick={() => toggleCompare(rec.alt_id)}
                    >
                      {isSelected ? <CheckSquare size={14} /> : <Square size={14} />}
                      Compare
                    </button>
                  </div>

                  <div className="alt-metrics-grid">
                    <div><span>SPARE CAP.</span><strong>{rec.attributes.spare_capacity_pct.toFixed(1)}%</strong></div>
                    <div><span>SWITCH TIME</span><strong>{rec.attributes.switching_lead_time_days}d</strong></div>
                    <div><span>COST DELTA</span><strong>{rec.attributes.unit_cost_delta_pct >= 0 ? '+' : ''}{rec.attributes.unit_cost_delta_pct.toFixed(1)}%</strong></div>
                    <div><span>COMPATIBILITY</span><strong>{rec.attributes.technical_compatibility_score.toFixed(2)}</strong></div>
                    <div><span>REGION</span><strong>{rec.attributes.candidate_region_code ?? '—'}</strong></div>
                    <div><span>EST. LEAD TIME</span><strong>{rec.attributes.estimated_lead_time_days}d</strong></div>
                  </div>

                  <div className="alt-notes">
                    <div>
                      <h4>Strengths</h4>
                      <ul>{rec.why_recommended.map((w, i) => <li key={i}>{w}</li>)}</ul>
                    </div>
                    {rec.trade_offs.length > 0 && (
                      <div>
                        <h4>Trade-offs & Caveats</h4>
                        <ul className="alt-tradeoffs">{rec.trade_offs.map((t, i) => <li key={i}>{t}</li>)}</ul>
                      </div>
                    )}
                    {rec.missing_data_warnings.length > 0 && (
                      <div className="ri-warning">
                        <AlertTriangle size={13} />
                        <span>{rec.missing_data_warnings.join(' ')}</span>
                      </div>
                    )}
                  </div>
                </Card>
              )
            })}
          </div>

          {/* Candidate Comparison Table */}
          {comparedCandidates.length >= 2 && (
            <Card className="cc-panel">
              <div className="cc-panel-head">
                <div>
                  <h2>Side-by-Side Candidate Comparison</h2>
                  <p>Comparing {comparedCandidates.length} selected candidates directly from backend attributes.</p>
                </div>
                <Factory size={15} style={{ color: '#8496a8' }} />
              </div>
              <div className="cc-table-wrap">
                <table className="cc-table">
                  <thead>
                    <tr>
                      <th>Attribute</th>
                      {comparedCandidates.map((c) => (
                        <th key={c.alt_id}>{c.candidate_supplier_id} ({c.component_id})</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    <tr>
                      <td className="cc-primary-cell">Suitability Score</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id} className="cc-mono-cell" style={{ color: c.suitability_score_100 === maxSuitability ? '#f5d89a' : undefined }}>
                          {c.suitability_score_100.toFixed(2)} / 100{c.suitability_score_100 === maxSuitability ? ' ★' : ''}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="cc-primary-cell">Qualification Status</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id}>
                          <Badge tone={qualTone(c.qualification_status)}>{c.qualification_status}</Badge>
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="cc-primary-cell">Spare Capacity</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id} className="cc-mono-cell">
                          {c.attributes.spare_capacity_pct.toFixed(1)}% ({c.attributes.max_available_monthly_units.toLocaleString()} u/mo)
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="cc-primary-cell">Switching / Est. Lead Time</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id} className="cc-mono-cell">
                          {c.attributes.switching_lead_time_days}d / {c.attributes.estimated_lead_time_days}d
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="cc-primary-cell">Unit Cost Delta / Switch Cost</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id} className="cc-mono-cell">
                          {c.attributes.unit_cost_delta_pct >= 0 ? '+' : ''}{c.attributes.unit_cost_delta_pct.toFixed(1)}% / ${c.attributes.switching_cost_usd_k.toFixed(1)}k
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="cc-primary-cell">Region / Same as Primary</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id} className="cc-mono-cell">
                          {c.attributes.candidate_region_code ?? '—'} · {c.attributes.same_region_as_primary ? 'Yes' : 'No'}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="cc-primary-cell">Latest Financial / OTD ({response.risk_context_period ?? 'N/A'})</td>
                      {comparedCandidates.map((c) => (
                        <td key={c.alt_id} className="cc-mono-cell">
                          {c.attributes.latest_financial_stability_score?.toFixed(1) ?? 'N/A'} / {c.attributes.latest_on_time_delivery_rate_pct?.toFixed(1) ?? 'N/A'}%
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            </Card>
          )}

          {/* Scoring Methodology */}
          <Card className="cc-panel">
            <div className="cc-panel-head">
              <div>
                <h2>Recommendation Scoring Methodology</h2>
                <p>Deterministic weights returned by the backend recommendation engine.</p>
              </div>
              <Badge>TOTAL WEIGHT 100%</Badge>
            </div>
            <div className="cc-stat-list">
              {Object.entries(response.scoring_weights).map(([key, weight]) => (
                <div className="ri-imp-row" key={key}>
                  <span className="cc-primary-cell">{formatWeightLabel(key)}</span>
                  <div className="cc-bar-track">
                    <div className="cc-bar-fill" style={{ width: `${weight * 100 * 3.5}%` }} />
                  </div>
                  <strong className="cc-mono-cell">{(weight * 100).toFixed(0)}%</strong>
                </div>
              ))}
            </div>
            {response.qualification_disclaimer && (
              <div className="ri-warning">
                <AlertTriangle size={14} />
                <span>{response.qualification_disclaimer}</span>
              </div>
            )}
          </Card>
        </>
      )}
    </section>
  )
}
