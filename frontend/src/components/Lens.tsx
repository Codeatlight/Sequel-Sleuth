import { useRef, useState, type PointerEvent, type ReactNode } from 'react'

const SIZE = 132 // lens diameter, px
const ZOOM = 1.75

const canHover = () =>
  window.matchMedia('(hover: hover) and (pointer: fine)').matches &&
  !window.matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * A magnifying glass that follows the pointer over evidence. The enlarged copy is decorative
 * (aria-hidden); the real text underneath is what readers and screen readers get.
 * Touch screens and reduced-motion visitors see the plain evidence.
 */
export function Lens({ children }: { children: ReactNode }) {
  const host = useRef<HTMLDivElement>(null)
  const [at, setAt] = useState<{ x: number; y: number; w: number } | null>(null)

  function move(e: PointerEvent) {
    if (e.pointerType !== 'mouse' || !host.current || !canHover()) return
    const box = host.current.getBoundingClientRect()
    setAt({ x: e.clientX - box.left, y: e.clientY - box.top, w: box.width })
  }

  return (
    <div className="lens-host" ref={host} onPointerMove={move} onPointerLeave={() => setAt(null)}>
      {children}
      {at && (
        <div className="lens" aria-hidden="true" style={{ left: at.x - SIZE / 2, top: at.y - SIZE / 2, width: SIZE, height: SIZE }}>
          <div className="lens__glass">
            <div
              className="lens__copy"
              style={{
                width: at.w,
                transform: `translate(${SIZE / 2 - at.x * ZOOM}px, ${SIZE / 2 - at.y * ZOOM}px) scale(${ZOOM})`,
              }}
            >
              {children}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
