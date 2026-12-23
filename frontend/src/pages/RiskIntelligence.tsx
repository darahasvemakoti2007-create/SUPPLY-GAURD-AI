import { useMemo, useState } from 'react'
import { AlertTriangle, BrainCircuit, RefreshCw, Search, ShieldAlert, Trash2 } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { PdfExportButton } from '../components/ui/PdfExportButton'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import type {
  ModelMetadata,
  SupplierCriticality,
  SupplierRiskExplanation,
  SupplierRiskPrediction,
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

function riskTone(cat: string): 'red' | 'amber' | 'green' | 'neutral' {
  const norm = cat.toUpperCase()
  if (norm === 'HIGH' || norm === 'ELEVATED') return 'red'
  if (norm === 'MEDIUM') return 'amber'
  if (norm === 'LOW' || norm === 'FAVORABLE') return 'green'
  return 'neutral'
}

export function RiskIntelligence() {
  const [supplierSearch, setSupplierSearch] = useState('')
  const [selectedSupplierId, setSelectedSupplierId] = useState('SUP-095')
  const [featurePeriod, setFeaturePeriod] = useState('2026-Q4')
  const [topK, setTopK] = useState(5)

  const suppliersReq = useApi(() => endpoints.network.criticality<SupplierCriticality[]>(), [])
  const metadataReq = useApi(() => endpoints.ml.metadata<ModelMetadata>(), [])
  const reportHistoryReq = useApi(
    () => endpoints.reports.history<{ total: number; items: Array<{ id: string; supplier_id: string; feature_period: string; include_simulation: boolean; filename: string; created_at: string }> }>({ limit: 10 }),
    [],
  )
  const predictionReq = useApi(
    () => endpoints.ml.prediction<SupplierRiskPrediction>(selectedSupplierId, featurePeriod),
    [selectedSupplierId, featurePeriod],
  )
  const explanationReq = useApi(
    () =>
      endpoints.ml.explanation<SupplierRiskExplanation>(selectedSupplierId, {
        feature_period: featurePeriod,
        top_k: topK,
      }),
    [selectedSupplierId, featurePeriod, topK],
  )

  const allSuppliers = suppliersReq.data?.data ?? []
  const metadata = metadataReq.data?.data ?? null
  const prediction = predictionReq.data?.data ?? null
  const explanation = explanationReq.data?.data ?? null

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
    () => allSuppliers.find((s) => s.supplier_id === selectedSupplierId) ?? null,
    [allSuppliers, selectedSupplierId],
  )

  const zChartData = useMemo(() => {
    const list = explanation?.top_contributing_indicators ?? []
    return list.map((item) => ({
      feature: item.feature.replace(/_/g, ' '),
      z_score: item.z_score,
      signal: item.relative_signal,
    }))
  }, [explanation])

  const refreshAll = () => {
    void predictionReq.reload()
    void explanationReq.reload()
    void metadataReq.reload()
  }

  const isRefreshing = predictionReq.loading || explanationReq.loading

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 03
        <Badge tone="amber">SYNTHETIC MODEL · NOT PRODUCTION VALIDATED</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Risk Intelligence</h1>
          <p>Next-quarter supplier high-risk probabilities, grounded statistical explanations, and saved model evaluation metrics.</p>
        </div>
        <div style={{ display: 'flex', gap: '8px', alignItems: 'flex-start', flexWrap: 'wrap' }}>
          <PdfExportButton
            supplierId={selectedSupplierId}
            featurePeriod={featurePeriod}
            includeSimulation={false}
          />
          <Button className="button-quiet" onClick={refreshAll} disabled={isRefreshing}>
            <RefreshCw size={13} className={isRefreshing ? 'spin' : ''} />
            Refresh analysis
          </Button>
        </div>
      </div>

      {/* Section A: Supplier & Period Selection */}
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
          value={selectedSupplierId}
          aria-label="Select supplier"
          onChange={(e) => setSelectedSupplierId(e.target.value)}
        >
          {filteredSuppliers.length === 0 ? (
            <option value={selectedSupplierId}>{selectedSupplierId} (no search match)</option>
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
          value={featurePeriod}
          aria-label="Select feature period"
          onChange={(e) => setFeaturePeriod(e.target.value)}
        >
          {VALID_PERIODS.map((p) => (
            <option key={p} value={p}>{p}</option>
          ))}
        </select>
        <select
          className="ne-select"
          value={String(topK)}
          aria-label="Select top K indicators"
          onChange={(e) => setTopK(Number(e.target.value))}
        >
          {[5, 8, 10, 12].map((k) => (
            <option key={k} value={String(k)}>Top {k} factors</option>
          ))}
        </select>
      </Card>

      {selectedMeta && (
        <div className="ne-strip ri-strip">
          <div><span>SUPPLIER ID</span><strong>{selectedMeta.supplier_id}</strong></div>
          <div><span>TIER</span><strong>Tier {selectedMeta.tier ?? '—'}</strong></div>
          <div><span>REGION</span><strong>{selectedMeta.region_code ?? '—'}</strong></div>
          <div><span>LOCATION</span><strong>{selectedMeta.location_id ?? '—'}</strong></div>
          <div><span>CRITICALITY</span><strong>{selectedMeta.criticality_score.toFixed(3)}</strong></div>
          <div><span>DEP. MFG / PRD</span><strong>{selectedMeta.dependent_manufacturers} / {selectedMeta.dependent_products}</strong></div>
        </div>
      )}

      {/* Section B: Risk Prediction + Section C: Explainable AI */}
      <div className="ri-top-grid">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Next-Quarter Risk Prediction</h2>
              <p>Estimated probability of high-risk state — not an observed outcome.</p>
            </div>
            <ShieldAlert size={15} style={{ color: '#8496a8' }} />
          </div>

          {predictionReq.loading ? (
            <LoadingState label="Running saved risk model" />
          ) : predictionReq.error ? (
            <ErrorState message={predictionReq.error.message} onRetry={() => void predictionReq.reload()} />
          ) : !prediction ? (
            <EmptyState title="No prediction returned" detail="Select a valid supplier and period." />
          ) : (
            <div className="ri-pred-body">
              <div className="ri-prob-row">
                <div>
                  <div className="ri-prob-val">{(prediction.risk_probability * 100).toFixed(1)}%</div>
                  <div className="ri-prob-sub">Predicted risk probability ({prediction.supplier_id})</div>
                </div>
                <Badge tone={riskTone(prediction.risk_category)}>{prediction.risk_category} RISK</Badge>
              </div>

              <div className="ri-prob-track">
                <div
                  className={`ri-prob-fill ri-fill-${prediction.risk_category.toLowerCase()}`}
                  style={{ width: `${Math.min(100, Math.max(2, prediction.risk_probability * 100))}%` }}
                />
                <span className="ri-thresh" style={{ left: '35%' }} title="MEDIUM threshold (35%)" />
                <span className="ri-thresh" style={{ left: '60%' }} title="HIGH threshold (60%)" />
              </div>
              <div className="ri-prob-scale">
                <span>0% LOW</span>
                <span>35% MEDIUM</span>
                <span>60% HIGH</span>
                <span>100%</span>
              </div>

              <div className="cc-stat-list">
                <div className="cc-stat-row">
                  <span>Observation period</span>
                  <strong>{prediction.feature_period}</strong>
                </div>
                <div className="cc-stat-row">
                  <span>Forecast period</span>
                  <strong>{prediction.prediction_period}</strong>
                </div>
                <div className="cc-stat-row">
                  <span>Model algorithm</span>
                  <strong>{prediction.selected_model}</strong>
                </div>
                <div className="cc-stat-row">
                  <span>Model version</span>
                  <strong>{prediction.model_version}</strong>
                </div>
              </div>

              <div className="ri-warning">
                <AlertTriangle size={14} />
                <span>{prediction.provenance_warning}</span>
              </div>
            </div>
          )}
        </Card>

        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Contributing Indicators (Z-Score vs. Training Baseline)</h2>
              <p>Statistical deviations weighted by global validation permutation importance — non-causal.</p>
            </div>
            <Badge>{explanation?.top_contributing_indicators.length ?? 0} FACTORS</Badge>
          </div>

          {explanationReq.loading ? (
            <LoadingState label="Loading indicator explanations" />
          ) : explanationReq.error ? (
            <ErrorState message={explanationReq.error.message} onRetry={() => void explanationReq.reload()} />
          ) : !explanation || explanation.top_contributing_indicators.length === 0 ? (
            <EmptyState title="No explanation factors" detail="No indicators were returned for this selection." />
          ) : (
            <div className="cc-chart-box">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={zChartData} layout="vertical" margin={{ top: 4, right: 20, left: 10, bottom: 4 }}>
                  <CartesianGrid stroke="rgba(229, 184, 105, 0.1)" strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={{ stroke: 'rgba(229, 184, 105, 0.16)' }} tickLine={false} />
                  <YAxis type="category" dataKey="feature" width={155} tick={{ fill: '#d6cfc2', fontSize: 9.5, fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                  <ReferenceLine x={0} stroke="rgba(229, 184, 105, 0.35)" />
                  <RechartsTooltip contentStyle={CHART_TOOLTIP_STYLE} cursor={{ fill: 'rgba(229, 184, 105, 0.06)' }} />
                  <Bar dataKey="z_score" radius={[2, 2, 2, 2]} maxBarSize={18}>
                    {zChartData.map((entry) => (
                      <Cell
                        key={entry.feature}
                        fill={
                          entry.signal === 'ELEVATED'
                            ? '#f87171'
                            : entry.signal === 'FAVORABLE'
                              ? '#4ade80'
                              : '#a8a29e'
                        }
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Card>
      </div>

      {/* Explanation Detail Table */}
      <Card className="cc-panel">
        <div className="cc-panel-head">
          <div>
            <h2>Supplier-Specific Explanation Detail</h2>
            <p>Actual feature values for {selectedSupplierId} ({featurePeriod}) compared against training-split means.</p>
          </div>
          {explanation && <Badge>{explanation.method}</Badge>}
        </div>
        {explanationReq.loading ? (
          <LoadingState label="Loading explanation details" />
        ) : explanationReq.error ? (
          <ErrorState message={explanationReq.error.message} onRetry={() => void explanationReq.reload()} />
        ) : !explanation ? (
          <EmptyState />
        ) : (
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>Indicator</th>
                  <th>Actual</th>
                  <th>Train Mean</th>
                  <th>Z-Score</th>
                  <th>Global Imp.</th>
                  <th>Signal</th>
                  <th>Observation (Non-Causal)</th>
                </tr>
              </thead>
              <tbody>
                {explanation.top_contributing_indicators.map((item) => (
                  <tr key={item.feature}>
                    <td className="cc-primary-cell">{item.feature}</td>
                    <td className="cc-mono-cell">{item.actual_value.toFixed(2)}</td>
                    <td className="cc-mono-cell">{item.training_mean.toFixed(2)}</td>
                    <td className="cc-mono-cell">{item.z_score >= 0 ? `+${item.z_score.toFixed(3)}` : item.z_score.toFixed(3)}</td>
                    <td className="cc-mono-cell">{item.global_importance.toFixed(5)}</td>
                    <td>
                      <Badge tone={riskTone(item.relative_signal)}>{item.relative_signal}</Badge>
                    </td>
                    <td className="ri-note-cell">{item.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Section D: Model Intelligence */}
      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Model Evaluation Metrics (Synthetic Only)</h2>
              <p>Validation comparison and final untouched test evaluation for the selected model.</p>
            </div>
            <BrainCircuit size={15} style={{ color: '#8496a8' }} />
          </div>
          {metadataReq.loading ? (
            <LoadingState label="Loading model metadata" />
          ) : metadataReq.error ? (
            <ErrorState message={metadataReq.error.message} onRetry={() => void metadataReq.reload()} />
          ) : !metadata ? (
            <EmptyState />
          ) : (
            <>
              <div className="cc-stat-list">
                <div className="cc-stat-row">
                  <span>Selected model / version</span>
                  <strong>{metadata.selected_model} · {metadata.model_version}</strong>
                </div>
                <div className="cc-stat-row">
                  <span>Features / Target</span>
                  <strong>{metadata.feature_count} features · {metadata.target_column}</strong>
                </div>
                <div className="cc-stat-row">
                  <span>Temporal split rows (T / V / Test)</span>
                  <strong>{metadata.splits.train_rows} / {metadata.splits.val_rows} / {metadata.splits.test_rows}</strong>
                </div>
              </div>
              <div className="cc-table-wrap">
                <table className="cc-table">
                  <thead>
                    <tr>
                      <th>Split / Model</th>
                      <th>ROC-AUC</th>
                      <th>PR-AUC</th>
                      <th>Prec.</th>
                      <th>Recall</th>
                      <th>F1</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(metadata.validation_metrics).map(([name, m]) => (
                      <tr key={`val-${name}`}>
                        <td className="cc-primary-cell">Val · {name}</td>
                        <td className="cc-mono-cell">{m.roc_auc.toFixed(3)}</td>
                        <td className="cc-mono-cell">{m.pr_auc.toFixed(3)}</td>
                        <td className="cc-mono-cell">{m.precision.toFixed(3)}</td>
                        <td className="cc-mono-cell">{m.recall.toFixed(3)}</td>
                        <td className="cc-mono-cell">{m.f1_score.toFixed(3)}</td>
                      </tr>
                    ))}
                    <tr>
                      <td className="cc-primary-cell" style={{ color: '#f5d89a' }}>
                        Test · {metadata.selected_model}
                      </td>
                      <td className="cc-mono-cell">{metadata.test_metrics_selected_model.roc_auc.toFixed(3)}</td>
                      <td className="cc-mono-cell">{metadata.test_metrics_selected_model.pr_auc.toFixed(3)}</td>
                      <td className="cc-mono-cell">{metadata.test_metrics_selected_model.precision.toFixed(3)}</td>
                      <td className="cc-mono-cell">{metadata.test_metrics_selected_model.recall.toFixed(3)}</td>
                      <td className="cc-mono-cell">{metadata.test_metrics_selected_model.f1_score.toFixed(3)}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </>
          )}
        </Card>

        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Top Global Feature Importances</h2>
              <p>Validation permutation importance (ROC-AUC drop) for the saved model.</p>
            </div>
            <Badge>TOP 8</Badge>
          </div>
          {metadataReq.loading ? (
            <LoadingState label="Loading feature importances" />
          ) : metadataReq.error ? (
            <ErrorState message={metadataReq.error.message} onRetry={() => void metadataReq.reload()} />
          ) : !metadata ? (
            <EmptyState />
          ) : (
            <div className="cc-stat-list">
              {metadata.feature_importances.slice(0, 8).map((fi) => {
                const maxImp = Math.max(0.001, metadata.feature_importances[0]?.importance_mean ?? 0.001)
                const pct = Math.max(0, Math.min(100, (fi.importance_mean / maxImp) * 100))
                return (
                  <div className="ri-imp-row" key={fi.feature}>
                    <span className="cc-primary-cell">{fi.feature}</span>
                    <div className="cc-bar-track">
                      <div className="cc-bar-fill" style={{ width: `${pct}%` }} />
                    </div>
                    <strong className="cc-mono-cell">{fi.importance_mean.toFixed(4)}</strong>
                  </div>
                )
              })}
            </div>
          )}
        </Card>
      </div>

      {/* Persisted PDF Report Metadata History (No binaries stored) */}
      <Card className="cc-panel">
        <div className="cc-panel-head">
          <div>
            <h2>PDF Report Generation History (Metadata Only)</h2>
            <p>Shared local SQLite audit log — PDF binaries are not stored and records are not user-isolated (no auth yet).</p>
          </div>
          <Button className="button-quiet" onClick={() => void reportHistoryReq.reload()}>
            <RefreshCw size={12} /> Refresh
          </Button>
        </div>
        {reportHistoryReq.loading ? (
          <LoadingState label="Loading report metadata history" />
        ) : reportHistoryReq.error ? (
          <ErrorState message={reportHistoryReq.error.message} onRetry={() => void reportHistoryReq.reload()} />
        ) : (reportHistoryReq.data?.data.items.length ?? 0) === 0 ? (
          <EmptyState title="No reports generated yet" detail="Click Generate PDF Report above to create and log metadata." />
        ) : (
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>Supplier</th>
                  <th>Period</th>
                  <th>Sim Included</th>
                  <th>Filename (Not Stored)</th>
                  <th>Generated (UTC)</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {reportHistoryReq.data!.data.items.map((r) => (
                  <tr key={r.id}>
                    <td className="cc-primary-cell">{r.supplier_id}</td>
                    <td className="cc-mono-cell">{r.feature_period}</td>
                    <td><Badge tone={r.include_simulation ? 'amber' : 'neutral'}>{r.include_simulation ? 'YES' : 'NO'}</Badge></td>
                    <td className="cc-mono-cell">{r.filename}</td>
                    <td className="cc-mono-cell">{r.created_at.slice(0, 19).replace('T', ' ')}</td>
                    <td>
                      <Button
                        onClick={async () => {
                          if (!window.confirm(`Delete report metadata for ${r.supplier_id} (${r.feature_period})?`)) return
                          await endpoints.reports.deleteHistory(r.id)
                          void reportHistoryReq.reload()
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
