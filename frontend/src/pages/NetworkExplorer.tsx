import { useEffect, useMemo, useRef, useState } from 'react'
import cytoscape from 'cytoscape'
import type { Core, ElementDefinition } from 'cytoscape'
import {
  Maximize2,
  Minimize2,
  RefreshCw,
  RotateCcw,
  Search,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState } from '../components/ui/Primitives'
import { useTheme } from '../context/ThemeContext'
import { useApi } from '../hooks/useApi'
import { ApiError, endpoints } from '../services/api'
import type {
  DownstreamImpact,
  GraphEdge,
  GraphNode,
  NetworkGraphData,
  NetworkSummary,
  SupplierDependencies,
} from '../types/intelligence'

type EntityFilter = 'all' | 'supplier' | 'manufacturer' | 'product'
type TierFilter = 'all' | '1' | '2' | '3'

function layerIndex(node: GraphNode): number {
  if (node.entity_type === 'supplier') {
    if (node.tier === 3) return 0
    if (node.tier === 2) return 1
    return 2
  }
  if (node.entity_type === 'manufacturer') return 3
  return 4
}

function buildCytoscapeElements(nodes: GraphNode[], edges: GraphEdge[]): ElementDefinition[] {
  const layers: GraphNode[][] = [[], [], [], [], []]
  for (const n of nodes) {
    const bucket = layers[layerIndex(n)]
    if (bucket) bucket.push(n)
  }
  for (const layer of layers) {
    layer.sort((a, b) => {
      const ra = a.region_code ?? ''
      const rb = b.region_code ?? ''
      if (ra !== rb) return ra.localeCompare(rb)
      return a.id.localeCompare(b.id)
    })
  }

  const colSpacing = 320
  const subColGap = 104
  const maxRowsPerSubCol = 15
  const subColCountFor = (len: number) => (len > 30 ? 3 : len > maxRowsPerSubCol ? 2 : 1)
  const maxRows = Math.max(1, ...layers.map((l) => Math.ceil(l.length / subColCountFor(l.length))))
  const totalHeight = Math.max(680, maxRows * 48)

  const cyNodes: ElementDefinition[] = []
  let currentX = 0
  layers.forEach((layer) => {
    const subColCount = subColCountFor(layer.length)
    const rowsPerCol = Math.ceil(layer.length / subColCount)
    const stepY = rowsPerCol > 1 ? totalHeight / (rowsPerCol - 1) : 0
    const startY = rowsPerCol > 1 ? 0 : totalHeight / 2

    layer.forEach((node, idx) => {
      const subCol = Math.floor(idx / rowsPerCol)
      const row = idx % rowsPerCol
      cyNodes.push({
        data: {
          id: node.id,
          label: node.id,
          entityType: node.entity_type,
          tier: node.tier ?? 0,
          role:
            node.entity_type === 'supplier'
              ? `t${node.tier ?? 1}`
              : node.entity_type,
          name: node.name,
        },
        position: {
          x: currentX + subCol * subColGap,
          y: startY + row * stepY + (subCol % 2 === 1 ? 16 : 0),
        },
      })
    })
    currentX += colSpacing + (subColCount - 1) * subColGap
  })

  const nodeIdSet = new Set(nodes.map((n) => n.id))
  const cyEdges: ElementDefinition[] = edges
    .filter((e) => nodeIdSet.has(e.source) && nodeIdSet.has(e.target))
    .map((e) => ({
      data: {
        id: e.id,
        source: e.source,
        target: e.target,
        componentId: e.component_id,
        relationshipType: e.relationship_type,
        singleSource: e.is_single_source ? 'yes' : 'no',
      },
    }))

  return [...cyNodes, ...cyEdges]
}

export function NetworkExplorer() {
  const { theme } = useTheme()
  const isLight = theme === 'light'
  const graphReq = useApi(() => endpoints.network.graph<NetworkGraphData>(), [])
  const summaryReq = useApi(() => endpoints.network.summary<NetworkSummary>(), [])

  const containerRef = useRef<HTMLDivElement | null>(null)
  const cyRef = useRef<Core | null>(null)

  const [search, setSearch] = useState('')
  const [isFullPage, setIsFullPage] = useState(false)

  // Resize and fit Cytoscape whenever full-page mode toggles; support Escape to exit
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isFullPage) setIsFullPage(false)
    }
    window.addEventListener('keydown', onKey)
    const timer = window.setTimeout(() => {
      cyRef.current?.resize()
      cyRef.current?.fit(undefined, 28)
    }, 60)
    return () => {
      window.removeEventListener('keydown', onKey)
      window.clearTimeout(timer)
    }
  }, [isFullPage])
  const [entityFilter, setEntityFilter] = useState<EntityFilter>('all')
  const [tierFilter, setTierFilter] = useState<TierFilter>('all')
  const [selectedId, setSelectedId] = useState<string | null>(null)

  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState<string | null>(null)
  const [deps, setDeps] = useState<SupplierDependencies | null>(null)
  const [impact, setImpact] = useState<DownstreamImpact | null>(null)

  const graphData = graphReq.data?.data ?? null
  const summary = summaryReq.data?.data ?? null

  const nodeMap = useMemo(() => {
    const map = new Map<string, GraphNode>()
    if (graphData) {
      for (const n of graphData.nodes) map.set(n.id, n)
    }
    return map
  }, [graphData])

  const filteredIds = useMemo(() => {
    if (!graphData) return new Set<string>()
    const q = search.trim().toLowerCase()
    const matches = new Set<string>()
    for (const n of graphData.nodes) {
      if (entityFilter !== 'all' && n.entity_type !== entityFilter) continue
      if (tierFilter !== 'all') {
        if (n.entity_type !== 'supplier' || String(n.tier) !== tierFilter) continue
      }
      if (q && !n.id.toLowerCase().includes(q) && !n.name.toLowerCase().includes(q)) continue
      matches.add(n.id)
    }
    return matches
  }, [graphData, search, entityFilter, tierFilter])

  const selectedNode = selectedId ? nodeMap.get(selectedId) ?? null : null

  // Incident edges for non-supplier nodes (manufacturers & products)
  const localIncidentEdges = useMemo(() => {
    if (!graphData || !selectedNode || selectedNode.entity_type === 'supplier') {
      return { incoming: [] as GraphEdge[], outgoing: [] as GraphEdge[] }
    }
    return {
      incoming: graphData.edges.filter((e) => e.target === selectedNode.id),
      outgoing: graphData.edges.filter((e) => e.source === selectedNode.id),
    }
  }, [graphData, selectedNode])

  // Initialize Cytoscape graph once data is available
  useEffect(() => {
    if (!containerRef.current || !graphData) return

    const elements = buildCytoscapeElements(graphData.nodes, graphData.edges)
    const cy = cytoscape({
      container: containerRef.current,
      elements,
      layout: { name: 'preset', fit: true, padding: 24 },
      minZoom: 0.35,
      maxZoom: 3.5,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: 'node',
          style: {
            label: 'data(label)',
            'font-family': 'JetBrains Mono, monospace',
            'font-size': '12px',
            'font-weight': 700,
            color: isLight ? '#0f172a' : '#faf8f3',
            'text-valign': 'center',
            'text-halign': 'center',
            width: 78,
            height: 30,
            shape: 'round-rectangle',
            'background-color': isLight ? '#f1f5f9' : '#1e293b',
            'border-width': 1.8,
            'border-color': isLight ? '#64748b' : '#94a3b8',
            'z-index': 5,
          },
        },
        {
          selector: 'node[role = "t3"]',
          style: isLight
            ? { 'background-color': '#e0f2fe', 'border-color': '#0284c7', color: '#0c4a6e' }
            : { 'background-color': '#1c1917', 'border-color': '#94a3b8', color: '#f5f5f4' },
        },
        {
          selector: 'node[role = "t2"]',
          style: isLight
            ? { 'background-color': '#dbeafe', 'border-color': '#2563eb', color: '#1e3a8a' }
            : { 'background-color': '#272017', 'border-color': '#c9a96e', color: '#fef3c7' },
        },
        {
          selector: 'node[role = "t1"]',
          style: isLight
            ? { 'background-color': '#d1fae5', 'border-color': '#059669', color: '#064e3b' }
            : { 'background-color': '#0b291a', 'border-color': '#4ade80', color: '#ecfdf5' },
        },
        {
          selector: 'node[role = "manufacturer"]',
          style: {
            shape: 'rectangle',
            width: 84,
            height: 34,
            'background-color': isLight ? '#fef3c7' : '#78350f',
            'border-color': isLight ? '#d97706' : '#e5b869',
            'border-width': 2.2,
            color: isLight ? '#78350f' : '#fef3c7',
          },
        },
        {
          selector: 'node[role = "product"]',
          style: {
            shape: 'diamond',
            width: 88,
            height: 50,
            'background-color': isLight ? '#ede9fe' : '#312e81',
            'border-color': isLight ? '#7c3aed' : '#a5b4fc',
            'border-width': 2.2,
            color: isLight ? '#4c1d95' : '#eef2ff',
          },
        },
        {
          selector: 'edge',
          style: {
            width: isLight ? 1.1 : 0.9,
            'line-color': isLight ? '#64748b' : '#94a3b8',
            'target-arrow-color': isLight ? '#64748b' : '#94a3b8',
            'target-arrow-shape': 'triangle',
            'arrow-scale': 0.72,
            'curve-style': 'bezier',
            opacity: isLight ? 0.34 : 0.24,
            'z-index': 1,
          },
        },
        {
          selector: 'edge[singleSource = "yes"]',
          style: {
            'line-color': isLight ? '#0284c7' : '#e5b869',
            'target-arrow-color': isLight ? '#0284c7' : '#e5b869',
            width: isLight ? 1.55 : 1.25,
            opacity: isLight ? 0.62 : 0.48,
          },
        },
        {
          selector: '.dimmed',
          style: { opacity: 0.14 },
        },
        {
          selector: '.highlighted',
          style: { opacity: 1, 'border-width': 2.4, 'z-index': 10 },
        },
        {
          selector: 'edge.highlighted',
          style: {
            width: 2.2,
            'line-color': isLight ? '#0284c7' : '#f5d89a',
            'target-arrow-color': isLight ? '#0284c7' : '#f5d89a',
            opacity: 1,
          },
        },
        {
          selector: 'node:selected',
          style: {
            'border-width': 2.8,
            'border-color': isLight ? '#0f172a' : '#edf2f7',
            'z-index': 20,
          },
        },
      ],
    })

    cy.on('tap', 'node', (evt) => {
      setSelectedId(evt.target.id())
    })
    cy.on('tap', (evt) => {
      if (evt.target === cy) setSelectedId(null)
    })

    cyRef.current = cy
    return () => {
      cy.destroy()
      cyRef.current = null
    }
  }, [graphData, isLight])

  // Apply search/filter & selection highlighting
  useEffect(() => {
    const cy = cyRef.current
    if (!cy || !graphData) return

    cy.elements().removeClass('dimmed highlighted')
    const hasFilter =
      search.trim() !== '' || entityFilter !== 'all' || tierFilter !== 'all'

    if (selectedId) {
      const target = cy.getElementById(selectedId)
      if (target.nonempty()) {
        const neighborhood = target.closedNeighborhood()
        cy.elements().addClass('dimmed')
        neighborhood.removeClass('dimmed').addClass('highlighted')
        return
      }
    }

    if (hasFilter) {
      cy.elements().addClass('dimmed')
      cy.nodes().forEach((n) => {
        if (filteredIds.has(n.id())) {
          n.removeClass('dimmed').addClass('highlighted')
          n.connectedEdges().forEach((e) => {
            if (filteredIds.has(e.source().id()) && filteredIds.has(e.target().id())) {
              e.removeClass('dimmed').addClass('highlighted')
            }
          })
        }
      })
    }
  }, [graphData, filteredIds, selectedId, search, entityFilter, tierFilter])

  // Load live supplier dependencies & impact when a supplier node is selected
  useEffect(() => {
    if (!selectedNode || selectedNode.entity_type !== 'supplier') {
      setDeps(null)
      setImpact(null)
      setDetailError(null)
      setDetailLoading(false)
      return
    }
    let cancelled = false
    setDetailLoading(true)
    setDetailError(null)
    Promise.all([
      endpoints.network.dependencies<SupplierDependencies>(selectedNode.id),
      endpoints.network.impact<DownstreamImpact>(selectedNode.id),
    ])
      .then(([depsRes, impRes]) => {
        if (cancelled) return
        setDeps(depsRes.data)
        setImpact(impRes.data)
        setDetailLoading(false)
      })
      .catch((err) => {
        if (cancelled) return
        setDetailError(err instanceof ApiError ? err.message : 'Unable to load supplier details.')
        setDetailLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [selectedNode])

  const handleReset = () => {
    setSearch('')
    setEntityFilter('all')
    setTierFilter('all')
    setSelectedId(null)
    cyRef.current?.fit(undefined, 36)
  }

  const handleReload = () => {
    void graphReq.reload()
    void summaryReq.reload()
  }

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 02
        <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>
      </div>

      <div className="page-heading">
        <div>
          <h1>Network Explorer</h1>
          <p>Interactive multi-tier directed supply-chain graph preserving parallel component and BOM relationships.</p>
        </div>
        <Button className="button-quiet" onClick={handleReload} disabled={graphReq.loading}>
          <RefreshCw size={13} className={graphReq.loading ? 'spin' : ''} />
          Refresh graph
        </Button>
      </div>

      {/* Network Intelligence Strip */}
      {summary && (
        <div className="ne-strip">
          <div><span>NODES</span><strong>{summary.node_count}</strong></div>
          <div><span>EDGES</span><strong>{summary.edge_count}</strong></div>
          <div><span>SUPPLIERS</span><strong>{summary.entity_counts.supplier}</strong></div>
          <div><span>PLANTS</span><strong>{summary.entity_counts.manufacturer}</strong></div>
          <div><span>PRODUCTS</span><strong>{summary.entity_counts.product}</strong></div>
          <div><span>SINGLE-SOURCE</span><strong className="cc-text-amber">{summary.single_source_edge_count} ({summary.single_source_edge_pct.toFixed(1)}%)</strong></div>
          <div><span>PARALLEL PAIRS</span><strong>{summary.parallel_edge_pairs}</strong></div>
          <div><span>TOPOLOGY</span><strong style={{ color: 'var(--accent-bright)' }}>{summary.is_dag ? 'DAG' : 'CYCLIC'}</strong></div>
        </div>
      )}

      {/* Controls Bar */}
      <Card className="ne-controls">
        <div className="ne-search">
          <Search size={14} />
          <input
            type="text"
            placeholder="Search supplier ID or entity name (e.g. SUP-095)"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          className="ne-select"
          value={entityFilter}
          aria-label="Filter by entity type"
          onChange={(e) => setEntityFilter(e.target.value as EntityFilter)}
        >
          <option value="all">All entity types</option>
          <option value="supplier">Suppliers only</option>
          <option value="manufacturer">Manufacturers only</option>
          <option value="product">Products only</option>
        </select>
        <select
          className="ne-select"
          value={tierFilter}
          aria-label="Filter by supplier tier"
          onChange={(e) => {
            const val = e.target.value as TierFilter
            setTierFilter(val)
            if (val !== 'all') setEntityFilter('supplier')
          }}
        >
          <option value="all">All tiers</option>
          <option value="1">Tier 1 suppliers</option>
          <option value="2">Tier 2 suppliers</option>
          <option value="3">Tier 3 suppliers</option>
        </select>
        <div className="ne-tool-btns">
          <Button onClick={() => cyRef.current?.zoom((cyRef.current?.zoom() ?? 1) * 1.2)} title="Zoom in">
            <ZoomIn size={13} />
          </Button>
          <Button onClick={() => cyRef.current?.zoom((cyRef.current?.zoom() ?? 1) * 0.8)} title="Zoom out">
            <ZoomOut size={13} />
          </Button>
          <Button onClick={() => cyRef.current?.fit(undefined, 28)} title="Fit to screen">
            <Maximize2 size={13} />
          </Button>
          <Button onClick={() => setIsFullPage((v) => !v)} title="Toggle full-page graph view">
            {isFullPage ? <Minimize2 size={13} /> : <Maximize2 size={13} />}
            {isFullPage ? ' Exit' : ' Full Page'}
          </Button>
          <Button onClick={handleReset} title="Reset filters and view">
            <RotateCcw size={13} /> Reset
          </Button>
        </div>
      </Card>

      {/* Main Graph + Inspector Workspace */}
      <div className="ne-workspace">
        <Card className={`ne-canvas-card ${isFullPage ? 'ne-canvas-fullpage' : ''}`}>
          {isFullPage && (
            <div className="ne-fullpage-bar">
              <span>Supply Topology · Full Page View (Press Esc to exit)</span>
              <div style={{ display: 'flex', gap: '6px' }}>
                <Button onClick={() => cyRef.current?.zoom((cyRef.current?.zoom() ?? 1) * 1.2)} title="Zoom in">
                  <ZoomIn size={13} />
                </Button>
                <Button onClick={() => cyRef.current?.zoom((cyRef.current?.zoom() ?? 1) * 0.8)} title="Zoom out">
                  <ZoomOut size={13} />
                </Button>
                <Button onClick={() => cyRef.current?.fit(undefined, 28)} title="Fit to screen">
                  Fit
                </Button>
                <Button onClick={() => setIsFullPage(false)}>
                  <Minimize2 size={13} /> Exit Full Page
                </Button>
              </div>
            </div>
          )}
          {graphReq.loading ? (
            <LoadingState label="Loading supply-chain MultiDiGraph" />
          ) : graphReq.error ? (
            <ErrorState message={graphReq.error.message} onRetry={() => void graphReq.reload()} />
          ) : !graphData || graphData.nodes.length === 0 ? (
            <EmptyState title="No graph data" detail="The network graph endpoint returned no nodes." />
          ) : (
            <>
              <div className="ne-canvas" ref={containerRef} />
              <div className="ne-legend">
                <span><i style={{ background: isLight ? '#0284c7' : '#94a3b8' }} /> Tier 3</span>
                <span><i style={{ background: isLight ? '#2563eb' : '#c9a96e' }} /> Tier 2</span>
                <span><i style={{ background: isLight ? '#059669' : '#4ade80' }} /> Tier 1</span>
                <span><i style={{ background: isLight ? '#d97706' : '#e5b869' }} /> Manufacturer</span>
                <span><i style={{ background: isLight ? '#7c3aed' : '#a5b4fc' }} /> Product</span>
                <span className="ne-legend-edge"><b style={{ background: isLight ? '#0284c7' : '#e5b869' }} /> Single-source edge</span>
              </div>
            </>
          )}
        </Card>

        <Card className="ne-inspector">
          <div className="cc-panel-head">
            <div>
              <h2>Node Inspector</h2>
              <p>Select any node in the graph to inspect dependencies and reach.</p>
            </div>
          </div>

          {!selectedNode ? (
            <EmptyState
              title="No node selected"
              detail="Click a supplier, manufacturer, or product node to view its upstream and downstream links."
            />
          ) : (
            <div className="ne-detail-body">
              <div className="ne-detail-header">
                <div>
                  <div className="ne-detail-id">{selectedNode.id}</div>
                  <div className="ne-detail-name">{selectedNode.name}</div>
                </div>
                <Badge tone={selectedNode.entity_type === 'supplier' ? 'green' : selectedNode.entity_type === 'manufacturer' ? 'amber' : 'neutral'}>
                  {selectedNode.entity_type.toUpperCase()}
                  {selectedNode.tier ? ` T${selectedNode.tier}` : ''}
                </Badge>
              </div>

              <div className="cc-stat-list">
                {selectedNode.location_id && (
                  <div className="cc-stat-row">
                    <span>Location / Region</span>
                    <strong>{selectedNode.location_id} ({selectedNode.region_code ?? '—'})</strong>
                  </div>
                )}
                {selectedNode.specialty_category && (
                  <div className="cc-stat-row">
                    <span>Specialty</span>
                    <strong>{selectedNode.specialty_category}</strong>
                  </div>
                )}
                {selectedNode.company_size_band && (
                  <div className="cc-stat-row">
                    <span>Size / Critical tier</span>
                    <strong>{selectedNode.company_size_band} · {selectedNode.is_critical_tier ? 'Yes' : 'No'}</strong>
                  </div>
                )}
                {selectedNode.facility_type && (
                  <div className="cc-stat-row">
                    <span>Facility type</span>
                    <strong>{selectedNode.facility_type}</strong>
                  </div>
                )}
                {selectedNode.product_line && (
                  <div className="cc-stat-row">
                    <span>Product line</span>
                    <strong>{selectedNode.product_line}</strong>
                  </div>
                )}
                {selectedNode.revenue_criticality_weight !== undefined && (
                  <div className="cc-stat-row">
                    <span>Revenue criticality</span>
                    <strong>{selectedNode.revenue_criticality_weight.toFixed(3)}</strong>
                  </div>
                )}
              </div>

              {selectedNode.entity_type === 'supplier' ? (
                detailLoading ? (
                  <LoadingState label="Loading live supplier dependencies" />
                ) : detailError ? (
                  <ErrorState message={detailError} />
                ) : (
                  <>
                    {impact && (
                      <div className="ne-impact-grid">
                        <div><span>REACH</span><strong>{impact.total_downstream_nodes}</strong></div>
                        <div><span>SUP</span><strong>{impact.affected_supplier_count}</strong></div>
                        <div><span>MFG</span><strong>{impact.affected_manufacturer_count}</strong></div>
                        <div><span>PRD</span><strong>{impact.affected_product_count}</strong></div>
                      </div>
                    )}

                    <div className="ne-dep-section">
                      <h3>Upstream Dependencies ({deps?.upstream_count ?? 0})</h3>
                      {deps && deps.upstream.length > 0 ? (
                        <ul>
                          {deps.upstream.slice(0, 8).map((e) => (
                            <li key={e.edge_id}>
                              <button className="ne-link-btn" onClick={() => e.source_id && setSelectedId(e.source_id)}>
                                {e.source_id}
                              </button>
                              <span>{e.component_id} · {e.volume_share_pct ?? '—'}%</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="ne-empty-mini">None (Tier 3 origin node).</p>
                      )}
                    </div>

                    <div className="ne-dep-section">
                      <h3>Downstream Dependencies ({deps?.downstream_count ?? 0})</h3>
                      {deps && deps.downstream.length > 0 ? (
                        <ul>
                          {deps.downstream.slice(0, 8).map((e) => (
                            <li key={e.edge_id}>
                              <button className="ne-link-btn" onClick={() => e.target_id && setSelectedId(e.target_id)}>
                                {e.target_id}
                              </button>
                              <span>{e.component_id}{e.is_single_source ? ' · SS' : ''}</span>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="ne-empty-mini">No downstream edges.</p>
                      )}
                    </div>
                  </>
                )
              ) : (
                <>
                  <div className="ne-dep-section">
                    <h3>Incoming Edges ({localIncidentEdges.incoming.length})</h3>
                    {localIncidentEdges.incoming.length > 0 ? (
                      <ul>
                        {localIncidentEdges.incoming.slice(0, 8).map((e) => (
                          <li key={e.id}>
                            <button className="ne-link-btn" onClick={() => setSelectedId(e.source)}>
                              {e.source}
                            </button>
                            <span>{e.component_id}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="ne-empty-mini">No incoming edges.</p>
                    )}
                  </div>
                  <div className="ne-dep-section">
                    <h3>Outgoing Edges ({localIncidentEdges.outgoing.length})</h3>
                    {localIncidentEdges.outgoing.length > 0 ? (
                      <ul>
                        {localIncidentEdges.outgoing.slice(0, 8).map((e) => (
                          <li key={e.id}>
                            <button className="ne-link-btn" onClick={() => setSelectedId(e.target)}>
                              {e.target}
                            </button>
                            <span>{e.component_id}</span>
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="ne-empty-mini">Final downstream node.</p>
                    )}
                  </div>
                </>
              )}
            </div>
          )}
        </Card>
      </div>
    </section>
  )
}
