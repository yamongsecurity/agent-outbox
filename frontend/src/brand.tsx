import { useId } from 'react'

/*
 * The Yamong mark sits on a 3×3 grid: five square cells and one circle.
 */
const CELL = 28.2
const STEP = 35.9
const RADIUS = 2.6
const SQUARES: [number, number][] = [
  [0, 0],
  [0, 1],
  [1, 1],
  [2, 1],
  [1, 2],
]

// Drawn from measurements of the supplied horizontal lockup (4800×1164), at one tenth of its size.
// One string per letter: Y, a, m, o, n, g. Counters run the other way round, so they stay open.
const WORDMARK = [
  'M 128.8 16.4 H 139.76 L 160.42 46.79 181.08 16.4 H 192.06 L 165 56.23 V 85.2 H 155.89 V 56.23 Z',
  'M 187.03 60.08 A 25.92 25.92 0 1 1 238.87 60.08 A 25.92 25.92 0 1 1 187.03 60.08 Z M 195.8 60.08 A 17.15 17.15 0 1 0 230.1 60.08 A 17.15 17.15 0 1 0 195.8 60.08 Z M 230.07 34.94 H 238.84 V 85.2 H 230.07 Z',
  'M 247.16 34.94 H 255.93 V 85.2 H 247.16 Z M 247.16 51.72 A 17.56 17.56 0 0 1 282.28 51.72 V 85.2 H 273.51 V 51.72 A 8.79 8.79 0 0 0 255.93 51.72 Z M 273.52 51.72 A 17.56 17.56 0 0 1 308.64 51.72 V 85.2 H 299.87 V 51.72 A 8.79 8.79 0 0 0 282.29 51.72 Z',
  'M 314.98 60.08 A 25.92 25.92 0 1 1 366.82 60.08 A 25.92 25.92 0 1 1 314.98 60.08 Z M 323.75 60.08 A 17.15 17.15 0 1 0 358.05 60.08 A 17.15 17.15 0 1 0 323.75 60.08 Z',
  'M 373.17 34.94 H 381.94 V 85.2 H 373.17 Z M 373.17 57.09 A 22.93 22.93 0 0 1 419.03 57.09 V 85.2 H 410.26 V 57.09 A 14.16 14.16 0 0 0 381.94 57.09 Z',
  'M 425.39 60.08 A 25.92 25.92 0 1 1 477.23 60.08 A 25.92 25.92 0 1 1 425.39 60.08 Z M 434.16 60.08 A 17.15 17.15 0 1 0 468.46 60.08 A 17.15 17.15 0 1 0 434.16 60.08 Z M 468.44 34.94 H 477.2 V 100.37 A 16.03 16.03 0 0 1 461.17 116.4 H 433.7 V 107.64 H 461.17 A 7.27 7.27 0 0 0 468.44 100.37 Z',
].join('')

function Cells({ staggered = false }: { staggered?: boolean }) {
  const cls = staggered ? 'cell' : undefined
  return (
    <>
      {SQUARES.map(([x, y], i) => (
        <rect key={`${x}${y}`} className={cls} style={staggered ? { animationDelay: `${i * 110}ms` } : undefined} x={x * STEP} y={y * STEP} width={CELL} height={CELL} rx={RADIUS} />
      ))}
      <circle className={cls} style={staggered ? { animationDelay: `${SQUARES.length * 110}ms` } : undefined} cx={2 * STEP + CELL / 2} cy={CELL / 2} r={CELL / 2} />
    </>
  )
}

/**
 * The horizontal lockup in its default navy. The box is a little taller than the artwork so that at 30px
 * high one grid step is exactly 9px: the cells land on whole pixels and stay sharp on 1× screens.
 */
export function YamongLogo({ className = '' }: { className?: string }) {
  const id = useId()
  return (
    <svg role="img" aria-labelledby={id} viewBox="0 0 480 119.667" width="480" height="119.667" fill="currentColor" className={className}>
      <title id={id}>Yamong</title>
      <Cells />
      <path d={WORDMARK} />
    </svg>
  )
}

/** The mark filling in cell by cell: shown while a run is waiting or starting. */
export function Working({ children }: { children: string }) {
  return (
    <p role="status" className="flex items-center gap-3 py-2 text-xs text-ink-2">
      <svg aria-hidden viewBox="0 0 100 100" width="20" height="20" fill="currentColor" className="shrink-0 text-swap">
        <Cells staggered />
      </svg>
      {children}
    </p>
  )
}
