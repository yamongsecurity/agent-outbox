export type FileInfo = { path: string; chars: number; text: string | null }
export type Example = { id: string; title: string | null; task: string; look: string | null; files: FileInfo[]; skipped?: string[] }
export type Config = { provider: string; model: string; models: string[]; missing: 'api_key' | 'base_url' | 'model' | null; destination: string; max_requests: number }

export type PartKind = 'task' | 'system' | 'tools' | 'result' | 'history' | 'context' | 'attachment'
export type Part = {
  kind: PartKind
  chars: number
  new: boolean
  text: string
  tool: string | null
  input: unknown
  call_id: string | null
  names: string[] | null
}
export type Call = { id: string; name: string; input: unknown }
export type ValueType = 'secret' | 'email' | 'resident' | 'card' | 'phone' | 'money' | 'name' | 'account' | 'private'
export type Ledger = {
  typed_chars: number
  total_chars: number
  total_bytes: number
  requests: number
  files: { path: string; chars: number; share: number; named: boolean }[]
  values: { type: ValueType; value: string; typed: boolean; path: string | null }[]
}
export type Usage = { input: number; output: number; cached: number }
export type Change = { path: string; status: 'created' | 'modified' | 'deleted'; text?: string | null }
export type RunFailure = { code: string; detail: string }
export type Mode = 'agent' | 'chat'

export type RunEvent =
  | { type: 'started'; id: string; mode: Mode; model: string; ledger: Ledger }
  | { type: 'request'; n: number; model: string; bytes: number; parts: Part[]; ledger: Ledger }
  | { type: 'delta'; n: number; text: string }
  | { type: 'reply'; n: number; text: string; calls: Call[]; error: string | null; usage?: Usage; seconds: number }
  | { type: 'tool'; id: string; tool: string; status: string; input: unknown; output: string | null; error: string | null }
  | { type: 'changes'; files: Change[] }
  | { type: 'done'; error: RunFailure | null; answer: string; usage: Usage; seconds: number; ledger: Ledger }
  | { type: 'ping' }

async function json<T>(url: string): Promise<T> {
  const res = await fetch(url)
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `HTTP ${res.status}`)
  return res.json()
}
export const getConfig = () => json<Config>('/api/config')
export const getExamples = (lang: string) => json<Example[]>(`/api/examples?lang=${lang}`)

async function change(method: 'PUT' | 'DELETE', name: string, query = '', body?: File) {
  const res = await fetch(`/api/files/${name.split('/').map(encodeURIComponent).join('/')}${query}`, { method, body })
  if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? `HTTP ${res.status}`)
}
export const uploadFile = (file: File, replace: boolean) => change('PUT', file.name, replace ? '?replace=true' : '', file)
export const deleteFile = (name: string) => change('DELETE', name)

export async function startRun(body: { source: string; lang: string; mode: Mode; task: string; model: string }, onEvent: (e: RunEvent) => void, signal: AbortSignal) {
  const res = await fetch('/api/run', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body), signal })
  if (!res.ok || !res.body) throw new Error((await res.json().catch(() => null))?.detail ?? `HTTP ${res.status}`)
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    const lines = (buffer + value).split('\n')
    buffer = lines.pop()!
    for (const line of lines) if (line) onEvent(JSON.parse(line) as RunEvent)
  }
}
