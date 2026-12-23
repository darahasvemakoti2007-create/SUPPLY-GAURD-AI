import { useEffect, useMemo, useState } from 'react'
import { useLocation } from 'react-router-dom'

interface SceneConfig {
  image: string
  mood: 'global' | 'topology' | 'industrial' | 'ai'
}

const SLIDESHOW_SCENES: SceneConfig[] = [
  { image: '/bg-hero-flow.jpg', mood: 'global' },
  { image: '/bg-ecosystem.jpg', mood: 'topology' },
  { image: '/bg-collage.jpg', mood: 'industrial' },
]

function getSceneForPath(pathname: string): SceneConfig {
  if (pathname.startsWith('/network') || pathname.startsWith('/simulation') || pathname.startsWith('/assistant')) {
    return { image: '/bg-ecosystem.jpg', mood: 'topology' }
  }
  if (
    pathname.startsWith('/risk') ||
    pathname.startsWith('/suppliers') ||
    pathname.startsWith('/settings') ||
    pathname.startsWith('/admin')
  ) {
    return { image: '/bg-collage.jpg', mood: 'industrial' }
  }
  if (pathname.startsWith('/login') || pathname.startsWith('/register')) {
    return { image: '/bg-hero-flow.jpg', mood: 'ai' }
  }
  return { image: '/bg-hero-flow.jpg', mood: 'global' }
}

export function CinematicBackdrop({ ambientOnly = false }: { ambientOnly?: boolean }) {
  const { pathname } = useLocation()
  const routeScene = useMemo(() => getSceneForPath(pathname), [pathname])
  const [slideIdx, setSlideIdx] = useState(0)

  // Gently cycle the three uploaded supply-chain scenes on ambient/home screens
  useEffect(() => {
    const prefersReduced =
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (prefersReduced) return
    const timer = window.setInterval(() => {
      setSlideIdx((prev) => (prev + 1) % SLIDESHOW_SCENES.length)
    }, 9000)
    return () => window.clearInterval(timer)
  }, [])

  const activeScene = useMemo(() => {
    if (ambientOnly || pathname === '/' || pathname.startsWith('/geographic')) {
      return SLIDESHOW_SCENES[slideIdx] ?? routeScene
    }
    return routeScene
  }, [ambientOnly, pathname, routeScene, slideIdx])

  useEffect(() => {
    if (ambientOnly) return
    let rafId = 0
    const updateParallax = () => {
      rafId = 0
      const maxScroll = Math.max(1, document.documentElement.scrollHeight - window.innerHeight)
      const ratio = Math.min(1, Math.max(0, window.scrollY / maxScroll))
      document.documentElement.style.setProperty('--bg-parallax-y', `${(-ratio * 64).toFixed(1)}px`)
      document.documentElement.style.setProperty('--bg-mid-y', `${(-ratio * 28).toFixed(1)}px`)
      document.documentElement.style.setProperty('--bg-parallax-scale', `${(1.06 + ratio * 0.05).toFixed(3)}`)
      document.documentElement.style.setProperty('--scroll-progress', `${ratio.toFixed(4)}`)
    }
    const onScroll = () => {
      if (!rafId) rafId = window.requestAnimationFrame(updateParallax)
    }
    updateParallax()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll, { passive: true })
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
    }
  }, [ambientOnly, pathname])

  return (
    <div className={`cine-backdrop cine-mood-${activeScene.mood}`} aria-hidden="true">
      {SLIDESHOW_SCENES.map((s) => {
        const isActive = s.image === activeScene.image
        return (
          <div
            key={s.image}
            className={`cine-layer-image ${isActive ? 'cine-layer-active' : ''}`}
            style={{ backgroundImage: `url('${s.image}')` }}
          />
        )
      })}
      <div className="cine-layer-aurora" />
      <div className="cine-layer-grid" />
      <div className="cine-layer-grain" />
      <div className="cine-layer-scrim" />
    </div>
  )
}
