import { useCallback, useEffect, useReducer, useRef, useState } from 'react'
import { getExamples, startRun, type Config, type Example, type Mode } from './api'
import { Files, MyFiles } from './Files'
import { useI18n, type Key } from './i18n'
import { Outbox } from './Outbox'
import { idle, reduce, type Action, type Run } from './run'
import { Timeline } from './Timeline'
import { Button, Notice, PageTitle } from './ui'

const MY_FILES = 'my-files'
type Runs = Record<Mode, Run>
const both = (runs: Runs, a: { mode: Mode; action: Action }): Runs => ({ ...runs, [a.mode]: reduce(runs[a.mode], a.action) })

type Props = { config: Config | null; configError: string | null; model: string; onRunning: (running: boolean) => void }

export function RunPage({ config, configError, model, onRunning }: Props) {
  const { t, lang, has } = useI18n()
  const [examples, setExamples] = useState<Example[]>([])
  const [examplesError, setExamplesError] = useState<string | null>(null)
  const loadError = configError ?? examplesError
  const [source, setSource] = useState('')
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [runs, dispatch] = useReducer(both, { agent: idle('agent'), chat: idle('chat') })
  const [shown, setShown] = useState<Mode>('agent')
  const abort = useRef<AbortController | null>(null)
  const results = useRef<HTMLDivElement>(null)

  useEffect(() => () => abort.current?.abort(), [])
  const loadExamples = useCallback(
    () =>
      getExamples(lang)
        .then((rows) => {
          setExamples(rows)
          setSource((s) => s || rows[0].id)
        })
        .catch((e: Error) => setExamplesError(e.message)),
    [lang],
  )
  useEffect(() => {
    void loadExamples()
  }, [loadExamples])

  const example = examples.find((e) => e.id === source)
  const draftKey = `${lang}:${source}`
  const task = drafts[draftKey] ?? example?.task ?? ''
  const running = runs.agent.status === 'running' || runs.chat.status === 'running'
  useEffect(() => onRunning(running), [running, onRunning])
  const errorText = (code: string) => (has(`err.${code}`) ? t(`err.${code}` as Key) : t('err.other'))

  const start = async (mode: Mode) => {
    const controller = new AbortController()
    abort.current = controller
    const send = (action: Action) => dispatch({ mode, action })
    send({ type: 'begin', mode })
    setShown(mode)
    // Only on the press of a button; the page never scrolls because of what a run does.
    requestAnimationFrame(() => results.current?.scrollIntoView({ block: 'start', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }))
    try {
      await startRun({ source, lang, mode, task, model }, send, controller.signal)
      send({ type: 'fail', message: 'unreachable_page' }) // no effect once `done` has arrived
    } catch (e) {
      send(controller.signal.aborted ? { type: 'stop' } : { type: 'fail', message: (e as Error).message })
    }
  }

  const run = runs[shown]
  const started = (['agent', 'chat'] as const).filter((m) => runs[m].status !== 'idle')
  return (
    <>
      <PageTitle title={t('hero.title')}>{t('hero.body')}</PageTitle>
      <div className="space-y-6">
        {loadError ? (
          <Notice tone="error" title={errorText(loadError)}>
            <p className="font-mono text-xs">{loadError}</p>
          </Notice>
        ) : null}
        {config?.missing ? (
          <Notice tone="caution" title={t('missing.title')}>
            <p>{t(`missing.${config.missing}`)}</p>
          </Notice>
        ) : null}

        <form
          className="sheet"
          onSubmit={(e) => {
            e.preventDefault()
            if (!running && task.trim() && !config?.missing) void start('agent')
          }}
        >
          <fieldset disabled={running} className="border-b border-rule-soft p-5 md:p-6">
            <legend className="sr-only">{t('setup.pick')}</legend>
            <p aria-hidden className="mb-3 text-sm font-semibold">
              {t('setup.pick')}
            </p>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
              {examples.map((e) => (
                <label
                  key={e.id}
                  className={`press flex cursor-pointer flex-wrap items-center justify-between gap-x-2 gap-y-1 rounded-md px-4 py-3 text-sm font-medium ${
                    e.id === MY_FILES
                      ? 'border border-dashed border-swap bg-swap-wash/45 text-swap-strong hover:bg-swap-wash has-checked:border-transparent'
                      : 'text-ink-2 shadow-[inset_0_0_0_1px_var(--color-rule)] hover:text-ink hover:shadow-[inset_0_0_0_1px_var(--color-rule-strong)]'
                  } has-checked:bg-swap-wash has-checked:text-swap-strong has-checked:shadow-[inset_0_0_0_2px_var(--color-swap)] has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-swap has-disabled:cursor-not-allowed`}
                >
                  <input type="radio" name="source" className="sr-only" checked={source === e.id} onChange={() => setSource(e.id)} />
                  {e.title ?? t('setup.mine')}
                  {e.id === MY_FILES ? <span className="rounded-full bg-swap px-2 py-0.5 text-2xs font-semibold text-sheet">{t('setup.mine.tag')}</span> : null}
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-x-8 gap-y-6 p-5 md:p-6 lg:grid-cols-2">
            <div>
              <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3">
                <label htmlFor="task" className="text-sm font-semibold">
                  {t('setup.task')}
                </label>
                <span className="text-2xs text-ink-3">{t('setup.task.hint')}</span>
              </div>
              <textarea
                id="task"
                rows={4}
                maxLength={8000}
                value={task}
                disabled={running}
                placeholder={t('setup.task.placeholder')}
                onChange={(e) => setDrafts((d) => ({ ...d, [draftKey]: e.target.value }))}
                className="field block w-full resize-y px-3.5 py-3 text-base"
              />
              <div className="mt-4 flex flex-wrap items-center gap-2">
                {/* The key keeps React from turning this button into the submit button under the same click,
                    which would start the job again at the moment it is stopped. */}
                {running ? (
                  <Button key="stop" onClick={() => abort.current?.abort()}>{t('setup.stop')}</Button>
                ) : (
                  <>
                    <Button key="go" type="submit" variant="primary" disabled={!task.trim() || !config || !!config.missing}>
                      {t('setup.go')}
                    </Button>
                    <Button key="chat" disabled={!task.trim() || !config || !!config.missing} onClick={() => void start('chat')} aria-describedby="chat-hint">
                      {t('setup.chat')}
                    </Button>
                  </>
                )}
              </div>
              <p id="chat-hint" className="mt-3 text-xs text-ink-3">
                {t('setup.chat.hint')}
              </p>
              {config && model ? (
                <p className="mt-1 font-mono text-2xs text-ink-3" translate="no">
                  {t('setup.model', { model, destination: config.destination })}
                </p>
              ) : null}
            </div>
            {example?.id === MY_FILES ? (
              <MyFiles example={example} disabled={running} onChange={loadExamples} />
            ) : example ? (
              <Files key={`${lang}:${example.id}`} example={example} />
            ) : null}
          </div>
        </form>

        <div ref={results} className="scroll-mt-28 sm:scroll-mt-20">
          {started.length ? (
            <>
              {started.length === 2 ? (
                <div role="group" aria-label={t('view.label')} className="mb-5 inline-flex gap-1 rounded-lg bg-well-2 p-1">
                  {started.map((m) => (
                    <button
                      key={m}
                      type="button"
                      aria-pressed={shown === m}
                      onClick={() => setShown(m)}
                      className={`press h-9 rounded-md px-4 text-xs font-semibold ${shown === m ? 'bg-sheet text-ink shadow-sheet' : 'text-ink-2 hover:text-ink'}`}
                    >
                      {t(`view.${m}`)}
                    </button>
                  ))}
                </div>
              ) : null}
              <div className="grid items-start gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_340px]">
                <div className="lg:order-last lg:sticky lg:top-20">
                  <Outbox run={run} destination={config?.destination ?? ''} />
                </div>
                <div className="min-w-0 space-y-4">
                  <Timeline key={run.id} run={run} />
                  {run.failure ? (
                    <Notice tone="error" title={t('err.title')}>
                      <p>{errorText(run.failure.code)}</p>
                      {run.failure.detail ? <p className="mt-1 font-mono text-xs break-words whitespace-pre-wrap">{run.failure.detail}</p> : null}
                    </Notice>
                  ) : null}
                  {run.status === 'stopped' ? <Notice tone="caution" title={t('status.stopped')} /> : null}
                </div>
              </div>
            </>
          ) : null}
        </div>
      </div>
    </>
  )
}
