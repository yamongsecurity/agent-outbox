import { useEffect, useRef, useState } from 'react'
import { getConfig, type Config } from './api'
import { YamongLogo } from './brand'
import { GuidePage } from './GuidePage'
import { useI18n } from './i18n'
import { ModelPicker } from './ModelPicker'
import { RunPage } from './RunPage'

const REPO = 'https://github.com/yamongsecurity/agent-outbox'
const ROUTES = [
  { id: 'run', key: 'nav.run' },
  { id: 'guide', key: 'nav.guide' },
] as const
type Route = (typeof ROUTES)[number]['id']
const readRoute = (): Route => (window.location.hash === '#/guide' ? 'guide' : 'run')

export default function App() {
  const { t, lang, setLang } = useI18n()
  const [route, setRoute] = useState<Route>(readRoute)
  const main = useRef<HTMLElement>(null)
  const [config, setConfig] = useState<Config | null>(null)
  const [configError, setConfigError] = useState<string | null>(null)
  const [picked, setPicked] = useState(() => localStorage.getItem('outbox.model') ?? '')
  const [running, setRunning] = useState(false)
  // A model remembered from last time may no longer be on offer.
  const model = config?.models.includes(picked) ? picked : (config?.model ?? '')

  useEffect(() => {
    getConfig().then(setConfig).catch((e: Error) => setConfigError(e.message))
  }, [])

  useEffect(() => {
    const onHash = () => {
      setRoute(readRoute())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])
  const title = t(route === 'run' ? 'hero.title' : 'guide.title')
  useEffect(() => {
    document.title = `${title} · Agent Outbox`
  }, [title])

  return (
    <div className="flex min-h-dvh flex-col">
      <button type="button" className="skip-link text-xs font-semibold" onClick={() => main.current?.focus()}>
        {t('nav.skip')}
      </button>
      <header className="sticky top-0 z-10 border-b border-rule-soft bg-sheet">
        <div className="mx-auto flex min-h-16 max-w-[1320px] flex-wrap items-center gap-x-3 px-4 pt-3 sm:flex-nowrap sm:gap-x-7 sm:pt-0 md:px-8">
          <a href="#/run" className="flex items-center gap-3 rounded-sm" translate="no" aria-label="Agent Outbox by Yamong">
            <YamongLogo className="hidden h-[30px] w-auto shrink-0 text-ink sm:block" />
            <span aria-hidden className="hidden h-4 w-px bg-rule-strong sm:block" />
            <span className="text-sm font-semibold tracking-[-0.01em] whitespace-nowrap text-swap">Agent Outbox</span>
          </a>
          <nav className="flex min-w-0 items-center gap-0.5 sm:gap-1" aria-label={t('nav.label')}>
            {ROUTES.map((r) => (
              <a
                key={r.id}
                href={`#/${r.id}`}
                aria-current={route === r.id ? 'page' : undefined}
                className={`rounded-md px-2.5 py-1.5 text-xs font-medium whitespace-nowrap transition-colors sm:px-3 ${route === r.id ? 'bg-well-2 text-ink' : 'text-ink-2 hover:bg-well hover:text-ink'}`}
              >
                {t(r.key)}
              </a>
            ))}
          </nav>
          {config && model ? (
            <ModelPicker
              config={config}
              model={model}
              disabled={running}
              onPick={(m) => {
                localStorage.setItem('outbox.model', m)
                setPicked(m)
              }}
            />
          ) : null}
          <button
            type="button"
            lang={lang === 'ko' ? 'en' : 'ko'}
            onClick={() => setLang(lang === 'ko' ? 'en' : 'ko')}
            className="press ml-auto h-8 shrink-0 rounded-md px-2.5 sm:ml-0 text-xs font-medium text-ink-2 hover:bg-well hover:text-ink"
            aria-label={lang === 'ko' ? 'English' : '한국어'}
          >
            {lang === 'ko' ? 'EN' : '한'}
          </button>
        </div>
      </header>

      <main ref={main} tabIndex={-1} className="mx-auto w-full max-w-[1320px] flex-1 px-4 py-8 outline-none md:px-8 md:py-12">
        {/* A run keeps going while the other page is open. */}
        <div hidden={route !== 'run'}>
          <RunPage config={config} configError={configError} model={model} onRunning={setRunning} />
        </div>
        {route === 'guide' ? <GuidePage /> : null}
      </main>

      <footer className="border-t border-rule-soft bg-sheet">
        <div className="mx-auto flex max-w-[1320px] flex-col gap-x-10 gap-y-4 px-5 py-8 md:flex-row md:items-center md:px-8">
          <YamongLogo className="h-[30px] w-auto shrink-0 self-start text-ink md:self-center" />
          <p className="max-w-3xl text-sm text-ink-2">
            {t('footer.note')}{' '}
            <a href={REPO} rel="noreferrer" className="font-medium text-swap-strong underline underline-offset-4">
              {t('footer.source')}
            </a>
          </p>
        </div>
      </footer>
    </div>
  )
}
