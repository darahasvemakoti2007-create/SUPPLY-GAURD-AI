import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo, useState } from 'react'
import { CircleMarker, MapContainer, TileLayer, Tooltip as LeafletTooltip, useMap } from 'react-leaflet'
import type { LatLngBoundsExpression } from 'leaflet'
import { Globe2, Info, Maximize2, RefreshCw, RotateCcw } from 'lucide-react'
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
import { useApi } from '../hooks/useApi'
import { endpoints } from '../services/api'
import type {
  GeographicSummary,
  LocationDetailsResponse,
  RegionConcentrationResponse,
  SupplierLocationsResponse,
} from '../types/intelligence'

const CHART_TOOLTIP_STYLE = {
  backgroundColor: 'rgba(16, 16, 20, 0.96)',
  border: '1px solid rgba(229, 184, 105, 0.28)',
  borderRadius: '8px',
  color: '#faf8f3',
  fontSize: '11px',
  fontFamily: 'JetBrains Mono, monospace',
}

function riskColor(level: string): string {
  const norm = level.toUpperCase()
  if (norm === 'HIGH') return '#f87171'
  if (norm === 'MEDIUM') return '#e5b869'
  return '#4ade80'
}

function riskTone(level: string): 'red' | 'amber' | 'green' {
  const norm = level.toUpperCase()
  if (norm === 'HIGH') return 'red'
  if (norm === 'MEDIUM') return 'amber'
  return 'green'
}

function formatSpendK(val: number): string {
  if (val >= 1000) return `$${(val / 1000).toFixed(2)}M`
  return `$${val.toFixed(1)}k`
}

interface HubMarker {
  location_id: string
  hub_name: string
  region_code: string
  country_code: string
  latitude: number
  longitude: number
  composite_location_risk_index: number
  location_risk_level: string
  supplier_count: number
}

function FitBoundsController({
  bounds,
  fitTrigger,
}: {
  bounds: LatLngBoundsExpression | null
  fitTrigger: number
}) {
  const map = useMap()
  useEffect(() => {
    if (bounds) {
      map.fitBounds(bounds, { padding: [32, 32], maxZoom: 6 })
    }
  }, [map, bounds, fitTrigger])
  return null
}

export function GeographicIntelligence() {
  const [regionFilter, setRegionFilter] = useState('')
  const [tierFilter, setTierFilter] = useState('')
  const [riskLevelFilter, setRiskLevelFilter] = useState('')
  const [minRiskIndex, setMinRiskIndex] = useState(0)
  const [selectedLocationId, setSelectedLocationId] = useState<string | null>(null)
  const [fitTrigger, setFitTrigger] = useState(0)
  const [mapStyle, setMapStyle] = useState<'satellite' | 'street' | 'terrain'>('satellite')

  const summaryReq = useApi(() => endpoints.geographic.summary<GeographicSummary>(), [])
  const regionsReq = useApi(() => endpoints.geographic.regions<RegionConcentrationResponse>(), [])
  const locationsReq = useApi(
    () =>
      endpoints.geographic.locations<SupplierLocationsResponse>({
        region: regionFilter || undefined,
        tier: tierFilter ? Number(tierFilter) : undefined,
        risk_level: riskLevelFilter || undefined,
        min_risk_index: minRiskIndex > 0 ? minRiskIndex : undefined,
      }),
    [regionFilter, tierFilter, riskLevelFilter, minRiskIndex],
  )
  const detailReq = useApi(
    () =>
      selectedLocationId
        ? endpoints.geographic.location<LocationDetailsResponse>(selectedLocationId)
        : Promise.resolve(null),
    [selectedLocationId],
  )

  const summary = summaryReq.data?.data ?? null
  const regionsData = regionsReq.data?.data ?? null
  const locationsData = locationsReq.data?.data ?? null
  const selectedDetail = detailReq.data?.data ?? null

  // Group filtered suppliers by unique hub location_id (only valid coordinates)
  const hubMarkers: HubMarker[] = useMemo(() => {
    if (!locationsData) return []
    const map = new Map<string, HubMarker>()
    for (const s of locationsData.suppliers) {
      if (
        !s.coordinates_valid ||
        s.latitude === null ||
        s.longitude === null ||
        !Number.isFinite(s.latitude) ||
        !Number.isFinite(s.longitude)
      ) {
        continue
      }
      const existing = map.get(s.location_id)
      if (existing) {
        existing.supplier_count += 1
      } else {
        map.set(s.location_id, {
          location_id: s.location_id,
          hub_name: s.hub_name,
          region_code: s.region_code,
          country_code: s.country_code,
          latitude: s.latitude,
          longitude: s.longitude,
          composite_location_risk_index: s.composite_location_risk_index,
          location_risk_level: s.location_risk_level,
          supplier_count: 1,
        })
      }
    }
    return Array.from(map.values())
  }, [locationsData])

  const mapBounds: LatLngBoundsExpression | null = useMemo(() => {
    if (hubMarkers.length === 0) return null
    return hubMarkers.map((h) => [h.latitude, h.longitude] as [number, number])
  }, [hubMarkers])

  const regionChartData = useMemo(() => {
    if (!regionsData) return []
    return regionsData.regions.map((r) => ({
      region: r.region_code,
      suppliers: r.supplier_count,
      riskLevel: r.region_risk_level,
    }))
  }, [regionsData])

  const resetFilters = () => {
    setRegionFilter('')
    setTierFilter('')
    setRiskLevelFilter('')
    setMinRiskIndex(0)
    setFitTrigger((n) => n + 1)
  }

  const refreshAll = () => {
    void summaryReq.reload()
    void regionsReq.reload()
    void locationsReq.reload()
    if (selectedLocationId) void detailReq.reload()
  }

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 06
        <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Geographic Intelligence</h1>
          <p>Global supply-chain hub footprint, regional supplier concentration, and baseline geopolitical / natural-disaster exposure.</p>
        </div>
        <Button className="button-quiet" onClick={refreshAll}>
          <RefreshCw size={13} className={locationsReq.loading ? 'spin' : ''} />
          Refresh map
        </Button>
      </div>

      {/* KPI Strip */}
      {summary && (
        <div className="ne-strip ri-strip">
          <div><span>ACTIVE HUBS</span><strong>{summary.active_locations} / {summary.total_locations}</strong></div>
          <div><span>MATCHED SUPPLIERS</span><strong>{locationsData?.count ?? summary.total_suppliers}</strong></div>
          <div><span>HIGH-RISK HUB SUPS</span><strong className="cc-text-amber">{summary.high_risk_location_suppliers}</strong></div>
          <div><span>TOP REGION</span><strong>{summary.top_region_by_supplier_count ?? '—'} ({summary.top_region_share_pct.toFixed(1)}%)</strong></div>
          <div><span>CONCENTRATION (HHI)</span><strong>{summary.regional_concentration_hhi.toFixed(1)}</strong></div>
          <div><span>INVALID COORDS</span><strong>{summary.invalid_coordinate_locations}</strong></div>
        </div>
      )}

      {/* Filters Bar */}
      <Card className="ne-controls">
        <select
          className="ne-select"
          aria-label="Filter by region"
          value={regionFilter}
          onChange={(e) => setRegionFilter(e.target.value)}
        >
          <option value="">All regions</option>
          {(regionsData?.regions ?? []).map((r) => (
            <option key={r.region_code} value={r.region_code}>{r.region_code}</option>
          ))}
        </select>

        <select
          className="ne-select"
          aria-label="Filter by supplier tier"
          value={tierFilter}
          onChange={(e) => setTierFilter(e.target.value)}
        >
          <option value="">All tiers</option>
          <option value="1">Tier 1</option>
          <option value="2">Tier 2</option>
          <option value="3">Tier 3</option>
        </select>

        <select
          className="ne-select"
          aria-label="Filter by risk level"
          value={riskLevelFilter}
          onChange={(e) => setRiskLevelFilter(e.target.value)}
        >
          <option value="">All risk levels</option>
          <option value="HIGH">HIGH</option>
          <option value="MEDIUM">MEDIUM</option>
          <option value="LOW">LOW</option>
        </select>

        <div className="geo-minrisk">
          <label htmlFor="geo-min-risk">Min Risk: <strong>{minRiskIndex}</strong></label>
          <input
            id="geo-min-risk"
            type="range"
            min={0}
            max={80}
            step={5}
            value={minRiskIndex}
            onChange={(e) => setMinRiskIndex(Number(e.target.value))}
          />
        </div>

        <div className="ne-tool-btns">
          <Button
            className={mapStyle === 'satellite' ? 'btn-primary' : ''}
            onClick={() => setMapStyle('satellite')}
            title="Realistic satellite imagery"
          >
            Satellite
          </Button>
          <Button
            className={mapStyle === 'street' ? 'btn-primary' : ''}
            onClick={() => setMapStyle('street')}
            title="OpenStreetMap street view"
          >
            Street
          </Button>
          <Button
            className={mapStyle === 'terrain' ? 'btn-primary' : ''}
            onClick={() => setMapStyle('terrain')}
            title="Topographic terrain view"
          >
            Terrain
          </Button>
          <Button onClick={() => setFitTrigger((n) => n + 1)} title="Fit map to markers">
            <Maximize2 size={13} /> Fit
          </Button>
          <Button onClick={resetFilters} title="Reset filters">
            <RotateCcw size={13} /> Reset
          </Button>
        </div>
      </Card>

      {/* Main Map + Location Inspector */}
      <div className="ne-workspace">
        <Card className="ne-canvas-card">
          {locationsReq.loading ? (
            <LoadingState label="Loading validated hub coordinates" />
          ) : locationsReq.error ? (
            <ErrorState message={locationsReq.error.message} onRetry={() => void locationsReq.reload()} />
          ) : hubMarkers.length === 0 ? (
            <EmptyState
              title="No matching hubs"
              detail="No locations with valid coordinates match the active filters."
            />
          ) : (
            <>
              <div className="geo-map-wrap">
                <MapContainer
                  center={[22, 20]}
                  zoom={2}
                  minZoom={2}
                  maxZoom={10}
                  scrollWheelZoom
                  style={{ height: '100%', width: '100%', background: '#090d13' }}
                >
                  {mapStyle === 'satellite' && (
                    <>
                      <TileLayer
                        attribution='Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics'
                        url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
                      />
                      <TileLayer
                        url="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}"
                        opacity={0.78}
                      />
                    </>
                  )}
                  {mapStyle === 'street' && (
                    <TileLayer
                      attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                      url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
                    />
                  )}
                  {mapStyle === 'terrain' && (
                    <TileLayer
                      attribution='Tiles &copy; Esri &mdash; Esri, DeLorme, NAVTEQ, TomTom, USGS'
                      url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{z}/{y}/{x}"
                    />
                  )}
                  <FitBoundsController bounds={mapBounds} fitTrigger={fitTrigger} />
                  {hubMarkers.map((hub) => {
                    const color = riskColor(hub.location_risk_level)
                    const isSelected = selectedLocationId === hub.location_id
                    const radius = Math.min(18, Math.max(6, 5 + hub.supplier_count * 1.3))
                    return (
                      <CircleMarker
                        key={hub.location_id}
                        center={[hub.latitude, hub.longitude]}
                        radius={radius}
                        pathOptions={{
                          color: isSelected ? '#ffffff' : color,
                          weight: isSelected ? 2.5 : 1.3,
                          fillColor: color,
                          fillOpacity: isSelected ? 0.8 : 0.45,
                        }}
                        eventHandlers={{
                          click: () => setSelectedLocationId(hub.location_id),
                        }}
                      >
                        <LeafletTooltip direction="top" offset={[0, -6]}>
                          <div className="geo-tooltip">
                            <strong>{hub.location_id} · {hub.hub_name}</strong>
                            <div>{hub.region_code} · {hub.supplier_count} supplier(s) · Risk {hub.composite_location_risk_index} ({hub.location_risk_level})</div>
                          </div>
                        </LeafletTooltip>
                      </CircleMarker>
                    )
                  })}
                </MapContainer>
              </div>
              <div className="ne-legend">
                <span><i style={{ background: '#f87171', borderRadius: '50%' }} /> High risk (≥55)</span>
                <span><i style={{ background: '#e5b869', borderRadius: '50%' }} /> Medium risk (35–54.9)</span>
                <span><i style={{ background: '#4ade80', borderRadius: '50%' }} /> Low risk (&lt;35)</span>
                <span>Marker size reflects filtered supplier count at each hub.</span>
              </div>
            </>
          )}
        </Card>

        <Card className="ne-inspector">
          <div className="cc-panel-head">
            <div>
              <h2>Location Inspector</h2>
              <p>Click any hub marker to inspect coordinates, risk indices, and hosted entities.</p>
            </div>
            <Globe2 size={15} style={{ color: '#8496a8' }} />
          </div>

          {!selectedLocationId ? (
            <EmptyState
              title="No hub selected"
              detail="Select a marker on the map to inspect its suppliers, manufacturers, and risk scores."
            />
          ) : detailReq.loading ? (
            <LoadingState label="Loading location details" />
          ) : detailReq.error ? (
            <ErrorState message={detailReq.error.message} onRetry={() => void detailReq.reload()} />
          ) : !selectedDetail ? (
            <EmptyState />
          ) : (
            <div className="ne-detail-body">
              <div className="ne-detail-header">
                <div>
                  <div className="ne-detail-id">{selectedDetail.location_id}</div>
                  <div className="ne-detail-name">{selectedDetail.hub_name}</div>
                </div>
                <Badge tone={riskTone(selectedDetail.location_risk_level)}>
                  {selectedDetail.location_risk_level}
                </Badge>
              </div>

              <div className="cc-stat-list">
                <div className="cc-stat-row"><span>Region / Country</span><strong>{selectedDetail.region_code} ({selectedDetail.country_code})</strong></div>
                <div className="cc-stat-row"><span>Trade corridor</span><strong>{selectedDetail.trade_corridor_group}</strong></div>
                <div className="cc-stat-row">
                  <span>Coordinates</span>
                  <strong>
                    {selectedDetail.coordinates_valid && selectedDetail.latitude !== null && selectedDetail.longitude !== null
                      ? `${selectedDetail.latitude.toFixed(3)}, ${selectedDetail.longitude.toFixed(3)}`
                      : 'Invalid / missing'}
                  </strong>
                </div>
                <div className="cc-stat-row"><span>Composite risk index</span><strong>{selectedDetail.composite_location_risk_index.toFixed(2)}</strong></div>
                <div className="cc-stat-row"><span>Geopolitical risk</span><strong>{selectedDetail.geopolitical_risk_index.toFixed(2)}</strong></div>
                <div className="cc-stat-row"><span>Natural disaster risk</span><strong>{selectedDetail.natural_disaster_risk_index.toFixed(2)}</strong></div>
                <div className="cc-stat-row"><span>Port congestion</span><strong>{selectedDetail.port_congestion_baseline.toFixed(2)}</strong></div>
                <div className="cc-stat-row"><span>Infrastructure score</span><strong>{selectedDetail.infrastructure_quality_score.toFixed(2)}</strong></div>
              </div>

              <div className="ne-dep-section">
                <h3>Hosted Suppliers ({selectedDetail.supplier_count})</h3>
                {selectedDetail.suppliers.length > 0 ? (
                  <ul>
                    {selectedDetail.suppliers.map((s) => (
                      <li key={s.supplier_id}>
                        <span>{s.supplier_id} (T{s.tier})</span>
                        <span>{s.specialty_category}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="ne-empty-mini">No suppliers anchored here.</p>
                )}
              </div>

              <div className="ne-dep-section">
                <h3>Hosted Manufacturers ({selectedDetail.manufacturer_count})</h3>
                {selectedDetail.manufacturers.length > 0 ? (
                  <ul>
                    {selectedDetail.manufacturers.map((m) => (
                      <li key={m.manufacturer_id}>
                        <span>{m.manufacturer_id}</span>
                        <span>{m.facility_type}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="ne-empty-mini">No manufacturers anchored here.</p>
                )}
              </div>
            </div>
          )}
        </Card>
      </div>

      {/* Regional Intelligence & Concentration */}
      <div className="cc-grid-2">
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Supplier Distribution by Region</h2>
              <p>Total synthetic suppliers grouped by macro geographic region.</p>
            </div>
            <Badge>{regionsData?.total_regions ?? 0} REGIONS</Badge>
          </div>
          {regionsReq.loading ? (
            <LoadingState label="Loading regional distribution" />
          ) : regionsReq.error ? (
            <ErrorState message={regionsReq.error.message} onRetry={() => void regionsReq.reload()} />
          ) : regionChartData.length === 0 ? (
            <EmptyState />
          ) : (
            <div className="cc-chart-box">
              <ResponsiveContainer width="100%" height={240}>
                <BarChart data={regionChartData} layout="vertical" margin={{ top: 4, right: 20, left: 26, bottom: 4 }}>
                  <CartesianGrid stroke="rgba(229, 184, 105, 0.1)" strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fill: '#9a9387', fontSize: 10, fontFamily: 'JetBrains Mono' }} axisLine={{ stroke: 'rgba(229, 184, 105, 0.16)' }} tickLine={false} />
                  <YAxis type="category" dataKey="region" width={98} tick={{ fill: '#d6cfc2', fontSize: 9.5, fontFamily: 'JetBrains Mono' }} axisLine={false} tickLine={false} />
                  <RechartsTooltip contentStyle={CHART_TOOLTIP_STYLE} cursor={{ fill: 'rgba(229, 184, 105, 0.06)' }} />
                  <Bar dataKey="suppliers" radius={[0, 4, 4, 0]} maxBarSize={18}>
                    {regionChartData.map((entry) => (
                      <Cell key={entry.region} fill={riskColor(entry.riskLevel)} />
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
              <h2>Regional Concentration & HHI</h2>
              <p>Share, plants, single-source dependencies, spend, and composite regional risk.</p>
            </div>
          </div>
          {regionsReq.loading ? (
            <LoadingState label="Loading regional metrics" />
          ) : regionsReq.error ? (
            <ErrorState message={regionsReq.error.message} onRetry={() => void regionsReq.reload()} />
          ) : !regionsData ? (
            <EmptyState />
          ) : (
            <>
              <div className="cc-table-wrap">
                <table className="cc-table">
                  <thead>
                    <tr>
                      <th>Region</th>
                      <th>SUP (%)</th>
                      <th>MFG</th>
                      <th>SS Edges</th>
                      <th>Spend</th>
                      <th>Risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {regionsData.regions.map((r) => (
                      <tr key={r.region_code}>
                        <td className="cc-primary-cell">{r.region_code}</td>
                        <td className="cc-mono-cell">{r.supplier_count} ({r.supplier_share_pct.toFixed(1)}%)</td>
                        <td className="cc-mono-cell">{r.manufacturer_count}</td>
                        <td className="cc-mono-cell">{r.single_source_edge_count}</td>
                        <td className="cc-mono-cell">{formatSpendK(r.annual_spend_usd_k)}</td>
                        <td><Badge tone={riskTone(r.region_risk_level)}>{r.composite_region_risk_index.toFixed(1)}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="geo-hhi-note">
                <Info size={14} />
                <span>
                  <strong>About HHI ({summary?.regional_concentration_hhi.toFixed(1) ?? '—'}):</strong> The Herfindahl-Hirschman Index sums squared regional supplier share percentages (0–10,000 scale). Higher values indicate greater geographic concentration, but HHI alone is <em>not</em> a complete measure of supply-chain resilience (it ignores substitutability, inventory buffers, and tier depth).
                </span>
              </div>
            </>
          )}
        </Card>
      </div>
    </section>
  )
}
