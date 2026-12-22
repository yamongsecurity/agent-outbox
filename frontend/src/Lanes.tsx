import type { CSSProperties, ReactNode } from 'react'
import { useI18n } from './i18n'
import type { Arrow, Lane } from './lanes'

/* The agent page in two lanes: this machine on the left, the model provider on the right, the trust boundary between
   them. A request crosses to the right, the answer comes back to the left. Where there is no room for two lanes,
   the same path is drawn with an indent. Layout: `.lanes` in styles.css. */

export function LaneItem({
  lane,
  row,
  arrow,
  answered = false,
  live = false,
  children,
  ...rest
}: { lane: Lane; row: number; arrow: Arrow; answered?: boolean; live?: boolean; children: ReactNode } & Record<`data-${string}`, unknown>) {
  const { t } = useI18n()
  return (
    <li {...rest} className="lane-item rise" data-lane={lane} data-first={row === 1} style={{ '--row': row } as CSSProperties}>
      {arrow && (
        <span className={`lane-arrow lane-arrow-${arrow}`} data-live={live}>
          <span className="lane-arrow-label">{t(arrow === 'out' ? 'lane.out' : 'lane.back')}</span>
          <span aria-hidden className="lane-packet" />
          <svg aria-hidden viewBox="0 0 8 10" className="lane-arrow-head">
            <path d={arrow === 'out' ? 'M0 0 8 5 0 10Z' : 'M8 0 0 5 8 10Z'} fill="currentColor" />
          </svg>
        </span>
      )}
      {children}
      {/* Carries the line from a short card down to the row where the answer turns back. */}
      {lane === 'external' && answered && <span aria-hidden className="lane-drop" />}
    </li>
  )
}

export function Lanes({ children }: { children: ReactNode }) {
  return (
    <div className="@container">
      <div className="lanes">
        {children}
      </div>
    </div>
  )
}

/** Names the two sides; stays in view while the run scrolls under it. */
export function LaneHeading() {
  const { t } = useI18n()
  return (
    <div className="lane-heading sticky top-16 z-[5]">
      <span className="eyebrow truncate">{t('lane.local')}</span>
      <span className="lane-heading-out eyebrow truncate">{t('lane.external')}</span>
    </div>
  )
}
