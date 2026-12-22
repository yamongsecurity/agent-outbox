import { useI18n } from './i18n'
import type { Run } from './run'

/** What has left so far, kept in view beside the run. */
export function Outbox({ run, destination }: { run: Run; destination: string }) {
  const { t } = useI18n()
  const l = run.ledger
  const files = l?.files ?? []
  const typed = l?.values.filter((v) => v.typed) ?? []
  const pulled = l?.values.filter((v) => !v.typed) ?? []
  return (
    <section aria-label={t('box.title')} className="sheet overflow-hidden lg:max-h-[calc(100dvh-100px)] lg:overflow-y-auto">
      <div className="outside px-5 py-4">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="text-lg font-bold">{t('box.title')}</h2>
          <span className="num text-lg font-bold">{t('box.count', { n: l?.requests ?? 0 })}</span>
        </div>
        <p className="truncate text-2xs text-ink-2">{t('box.to', { destination })}</p>
        {run.model ? (
          <p className="truncate font-mono text-2xs text-ink-2" translate="no">
            {run.model}
          </p>
        ) : null}
        <dl className="mt-4 space-y-2">
          <Row label={t('box.typed')} value={t('send.chars', { n: l?.typed_chars ?? 0 })} />
          <Row label={t('box.total')} value={t('send.chars', { n: l?.total_chars ?? 0 })} strong />
        </dl>
        {(l?.requests ?? 0) > 1 ? <p className="mt-2 text-2xs text-ink-2">{t('box.total.note')}</p> : null}
      </div>

      <div className="border-b border-rule-soft px-5 py-4">
        <h3 className="mb-2.5 text-xs font-semibold">{t('box.files')}</h3>
        {run.mode === 'chat' || !files.length ? (
          <p className="text-xs text-ink-2">{t(run.mode === 'chat' ? 'box.nofiles.chat' : 'box.nofiles')}</p>
        ) : (
          <ul className="space-y-2.5">
            {files.map((f) => {
              const p = Math.round(f.share * 100)
              const label = p >= 99 ? t('share.all') : p > 0 ? t('share.part', { p }) : f.named ? t('share.named') : t('share.none')
              return (
                <li key={f.path}>
                  <div className="flex items-baseline justify-between gap-3 text-xs">
                    <span className="min-w-0 truncate font-mono" translate="no" title={f.path}>
                      {f.path}
                    </span>
                    <span className={`shrink-0 font-medium ${p > 0 ? 'text-swap-strong' : f.named ? 'text-ink-2' : 'text-ok'}`}>{label}</span>
                  </div>
                  <div aria-hidden className="mt-1 h-1.5 overflow-hidden rounded-full bg-well-2">
                    <div className="h-full rounded-full bg-swap transition-[width] duration-500" style={{ width: `${p}%` }} />
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>

      <div className="px-5 py-4">
        <h3 className="mb-2.5 text-xs font-semibold">{t('box.values')}</h3>
        <dl className="space-y-1.5">
          <Row label={t('box.values.typed')} value={t('box.values.n', { n: typed.length })} />
          <Row label={t('box.values.pulled')} value={t('box.values.n', { n: pulled.length })} tone={pulled.length ? 'secret' : undefined} strong />
        </dl>
        {typed.length + pulled.length ? (
          <ul className="mt-3 space-y-1.5">
            {[...typed, ...pulled].map((v) => (
              <li key={v.value} className="flex flex-wrap items-baseline justify-between gap-x-3 text-xs">
                <span className="mark-src max-w-full break-all" translate="no">
                  {v.value}
                </span>
                <span className="text-2xs text-ink-3">{t(`value.${v.type}`)}</span>
              </li>
            ))}
          </ul>
        ) : null}
        <p className="mt-3 text-2xs text-ink-3">{t('box.values.note')}</p>
      </div>
    </section>
  )
}

function Row({ label, value, strong = false, tone }: { label: string; value: string; strong?: boolean; tone?: 'secret' }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-xs text-ink-2">{label}</dt>
      <dd className={`num ${strong ? 'text-lg font-bold' : 'text-sm font-semibold'} ${tone === 'secret' ? 'text-secret' : 'text-ink'}`}>{value}</dd>
    </div>
  )
}
