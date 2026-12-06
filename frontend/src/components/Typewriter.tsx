import { useEffect, useState } from 'react'

const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * Evidence typed onto the case file, as if by the detective's typewriter. The full text holds
 * the space from the start, so nothing below jumps, and screen readers get it all at once.
 */
export function Typewriter({ text, delayMs = 320, durationMs = 1100 }: { text: string; delayMs?: number; durationMs?: number }) {
  const [shown, setShown] = useState(() => (reduced() ? text.length : 0))

  useEffect(() => {
    if (reduced()) {
      setShown(text.length)
      return
    }
    setShown(0)
    let timer = window.setTimeout(function tick() {
      // A fixed overall time, so a long query types as quickly as a short one reads
      const began = performance.now()
      const step = () => {
        const t = Math.min(1, (performance.now() - began) / durationMs)
        setShown(Math.round(text.length * t))
        if (t < 1) timer = window.setTimeout(step, 16)
      }
      step()
    }, delayMs)
    return () => window.clearTimeout(timer)
  }, [text, delayMs, durationMs])

  const typing = shown < text.length
  return (
    <pre className="code code--evidence typed">
      <span className="typed__ghost" aria-hidden="true">
        {text}
      </span>
      <span className="typed__ink" aria-hidden="true">
        {text.slice(0, shown)}
        {typing && <span className="typed__caret" />}
      </span>
      <span className="visually-hidden">{text}</span>
    </pre>
  )
}
