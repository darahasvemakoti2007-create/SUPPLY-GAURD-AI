import { useEffect, useRef } from 'react'

/**
 * Tactical Corner-Bracket + Ambient Spotlight cursor.
 * Zero React re-renders: driven by requestAnimationFrame + GPU translate3d.
 * Disabled on touch devices and when prefers-reduced-motion is set.
 */
export function CustomCursor() {
  const hudRef = useRef<HTMLDivElement | null>(null)
  const glowRef = useRef<HTMLDivElement | null>(null)
  const coreRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const canHover = window.matchMedia?.('(hover: hover) and (pointer: fine)').matches ?? false
    const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    if (!canHover || reduced) return

    const hud = hudRef.current
    const glow = glowRef.current
    const core = coreRef.current
    if (!hud || !glow || !core) return

    document.documentElement.classList.add('has-custom-cursor')

    let rawX = -100
    let rawY = -100
    let mouseX = -100
    let mouseY = -100
    let hudX = -100
    let hudY = -100
    let glowX = -100
    let glowY = -100
    let hudW = 28
    let hudH = 28
    let targetW = 28
    let targetH = 28
    let rafId = 0
    let visible = false
    let hovered = false
    let pressed = false
    let isTextInput = false

    const INTERACTIVE_SELECTOR =
      'a, button, [role="button"], summary, .nav-item, .asst-starter-btn, .cmd-item, .theme-toggle-btn'
    const TEXT_SELECTOR =
      'input:not([type="range"]):not([type="checkbox"]):not([type="radio"]), textarea, select, [contenteditable="true"]'

    const syncClasses = () => {
      const show = visible && !isTextInput
      hud.classList.toggle('is-visible', show)
      core.classList.toggle('is-visible', show)
      glow.classList.toggle('is-visible', visible)
      hud.classList.toggle('is-hover', hovered)
      hud.classList.toggle('is-pressed', pressed)
      core.classList.toggle('is-hover', hovered)
    }

    const animate = () => {
      const snapSpeed = hovered ? 0.24 : 0.22
      hudX += (mouseX - hudX) * snapSpeed
      hudY += (mouseY - hudY) * snapSpeed
      hudW += (targetW - hudW) * 0.22
      hudH += (targetH - hudH) * 0.22
      glowX += (mouseX - glowX) * 0.09
      glowY += (mouseY - glowY) * 0.09

      core.style.transform = `translate3d(${rawX}px, ${rawY}px, 0) translate(-50%, -50%)`
      hud.style.transform = `translate3d(${hudX}px, ${hudY}px, 0) translate(-50%, -50%)`
      hud.style.width = `${hudW.toFixed(1)}px`
      hud.style.height = `${hudH.toFixed(1)}px`
      glow.style.transform = `translate3d(${glowX}px, ${glowY}px, 0) translate(-50%, -50%)`

      rafId = window.requestAnimationFrame(animate)
    }

    const onMove = (e: PointerEvent) => {
      rawX = e.clientX
      rawY = e.clientY
      const target = e.target as Element | null
      isTextInput = Boolean(target?.closest(TEXT_SELECTOR))
      const interactiveEl = !isTextInput ? target?.closest(INTERACTIVE_SELECTOR) : null

      if (interactiveEl) {
        hovered = true
        const rect = interactiveEl.getBoundingClientRect()
        // Softly magnetize the corner brackets to frame compact controls
        if (rect.width <= 280 && rect.height <= 90) {
          mouseX = rect.left + rect.width / 2
          mouseY = rect.top + rect.height / 2
          targetW = rect.width + 10
          targetH = rect.height + 8
        } else {
          mouseX = e.clientX
          mouseY = e.clientY
          targetW = 42
          targetH = 42
        }
      } else {
        hovered = false
        mouseX = e.clientX
        mouseY = e.clientY
        targetW = 28
        targetH = 28
      }

      if (!visible) {
        visible = true
        hudX = mouseX
        hudY = mouseY
        glowX = mouseX
        glowY = mouseY
      }
      // Keep core dot always crisp at exact pointer position
      core.style.transform = `translate3d(${e.clientX}px, ${e.clientY}px, 0) translate(-50%, -50%)`
      syncClasses()
    }

    const onDown = () => {
      pressed = true
      syncClasses()
    }

    const onUp = () => {
      pressed = false
      syncClasses()
    }

    const onLeave = () => {
      visible = false
      syncClasses()
    }

    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('pointerdown', onDown, { passive: true })
    window.addEventListener('pointerup', onUp, { passive: true })
    document.addEventListener('pointerleave', onLeave)
    rafId = window.requestAnimationFrame(animate)

    return () => {
      window.cancelAnimationFrame(rafId)
      window.removeEventListener('pointermove', onMove)
      window.removeEventListener('pointerdown', onDown)
      window.removeEventListener('pointerup', onUp)
      document.removeEventListener('pointerleave', onLeave)
      document.documentElement.classList.remove('has-custom-cursor')
    }
  }, [])

  return (
    <div className="sg-cursor-layer" aria-hidden="true">
      <div ref={glowRef} className="sg-spotlight-glow" />
      <div ref={hudRef} className="sg-bracket-hud">
        <i className="sg-b sg-b-tl" />
        <i className="sg-b sg-b-tr" />
        <i className="sg-b sg-b-bl" />
        <i className="sg-b sg-b-br" />
      </div>
      <div ref={coreRef} className="sg-hud-core" />
    </div>
  )
}
