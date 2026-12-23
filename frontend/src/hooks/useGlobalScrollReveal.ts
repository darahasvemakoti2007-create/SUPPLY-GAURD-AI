import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

/**
 * Attaches an IntersectionObserver to cards, panels, and section headings
 * on every route change so content glides into view on scroll without
 * requiring per-page boilerplate or scroll-event React re-renders.
 */
export function useGlobalScrollReveal(): void {
  const { pathname } = useLocation()

  useEffect(() => {
    const prefersReduced =
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

    const selector =
      '.cc-kpi-card, .cc-panel, .hero-3d-banner, .ne-controls, .ne-canvas-card, .ne-inspector, .page-heading, .ui-card'

    const elements = Array.from(document.querySelectorAll<HTMLElement>(selector))
    if (elements.length === 0) return

    if (prefersReduced || typeof IntersectionObserver === 'undefined') {
      elements.forEach((el) => el.classList.add('cine-revealed'))
      return
    }

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('cine-revealed')
            observer.unobserve(entry.target)
          }
        })
      },
      { threshold: 0.06, rootMargin: '0px 0px -24px 0px' },
    )

    elements.forEach((el, idx) => {
      if (!el.classList.contains('cine-revealed')) {
        el.classList.add('cine-reveal')
        el.style.setProperty('--reveal-delay', `${Math.min(idx % 6, 5) * 45}ms`)
        observer.observe(el)
      }
    })

    // Safety timer: also observe lazily loaded route chunks that mount shortly after navigation
    const lazyTimer = window.setTimeout(() => {
      document.querySelectorAll<HTMLElement>(selector).forEach((el, idx) => {
        if (!el.classList.contains('cine-revealed')) {
          el.classList.add('cine-reveal')
          el.style.setProperty('--reveal-delay', `${Math.min(idx % 6, 5) * 40}ms`)
          observer.observe(el)
        }
      })
    }, 350)

    return () => {
      window.clearTimeout(lazyTimer)
      observer.disconnect()
    }
  }, [pathname])
}
