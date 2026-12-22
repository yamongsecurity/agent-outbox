import { useRef, useState, type DragEvent, type ReactNode } from 'react'
import { deleteFile, uploadFile, type Example, type FileInfo } from './api'
import { useI18n, type Key } from './i18n'
import { Button, Chevron, Exact } from './ui'

/** The files of a bundled example. */
export function Files({ example }: { example: Example }) {
  const { t } = useI18n()
  return (
    <div className="min-w-0">
      <p className="mb-2 text-sm font-semibold">{t('setup.files')}</p>
      <FileList>
        {example.files.map((f) => (
          <FileRow key={f.path} file={f} />
        ))}
      </FileList>
      <p className="mt-3 text-sm text-ink-2">{example.look}</p>
    </div>
  )
}

/** The `my-files` folder: add files from this page, look at them, take them out again. */
export function MyFiles({ example, disabled, onChange }: { example: Example; disabled: boolean; onChange: () => Promise<void> }) {
  const { t, has } = useI18n()
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [over, setOver] = useState(false)
  const [taken, setTaken] = useState<File[]>([])
  const [failed, setFailed] = useState<{ name: string; code: string }[]>([])
  const [done, setDone] = useState('')
  const locked = disabled || busy
  const reason = (code: string) => (has(`file.err.${code}`) ? t(`file.err.${code}` as Key) : t('file.err.other'))

  const upload = async (files: File[], replace = false) => {
    if (!files.length || locked) return
    setBusy(true)
    setDone('')
    const exists: File[] = []
    const errors: typeof failed = []
    let saved = 0
    for (const file of files) {
      try {
        await uploadFile(file, replace)
        saved += 1
      } catch (e) {
        // A dropped folder looks like a file until it is read; that ends up here as well.
        if ((e as Error).message === 'exists') exists.push(file)
        else errors.push({ name: file.name, code: (e as Error).message })
      }
    }
    await onChange()
    setTaken(exists)
    setFailed(errors)
    setDone(saved ? t('file.added', { n: saved }) : '')
    setBusy(false)
  }
  const remove = async (name: string) => {
    setBusy(true)
    setDone('')
    setTaken([])
    try {
      await deleteFile(name)
      setFailed([])
    } catch (e) {
      setFailed([{ name, code: (e as Error).message }])
    }
    await onChange()
    setBusy(false)
  }
  const drag = (e: DragEvent, on: boolean) => {
    if (!e.dataTransfer.types.includes('Files')) return
    e.preventDefault()
    setOver(on && !locked)
  }

  return (
    <div className="min-w-0">
      <p className="mb-2 text-sm font-semibold">{t('setup.files')}</p>
      <div
        onDragEnter={(e) => drag(e, true)}
        onDragOver={(e) => drag(e, true)}
        onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setOver(false)}
        onDrop={(e) => {
          drag(e, false)
          void upload(Array.from(e.dataTransfer.files))
        }}
        className={`flex flex-wrap items-center gap-x-4 gap-y-2 rounded-md border border-dashed px-4 py-3 ${over ? 'border-swap bg-swap-wash' : 'border-rule-strong bg-well/40'}`}
      >
        <input
          ref={input}
          type="file"
          multiple
          hidden
          onChange={(e) => {
            const files = Array.from(e.target.files ?? [])
            e.target.value = '' // so that picking the same file again counts as a change
            void upload(files)
          }}
        />
        <Button disabled={locked} onClick={() => input.current?.click()}>
          {t(busy ? 'file.busy' : 'file.add')}
        </Button>
        <p className="min-w-0 flex-1 basis-44 text-xs text-ink-2">{t('file.hint')}</p>
      </div>

      <div aria-live="polite" className="text-xs">
        {done ? <p className="mt-2 text-ink-2">{done}</p> : null}
        {taken.length ? (
          <div className="mt-2 rounded-md bg-caution-wash px-3 py-2 text-caution">
            <p className="break-words">{t('file.exists', { files: taken.map((f) => f.name).join(', ') })}</p>
            <div className="mt-1 -ml-3">
              <Button variant="ghost" disabled={locked} onClick={() => void upload(taken, true)}>
                {t('file.replace')}
              </Button>
              <Button variant="ghost" onClick={() => setTaken([])}>
                {t('file.keep')}
              </Button>
            </div>
          </div>
        ) : null}
        {failed.map((f) => (
          <p key={f.name} className="mt-2 break-words text-secret">
            {f.name}: {reason(f.code)}
          </p>
        ))}
      </div>

      <div className="mt-3">
        {example.files.length ? (
          <FileList>
            {example.files.map((f) => (
              <FileRow key={f.path} file={f} onDelete={locked ? undefined : () => void remove(f.path)} deletable />
            ))}
          </FileList>
        ) : (
          <p className="text-sm text-ink-2">{t('setup.mine.empty')}</p>
        )}
      </div>
      {example.skipped?.length ? <p className="mt-2 text-xs break-words text-caution">{t('setup.mine.skipped', { files: example.skipped.join(', ') })}</p> : null}
      <p className="mt-3 text-sm text-ink-2">{t('setup.mine.look')}</p>
    </div>
  )
}

function FileList({ children }: { children: ReactNode }) {
  return <ul className="divide-y divide-rule-soft rounded-md shadow-[inset_0_0_0_1px_var(--color-rule)]">{children}</ul>
}

function FileRow({ file, deletable = false, onDelete }: { file: FileInfo; deletable?: boolean; onDelete?: () => void }) {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [asking, setAsking] = useState(false)
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-center gap-3 px-3.5 py-2 text-left hover:bg-well/60">
        <span className="min-w-0 flex-1 truncate font-mono text-xs" translate="no">
          {file.path}
        </span>
        <span className="num shrink-0 text-2xs text-ink-3">{file.text === null ? t('file.nottext') : t('send.chars', { n: file.chars })}</span>
        <Chevron open={open} />
      </button>
      {open ? (
        <div className="mx-2 mb-2">
          <Exact className="!max-h-56">{file.text ?? t('setup.binary')}</Exact>
          {deletable ? (
            <div className="mt-1 flex flex-wrap items-center justify-end">
              {asking ? (
                <>
                  <span className="mr-1 text-xs text-ink-2">{t('file.delete.ask')}</span>
                  <Button variant="ghost" className="!text-secret" disabled={!onDelete} onClick={onDelete}>
                    {t('file.delete.yes')}
                  </Button>
                  <Button variant="ghost" onClick={() => setAsking(false)}>
                    {t('file.delete.no')}
                  </Button>
                </>
              ) : (
                <Button variant="ghost" disabled={!onDelete} onClick={() => setAsking(true)}>
                  {t('file.delete')}
                </Button>
              )}
            </div>
          ) : null}
        </div>
      ) : null}
    </li>
  )
}
