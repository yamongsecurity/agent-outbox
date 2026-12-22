import type { ReactNode } from 'react'
import { useI18n } from './i18n'
import { PageTitle } from './ui'

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-3 md:grid-cols-[240px_1fr] md:gap-10">
      <h2 className="text-lg font-bold tracking-[-0.01em]">{title}</h2>
      <div className="min-w-0 max-w-3xl text-base text-ink-2">{children}</div>
    </section>
  )
}

/** Two sides of the boundary next to each other: inside on white, outside on indigo, as on the run page. */
function Sides({ left, right }: { left: [string, string]; right: [string, string] }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <div className="sheet p-5">
        <h3 className="font-semibold text-ink">{left[0]}</h3>
        <p className="mt-1.5">{left[1]}</p>
      </div>
      <div className="outside rounded-lg p-5">
        <h3 className="font-semibold text-ink">{right[0]}</h3>
        <p className="mt-1.5 text-ink-2">{right[1]}</p>
      </div>
    </div>
  )
}

export function GuidePage() {
  const { t } = useI18n()
  return (
    <>
      <PageTitle title={t('guide.title')}>{t('guide.body')}</PageTitle>
      <div className="space-y-14">
        <Section title={t('guide.1.title')}>
          <Sides left={[t('guide.1.agent'), t('guide.1.agent.body')]} right={[t('guide.1.model'), t('guide.1.model.body')]} />
        </Section>
        <Section title={t('guide.2.title')}>
          <ol className="space-y-2.5">
            {(['a', 'b', 'c', 'd', 'e'] as const).map((k, i) => (
              <li key={k} className="flex gap-3">
                <span aria-hidden className="cell-node mt-0.5" data-out={k === 'a' || k === 'd'}>
                  {i + 1}
                </span>
                <span>{t(`guide.2.${k}`)}</span>
              </li>
            ))}
          </ol>
        </Section>
        <Section title={t('guide.3.title')}>
          <Sides left={[t('guide.3.in'), t('guide.3.in.body')]} right={[t('guide.3.out'), t('guide.3.out.body')]} />
        </Section>
        <Section title={t('guide.4.title')}>
          <ul className="space-y-3">
            {(['a', 'b', 'c'] as const).map((k) => (
              <li key={k}>{t(`guide.4.${k}`)}</li>
            ))}
          </ul>
        </Section>
        <Section title={t('guide.5.title')}>
          <ul className="space-y-3">
            {(['a', 'b', 'c'] as const).map((k) => (
              <li key={k}>{t(`guide.5.${k}`)}</li>
            ))}
          </ul>
          <a href="#/run" className="press mt-8 inline-flex h-11 items-center rounded-md bg-swap px-5 text-sm font-semibold text-sheet hover:bg-swap-strong">
            {t('guide.try')}
          </a>
        </Section>
      </div>
    </>
  )
}
