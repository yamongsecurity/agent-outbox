import type { Call, Change, Ledger, Mode, Part, RunEvent, RunFailure, Usage } from './api'

type ToolResult = Extract<RunEvent, { type: 'tool' }>
export type ToolRun = { call: Call; result?: ToolResult }
export type Step =
  | { kind: 'send'; n: number; bytes: number; parts: Part[] }
  | { kind: 'reply'; n: number; text: string; calls: Call[]; done: boolean; error: string | null; seconds?: number }
  | { kind: 'tools'; n: number; runs: ToolRun[] }

export type Run = {
  status: 'idle' | 'running' | 'done' | 'failed' | 'stopped'
  mode: Mode
  id: string
  model: string
  steps: Step[]
  /** Tool results by call. An agent may run a tool while the model is still talking, so a result can come before its call. */
  results: Record<string, ToolResult>
  ledger: Ledger | null
  changes: Change[]
  answer: string
  usage: Usage | null
  seconds: number | null
  failure: RunFailure | null
}
export const idle = (mode: Mode): Run => ({
  status: 'idle', mode, id: '', model: '', steps: [], results: {}, ledger: null, changes: [], answer: '', usage: null, seconds: null, failure: null,
})

export type Action = RunEvent | { type: 'begin'; mode: Mode } | { type: 'stop' } | { type: 'fail'; message: string }

const failed = (status: string) => status === 'error'

export function reduce(run: Run, e: Action): Run {
  const patch = (kind: Step['kind'], n: number, change: (s: never) => Step) => run.steps.map((s) => (s.kind === kind && s.n === n ? change(s as never) : s))
  switch (e.type) {
    case 'begin':
      return { ...idle(e.mode), status: 'running' }
    case 'started':
      return { ...run, id: e.id, model: e.model, ledger: e.ledger }
    case 'request':
      return {
        ...run,
        ledger: e.ledger,
        steps: [
          ...run.steps,
          { kind: 'send', n: e.n, bytes: e.bytes, parts: e.parts },
          { kind: 'reply', n: e.n, text: '', calls: [], done: false, error: null },
        ],
      }
    case 'delta':
      return { ...run, steps: patch('reply', e.n, (s: Extract<Step, { kind: 'reply' }>) => ({ ...s, text: s.text + e.text })) }
    case 'reply': {
      const steps = patch('reply', e.n, (s: Extract<Step, { kind: 'reply' }>) => ({ ...s, text: e.text, calls: e.calls, done: true, error: e.error, seconds: e.seconds }))
      return { ...run, steps: e.calls.length ? [...steps, { kind: 'tools', n: e.n, runs: e.calls.map((call) => ({ call, result: run.results[call.id] })) }] : steps }
    }
    case 'tool':
      return {
        ...run,
        results: { ...run.results, [e.id]: e },
        steps: run.steps.map((s) => (s.kind === 'tools' ? { ...s, runs: s.runs.map((r) => (r.call.id === e.id ? { ...r, result: e } : r)) } : s)),
      }
    case 'changes':
      return { ...run, changes: e.files }
    case 'done':
      return { ...run, status: e.error ? 'failed' : 'done', failure: e.error, answer: e.answer, usage: e.usage, seconds: e.seconds, ledger: e.ledger }
    case 'stop':
      return run.status === 'running' ? { ...run, status: 'stopped' } : run
    case 'fail':
      return run.status === 'running' ? { ...run, status: 'failed', failure: { code: e.message, detail: '' } } : run
    default:
      return run
  }
}

export const toolFailed = (r: ToolRun) => !!r.result && failed(r.result.status)

/** What a call is about: a file, a pattern, or for a command the model's own words for it. */
export function subject(input: unknown): string {
  if (typeof input !== 'object' || input === null) return ''
  const i = input as Record<string, unknown>
  const value = i.filePath ?? i.description ?? i.command ?? i.pattern ?? i.path
  return typeof value === 'string' ? tidy(value).replace(/^\.?$/, '*') : ''
}
/** The agent works on copies in a temporary folder; its path means nothing to the reader. */
export const tidy = (s: string) => s.replace(/\/work\/run-[0-9a-f]+\/files\/?/g, '')
/** The command line itself, shown above its output. */
export const command = (input: unknown) => {
  const line = (input as Record<string, unknown> | null)?.command
  return typeof line === 'string' ? tidy(line) : null
}
