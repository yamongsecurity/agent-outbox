import { useState, type ReactNode } from 'react'
import type { Call, Part } from './api'
import { Working } from './brand'
import { useI18n, type Key } from './i18n'
import { LaneHeading, LaneItem, Lanes } from './Lanes'
import { laneRows, type Arrow, type Lane } from './lanes'
import { command, subject, tidy, toolFailed, type Run, type Step } from './run'
import { Chevron, Exact, Marked } from './ui'

const laneOf = (s: Step): Lane => (s.kind === 'reply' ? 'external' : 'local')

export function Timeline({ run }: { run: Run }) {
  const { t } = useI18n()
  const values = run.ledger?.values.map((v) => v.value) ?? []
  const lanes = run.steps.map(laneOf)
  const over = run.status !== 'running'
  const final = run.status === 'done' && run.answer !== ''
  if (final) lanes.push('local')
  const places = laneRows(lanes)
  const last = places[places.length - 1]
  if (!run.steps.length) return over ? null : <Working>{t('status.starting')}</Working>
  return (
    <Lanes>
      <LaneHeading />
      <ol className="lane-grid">
        {run.steps.map((s, i) => {
          const key = `${s.kind}-${s.n}`
          if (s.kind === 'send') return <SendCard key={key} step={s} place={places[i]} runId={run.id} values={values} alone={run.mode === 'chat'} />
          if (s.kind === 'reply') return <ReplyCard key={key} step={s} place={places[i]} values={values} over={over} />
          return <ToolsCard key={key} step={s} place={places[i]} values={values} over={over} sent={i < run.steps.length - 1} />
        })}
        {final ? (
          <LaneItem lane="local" {...last}>
            <FinalCard run={run} values={values} />
          </LaneItem>
        ) : null}
      </ol>
    </Lanes>
  )
}

/* ------------------------------------------------------------------ cards */

type Place = { row: number; arrow: Arrow; answered: boolean }

function Card({ lane, place, live = false, title, summary, startOpen = false, children }: {
  lane: Lane
  place: Place
  live?: boolean
  title: string
  summary?: string
  startOpen?: boolean
  children: ReactNode
}) {
  const [open, setOpen] = useState(startOpen)
  return (
    <LaneItem lane={lane} {...place} live={live}>
      <section className={`rounded-lg ${lane === 'external' ? 'outside' : 'sheet'} ${live ? 'working' : ''}`} aria-busy={live}>
        <h3>
          <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="flex w-full items-center gap-x-3 rounded-lg px-4 py-3 text-left transition-colors hover:bg-well/60">
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold break-words text-ink">{title}</span>
              {summary ? <span className="mt-0.5 block text-xs font-normal text-ink-2">{summary}</span> : null}
            </span>
            <Chevron open={open} />
          </button>
        </h3>
        {open ? <div className="space-y-3 px-4 pt-1 pb-4">{children}</div> : null}
      </section>
    </LaneItem>
  )
}

const sum = (parts: Part[]) => parts.reduce((n, p) => n + p.chars, 0)

function SendCard({ step, place, runId, values, alone }: { step: Extract<Step, { kind: 'send' }>; place: Place; runId: string; values: string[]; alone: boolean }) {
  const { t } = useI18n()
  const fresh = step.parts.filter((p) => p.new)
  const again = step.parts.filter((p) => !p.new)
  const task = sum(step.parts.filter((p) => p.kind === 'task'))
  const summary = alone
    ? t('send.alone')
    : step.n === 1
      ? t('send.first', { task, rest: sum(step.parts) - task })
      : t('send.next', { fresh: sum(fresh), again: sum(again) })
  return (
    <Card lane="local" place={place} title={t('send.title', { n: step.n })} summary={summary} startOpen={step.n === 1}>
      <PartList parts={fresh} label={t('send.new')} values={values} />
      <PartList parts={again} label={t('send.again')} values={values} />
      <a href={`/api/run/${runId}/request/${step.n}`} download className="inline-block text-xs font-medium text-swap-strong underline underline-offset-4">
        {t('send.raw', { kb: (step.bytes / 1024).toFixed(1) })}
      </a>
    </Card>
  )
}

/** Same kinds in a row (four files read at once, ten earlier messages) become one line when they were sent before. */
function PartList({ parts, label, values }: { parts: Part[]; label: string; values: string[] }) {
  if (!parts.length) return null
  // What the user wrote first, the machinery last.
  const order = ['task', 'result', 'attachment', 'context', 'history', 'system', 'tools']
  const rows: Part[][] = []
  for (const p of [...parts].sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind))) {
    const same = rows.find((r) => p.kind === 'history' && r[0].kind === 'history')
    if (same) same.push(p)
    else rows.push([p])
  }
  return (
    <div>
      <p className="eyebrow mb-1.5">{label}</p>
      <ul className="divide-y divide-rule-soft rounded-md shadow-[inset_0_0_0_1px_var(--color-rule)]">
        {rows.map((r, i) => (
          <PartRow key={i} parts={r} values={values} />
        ))}
      </ul>
    </div>
  )
}

function PartRow({ parts, values }: { parts: Part[]; values: string[] }) {
  const { t } = useI18n()
  const describe = useDescribe()
  const [open, setOpen] = useState(false)
  const [p] = parts
  const name =
    p.kind === 'result'
      ? t('part.result', { tool: describe({ id: '', name: p.tool ?? '', input: p.input }) })
      : p.kind === 'tools'
        ? t('part.tools', { n: p.names?.length ?? 0 })
        : t(`part.${p.kind}`)
  const text = parts.map((x) => (x.kind === 'tools' ? pretty(x.text) : tidy(x.text))).join('\n\n')
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 px-3 py-2 text-left hover:bg-well/60">
        <span className={`min-w-0 flex-1 text-xs break-words ${p.kind === 'task' || p.kind === 'result' ? 'font-medium text-ink' : 'text-ink-2'}`}>{name}</span>
        <span className="num shrink-0 text-2xs text-ink-3">{t('send.chars', { n: sum(parts) })}</span>
        <Chevron open={open} />
      </button>
      {open ? (
        <div className="px-2 pb-2">
          <Exact>
            <Marked text={text} values={values} />
          </Exact>
          {parts.some((x) => x.chars > x.text.length) ? <p className="mt-1 px-1 text-2xs text-ink-3">{t('send.cut')}</p> : null}
        </div>
      ) : null}
    </li>
  )
}

function ReplyCard({ step, place, values, over }: { step: Extract<Step, { kind: 'reply' }>; place: Place; values: string[]; over: boolean }) {
  const { t } = useI18n()
  const describe = useDescribe()
  const live = !step.done && !over
  const what = step.calls.length ? describe(step.calls[0]) + (step.calls.length > 1 ? ` ${t('tool.more', { n: step.calls.length - 1 })}` : '') : ''
  const title = step.error ? t('reply.failed') : what ? t('reply.calls', { what }) : step.done ? t('reply.answer') : t('reply.waiting')
  return (
    <Card lane="external" place={place} live={live} title={title} summary={step.text && !step.error ? clip(step.text) : undefined} startOpen={step.n === 1 && !step.calls.length && !live}>
      {step.error ? <Exact>{step.error}</Exact> : null}
      {step.text ? (
        <Exact className="!bg-well">
          <Marked text={tidy(step.text)} values={values} />
        </Exact>
      ) : null}
      {step.calls.length ? (
        <>
          <ul className="space-y-2">
            {step.calls.map((c) => (
              <li key={c.id}>
                <p className="mb-1 text-xs font-medium">{describe(c)}</p>
                <Exact className="!bg-well">{tidy(JSON.stringify(c.input, null, 2))}</Exact>
              </li>
            ))}
          </ul>
          <p className="text-xs text-ink-2">{t('reply.note')}</p>
        </>
      ) : null}
    </Card>
  )
}

function ToolsCard({ step, place, values, over, sent }: { step: Extract<Step, { kind: 'tools' }>; place: Place; values: string[]; over: boolean; sent: boolean }) {
  const { t } = useI18n()
  const describe = useDescribe()
  const live = !over && step.runs.some((r) => !r.result) && !sent
  return (
    <LaneItem lane="local" {...place}>
      <section className={`sheet px-4 py-3 ${live ? 'working' : ''}`} aria-busy={live}>
        <h3 className="text-sm font-semibold">{t('tools.title')}</h3>
        <ul className="mt-2 divide-y divide-rule-soft rounded-md shadow-[inset_0_0_0_1px_var(--color-rule)]">
          {step.runs.map((r) => (
            <ToolRow key={r.call.id} name={describe(r.call)} line={command(r.call.input)} failed={toolFailed(r)} output={r.result ? (r.result.error ?? r.result.output ?? '') : null} values={values} />
          ))}
        </ul>
        <p className="mt-2 text-xs text-ink-2">{live ? t('tools.running') : t(sent ? 'tools.done' : 'tools.kept')}</p>
      </section>
    </LaneItem>
  )
}

function ToolRow({ name, line, failed, output, values }: { name: string; line: string | null; failed: boolean; output: string | null; values: string[] }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  return (
    <li>
      <button type="button" aria-expanded={open} disabled={output === null} onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 px-3 py-2 text-left enabled:hover:bg-well/60">
        <span className={`min-w-0 flex-1 text-xs break-words ${failed ? 'text-secret' : ''}`}>{name}</span>
        {output !== null ? <Chevron open={open} /> : null}
      </button>
      {open && output !== null ? (
        <Exact className="mx-2 mb-2">
          {line ? <span className="mb-2 block font-semibold">$ {line}</span> : null}
          {output ? <Marked text={tidy(output)} values={values} /> : t('tools.empty')}
        </Exact>
      ) : null}
    </li>
  )
}

function FinalCard({ run, values }: { run: Run; values: string[] }) {
  const { t } = useI18n()
  return (
    <section className="sheet px-4 py-4 shadow-[0_0_0_2px_var(--color-swap)]">
      <h3 className="text-sm font-semibold">{t('final.title')}</h3>
      <p className="mt-2 text-sm leading-6 break-words whitespace-pre-wrap">
        <Marked text={tidy(run.answer)} values={values} />
      </p>
      {run.changes.length ? (
        <div className="mt-4 border-t border-rule-soft pt-3">
          <p className="text-xs font-semibold">{t('final.changes')}</p>
          <ul className="mt-2 space-y-2">
            {run.changes.map((c) => (
              <li key={c.path}>
                <p className="mb-1 flex flex-wrap items-baseline gap-x-2 text-xs">
                  <span className="font-mono break-all" translate="no">
                    {c.path}
                  </span>
                  <span className="text-ink-3">{t(`change.${c.status}`)}</span>
                </p>
                {c.text ? <Exact className="!max-h-56">{c.text}</Exact> : null}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-2xs text-ink-3">{t('final.changes.note')}</p>
        </div>
      ) : null}
      {run.usage ? (
        <p className="num mt-3 text-2xs text-ink-3">{t('final.usage', { seconds: run.seconds ?? 0, input: run.usage.input, output: run.usage.output })}</p>
      ) : null}
    </section>
  )
}

/* ------------------------------------------------------------------ words */

const clip = (s: string, n = 90) => (s.length > n ? `${s.slice(0, n).trimEnd()}…` : s)

function pretty(s: string): string {
  try {
    return JSON.stringify(JSON.parse(s), null, 2)
  } catch {
    return s
  }
}

/** "파일 읽기 settings.yaml" */
function useDescribe() {
  const { t, has } = useI18n()
  return (c: Call) => {
    const name = has(`tool.${c.name}`) ? t(`tool.${c.name}` as Key) : c.name
    const found = subject(c.input)
    const about = /^(\*\*\/)?\*$/.test(found) ? t('tool.everything') : found
    return about ? `${name} · ${clip(about, 80)}` : name
  }
}
