import { useEffect, useRef, useState } from 'react'

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * Entrances on scroll. Elements marked data-reveal rise into place the first time they
 * come into view; the children of data-reveal-group follow one another in turn.
 *
 * Nothing is hidden until this runs: the "motion" class that hides the elements is added
 * here, so without script, or with reduced motion asked for, everything simply shows.
 */
export function useReveal(dependency: unknown) {
  useEffect(() => {
    if (reducedMotion()) return
    document.documentElement.classList.add('motion')

    // Anything whose top has come within the lower edge of the screen, or scrolled past it, shows
    const check = () => {
      const line = window.innerHeight * 0.92
      document.querySelectorAll<HTMLElement>('[data-reveal]:not(.is-in)').forEach((el) => {
        if (el.getBoundingClientRect().top < line) el.classList.add('is-in')
      })
    }
    const mark = () => {
      document.querySelectorAll<HTMLElement>('[data-reveal-group]').forEach((group) => {
        Array.from(group.children).forEach((child, i) => {
          const el = child as HTMLElement
          el.dataset.reveal ??= ''
          el.style.setProperty('--i', String(i))
        })
      })
      // A moment's wait lets the hidden state paint first, so the entrance plays
      window.setTimeout(check, 60)
    }
    mark()
    window.addEventListener('scroll', check, { passive: true })
    window.addEventListener('resize', check)
    // Sections that render later (data arriving, a page switch) are picked up as they appear
    const mutations = new MutationObserver(mark)
    mutations.observe(document.getElementById('root') ?? document.body, { childList: true, subtree: true })
    return () => {
      window.removeEventListener('scroll', check)
      window.removeEventListener('resize', check)
      mutations.disconnect()
    }
  }, [dependency])
}

/** A figure that counts up to its value once it is on screen. Screen readers get the value directly. */
export function useCountUp(value: number, durationMs = 1400) {
  const ref = useRef<HTMLElement | null>(null)
  const [shown, setShown] = useState(() => (reducedMotion() ? value : 0))

  useEffect(() => {
    const el = ref.current
    if (!el || reducedMotion()) {
      setShown(value)
      return
    }
    let timer = 0
    let started = false
    const start = () => {
      if (started || el.getBoundingClientRect().top > window.innerHeight * 0.8) return
      started = true
      window.removeEventListener('scroll', start)
      const began = performance.now()
      // A timer rather than animation frames, so the figure always arrives at its value
      const tick = () => {
        const t = Math.min(1, (performance.now() - began) / durationMs)
        setShown(value * (1 - Math.pow(1 - t, 4))) // ease out
        if (t < 1) timer = window.setTimeout(tick, 16)
      }
      tick()
    }
    window.addEventListener('scroll', start, { passive: true })
    start()
    return () => {
      window.removeEventListener('scroll', start)
      window.clearTimeout(timer)
    }
  }, [value, durationMs])

  return { ref, shown }
}
