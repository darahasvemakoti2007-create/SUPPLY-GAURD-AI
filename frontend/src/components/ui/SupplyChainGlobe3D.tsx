import { useEffect, useRef } from 'react'

interface GlobeNode {
  lat: number
  lon: number
  color: string
  size: number
  pulse?: boolean
}

interface GlobeArc {
  from: number
  to: number
  color: string
  speed: number
  offset: number
}

const HUBS: GlobeNode[] = [
  { lat: 37.7, lon: -122.4, color: '#f5d89a', size: 3.4, pulse: true }, // SF
  { lat: 40.7, lon: -74.0, color: '#e5b869', size: 3.2 }, // NY
  { lat: 41.8, lon: -87.6, color: '#c9a96e', size: 2.6 }, // Chicago
  { lat: 29.7, lon: -95.3, color: '#4ade80', size: 2.6 }, // Houston
  { lat: 19.4, lon: -99.1, color: '#e5b869', size: 2.5 }, // Mexico City
  { lat: -23.5, lon: -46.6, color: '#4ade80', size: 2.8 }, // Sao Paulo
  { lat: 51.5, lon: -0.1, color: '#f5d89a', size: 3.3, pulse: true }, // London
  { lat: 50.1, lon: 8.7, color: '#4ade80', size: 3.0 }, // Frankfurt
  { lat: 48.8, lon: 2.3, color: '#c9a96e', size: 2.6 }, // Paris
  { lat: 52.3, lon: 4.9, color: '#e5b869', size: 2.7 }, // Rotterdam
  { lat: 45.5, lon: 9.2, color: '#c9a96e', size: 2.4 }, // Milan
  { lat: 25.2, lon: 55.3, color: '#f5d89a', size: 3.0, pulse: true }, // Dubai
  { lat: 19.0, lon: 72.8, color: '#4ade80', size: 3.1 }, // Mumbai
  { lat: 13.0, lon: 80.2, color: '#c9a96e', size: 2.6 }, // Chennai
  { lat: 1.3, lon: 103.8, color: '#f5d89a', size: 3.4, pulse: true }, // Singapore
  { lat: 31.2, lon: 121.5, color: '#f87171', size: 3.6, pulse: true }, // Shanghai
  { lat: 22.5, lon: 114.1, color: '#f87171', size: 3.2 }, // Shenzhen
  { lat: 25.0, lon: 121.5, color: '#f5d89a', size: 3.3, pulse: true }, // Taipei
  { lat: 37.5, lon: 127.0, color: '#e5b869', size: 3.1 }, // Seoul
  { lat: 35.6, lon: 139.7, color: '#4ade80', size: 3.2 }, // Tokyo
  { lat: 21.0, lon: 105.8, color: '#4ade80', size: 2.5 }, // Hanoi
  { lat: -33.8, lon: 151.2, color: '#c9a96e', size: 2.6 }, // Sydney
  { lat: -26.2, lon: 28.0, color: '#e5b869', size: 2.4 }, // Johannesburg
  { lat: 30.0, lon: 31.2, color: '#f87171', size: 2.8 }, // Suez/Cairo
]

const ROUTES: GlobeArc[] = [
  { from: 15, to: 17, color: '#f87171', speed: 0.42, offset: 0.0 },
  { from: 15, to: 14, color: '#e5b869', speed: 0.32, offset: 0.3 },
  { from: 17, to: 19, color: '#f5d89a', speed: 0.38, offset: 0.6 },
  { from: 17, to: 0, color: '#e5b869', speed: 0.22, offset: 0.1 },
  { from: 18, to: 0, color: '#c9a96e', speed: 0.24, offset: 0.5 },
  { from: 19, to: 1, color: '#4ade80', speed: 0.19, offset: 0.2 },
  { from: 14, to: 12, color: '#4ade80', speed: 0.35, offset: 0.4 },
  { from: 12, to: 11, color: '#f5d89a', speed: 0.36, offset: 0.8 },
  { from: 11, to: 23, color: '#f87171', speed: 0.4, offset: 0.15 },
  { from: 23, to: 9, color: '#e5b869', speed: 0.3, offset: 0.55 },
  { from: 9, to: 6, color: '#f5d89a', speed: 0.45, offset: 0.7 },
  { from: 6, to: 1, color: '#c9a96e', speed: 0.26, offset: 0.25 },
  { from: 7, to: 10, color: '#4ade80', speed: 0.4, offset: 0.9 },
  { from: 1, to: 4, color: '#f5d89a', speed: 0.33, offset: 0.35 },
  { from: 4, to: 5, color: '#4ade80', speed: 0.28, offset: 0.65 },
  { from: 14, to: 21, color: '#c9a96e', speed: 0.27, offset: 0.45 },
  { from: 16, to: 20, color: '#4ade80', speed: 0.44, offset: 0.2 },
  { from: 13, to: 22, color: '#e5b869', speed: 0.25, offset: 0.75 },
  { from: 2, to: 0, color: '#c9a96e', speed: 0.38, offset: 0.12 },
  { from: 3, to: 8, color: '#e5b869', speed: 0.23, offset: 0.82 },
]

function latLonToVec3(latDeg: number, lonDeg: number): [number, number, number] {
  const lat = (latDeg * Math.PI) / 180
  const lon = (lonDeg * Math.PI) / 180
  return [
    Math.cos(lat) * Math.sin(lon),
    -Math.sin(lat),
    Math.cos(lat) * Math.cos(lon),
  ]
}

function rotatePoint(
  [x, y, z]: [number, number, number],
  rotY: number,
  rotX: number,
): [number, number, number] {
  const cosY = Math.cos(rotY)
  const sinY = Math.sin(rotY)
  const x1 = x * cosY + z * sinY
  const z1 = -x * sinY + z * cosY
  const cosX = Math.cos(rotX)
  const sinX = Math.sin(rotX)
  const y2 = y * cosX - z1 * sinX
  const z2 = y * sinX + z1 * cosX
  return [x1, y2, z2]
}

function slerpVec3(
  a: [number, number, number],
  b: [number, number, number],
  t: number,
): [number, number, number] {
  const dot = Math.max(-1, Math.min(1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
  const theta = Math.acos(dot)
  if (theta < 0.001) return a
  const sinT = Math.sin(theta)
  const wa = Math.sin((1 - t) * theta) / sinT
  const wb = Math.sin(t * theta) / sinT
  return [wa * a[0] + wb * b[0], wa * a[1] + wb * b[1], wa * a[2] + wb * b[2]]
}

export function SupplyChainGlobe3D({
  className = '',
  interactive = true,
  ambient = false,
}: {
  className?: string
  interactive?: boolean
  ambient?: boolean
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null)

  useEffect(() => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

    let width = 0
    let height = 0
    let rafId = 0
    let rotY = 1.9
    let rotX = 0.28
    let velY = 0.0022
    let dragging = false
    let lastX = 0
    let lastY = 0
    let t = 0

    const stars = Array.from({ length: 70 }, (_, i) => ({
      x: ((i * 73.13) % 100) / 100,
      y: ((i * 41.77) % 100) / 100,
      r: 0.6 + (i % 3) * 0.45,
      a: 0.2 + (i % 5) * 0.1,
    }))

    const hubVecs = HUBS.map((h) => latLonToVec3(h.lat, h.lon))

    const resize = () => {
      const rect = canvas.getBoundingClientRect()
      width = Math.max(1, rect.width)
      height = Math.max(1, rect.height)
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    }

    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(canvas)

    const onPointerDown = (e: PointerEvent) => {
      if (!interactive) return
      dragging = true
      lastX = e.clientX
      lastY = e.clientY
      canvas.setPointerCapture?.(e.pointerId)
    }
    const onPointerMove = (e: PointerEvent) => {
      if (!dragging) return
      const dx = e.clientX - lastX
      const dy = e.clientY - lastY
      lastX = e.clientX
      lastY = e.clientY
      rotY += dx * 0.0065
      rotX = Math.max(-0.85, Math.min(0.85, rotX + dy * 0.005))
      velY = dx * 0.0012
    }
    const onPointerUp = () => {
      dragging = false
    }

    if (interactive) {
      canvas.addEventListener('pointerdown', onPointerDown)
      canvas.addEventListener('pointermove', onPointerMove)
      window.addEventListener('pointerup', onPointerUp)
    }

    const project = (v: [number, number, number], cx: number, cy: number, radius: number) => {
      const [x, y, z] = rotatePoint(v, rotY, rotX)
      const fov = 3.1
      const scale = fov / (fov - z)
      return { x: cx + x * radius * scale, y: cy + y * radius * scale, z, scale }
    }

    const render = () => {
      ctx.clearRect(0, 0, width, height)
      const cx = width * 0.5
      const cy = height * 0.5
      const radius = Math.min(width, height) * (ambient ? 0.42 : 0.39)

      // Starfield
      for (const s of stars) {
        const twinkle = 0.65 + 0.35 * Math.sin(t * 1.4 + s.x * 12)
        ctx.fillStyle = `rgba(245, 216, 154, ${s.a * twinkle * 0.8})`
        ctx.beginPath()
        ctx.arc(s.x * width, s.y * height, s.r, 0, Math.PI * 2)
        ctx.fill()
      }

      // Outer atmosphere halo
      const halo = ctx.createRadialGradient(cx, cy, radius * 0.65, cx, cy, radius * 1.48)
      halo.addColorStop(0, 'rgba(229, 184, 105, 0.24)')
      halo.addColorStop(0.45, 'rgba(184, 137, 61, 0.11)')
      halo.addColorStop(0.75, 'rgba(245, 216, 154, 0.04)')
      halo.addColorStop(1, 'rgba(12, 12, 14, 0)')
      ctx.fillStyle = halo
      ctx.beginPath()
      ctx.arc(cx, cy, radius * 1.48, 0, Math.PI * 2)
      ctx.fill()

      // Orbital ring
      ctx.save()
      ctx.translate(cx, cy)
      ctx.rotate(-0.24)
      ctx.strokeStyle = 'rgba(229, 184, 105, 0.28)'
      ctx.lineWidth = 1
      ctx.beginPath()
      ctx.ellipse(0, 0, radius * 1.24, radius * 0.3, 0, 0, Math.PI * 2)
      ctx.stroke()
      ctx.restore()

      // Core sphere shading
      const sphere = ctx.createRadialGradient(
        cx - radius * 0.32,
        cy - radius * 0.35,
        radius * 0.12,
        cx,
        cy,
        radius,
      )
      sphere.addColorStop(0, 'rgba(58, 49, 34, 0.88)')
      sphere.addColorStop(0.55, 'rgba(24, 22, 19, 0.94)')
      sphere.addColorStop(1, 'rgba(10, 10, 12, 0.98)')
      ctx.fillStyle = sphere
      ctx.beginPath()
      ctx.arc(cx, cy, radius, 0, Math.PI * 2)
      ctx.fill()

      ctx.strokeStyle = 'rgba(229, 184, 105, 0.34)'
      ctx.lineWidth = 1.15
      ctx.beginPath()
      ctx.arc(cx, cy, radius, 0, Math.PI * 2)
      ctx.stroke()

      // Subtle latitude lines
      for (const lat of [-60, -30, 0, 30, 60]) {
        ctx.beginPath()
        for (let lon = -180; lon <= 180; lon += 10) {
          const p = project(latLonToVec3(lat, lon), cx, cy, radius)
          if (lon === -180) ctx.moveTo(p.x, p.y)
          else ctx.lineTo(p.x, p.y)
        }
        ctx.strokeStyle = lat === 0 ? 'rgba(229, 184, 105, 0.2)' : 'rgba(229, 184, 105, 0.08)'
        ctx.lineWidth = lat === 0 ? 1 : 0.7
        ctx.stroke()
      }

      // Subtle longitude meridians
      for (let lon = 0; lon < 180; lon += 30) {
        ctx.beginPath()
        for (let lat = -90; lat <= 90; lat += 10) {
          const p = project(latLonToVec3(lat, lon), cx, cy, radius)
          if (lat === -90) ctx.moveTo(p.x, p.y)
          else ctx.lineTo(p.x, p.y)
        }
        ctx.strokeStyle = 'rgba(229, 184, 105, 0.08)'
        ctx.lineWidth = 0.7
        ctx.stroke()
      }

      // Curved 3D geodesic routes + animated signal packets
      for (const route of ROUTES) {
        const a = hubVecs[route.from]
        const b = hubVecs[route.to]
        if (!a || !b) continue
        const steps = 22
        let visibleSum = 0
        ctx.beginPath()
        for (let i = 0; i <= steps; i++) {
          const u = i / steps
          const lift = 1 + Math.sin(u * Math.PI) * 0.22
          const v = slerpVec3(a, b, u)
          const p = project([v[0] * lift, v[1] * lift, v[2] * lift], cx, cy, radius)
          visibleSum += p.z
          if (i === 0) ctx.moveTo(p.x, p.y)
          else ctx.lineTo(p.x, p.y)
        }
        const avgZ = visibleSum / (steps + 1)
        const alpha = avgZ > -0.15 ? 0.42 : 0.1
        ctx.strokeStyle = `${route.color}${Math.round(alpha * 255).toString(16).padStart(2, '0')}`
        ctx.lineWidth = avgZ > -0.15 ? 1.25 : 0.65
        ctx.stroke()

        // Traveling signal dot
        if (!reducedMotion && avgZ > -0.25) {
          const prog = (t * route.speed + route.offset) % 1
          const lift = 1 + Math.sin(prog * Math.PI) * 0.22
          const v = slerpVec3(a, b, prog)
          const pt = project([v[0] * lift, v[1] * lift, v[2] * lift], cx, cy, radius)
          ctx.fillStyle = route.color
          ctx.shadowColor = route.color
          ctx.shadowBlur = 10
          ctx.beginPath()
          ctx.arc(pt.x, pt.y, 2.2 * pt.scale, 0, Math.PI * 2)
          ctx.fill()
          ctx.shadowBlur = 0
        }
      }

      // Depth-sorted hub markers
      const projectedHubs = HUBS.map((hub, i) => {
        const hv = hubVecs[i]
        return hv ? { hub, p: project(hv, cx, cy, radius) } : null
      })
        .filter((item): item is { hub: GlobeNode; p: ReturnType<typeof project> } => item !== null)
        .sort((a, b) => a.p.z - b.p.z)

      for (const { hub, p } of projectedHubs) {
        const front = p.z > -0.05
        const alpha = front ? 0.95 : 0.25
        if (hub.pulse && front && !reducedMotion) {
          const ringR = (hub.size * 2 + ((t * 14) % 14)) * p.scale
          const ringA = Math.max(0, 0.55 - ((t * 14) % 14) / 26)
          ctx.strokeStyle = `${hub.color}${Math.round(ringA * 255).toString(16).padStart(2, '0')}`
          ctx.lineWidth = 1
          ctx.beginPath()
          ctx.arc(p.x, p.y, ringR, 0, Math.PI * 2)
          ctx.stroke()
        }
        ctx.globalAlpha = alpha
        ctx.fillStyle = hub.color
        ctx.shadowColor = hub.color
        ctx.shadowBlur = front ? 12 : 2
        ctx.beginPath()
        ctx.arc(p.x, p.y, hub.size * p.scale, 0, Math.PI * 2)
        ctx.fill()
        ctx.shadowBlur = 0
        ctx.globalAlpha = 1
      }

      if (!reducedMotion) {
        if (!dragging) {
          rotY += velY
          velY += (0.0022 - velY) * 0.04
        }
        t += 0.016
      }

      rafId = requestAnimationFrame(render)
    }

    rafId = requestAnimationFrame(render)

    return () => {
      cancelAnimationFrame(rafId)
      observer.disconnect()
      if (interactive) {
        canvas.removeEventListener('pointerdown', onPointerDown)
        canvas.removeEventListener('pointermove', onPointerMove)
        window.removeEventListener('pointerup', onPointerUp)
      }
    }
  }, [interactive, ambient])

  return (
    <canvas
      ref={canvasRef}
      className={`globe-3d-canvas ${interactive ? 'globe-3d-interactive' : ''} ${className}`}
      aria-label="Interactive 3D animated supply-chain globe"
    />
  )
}
