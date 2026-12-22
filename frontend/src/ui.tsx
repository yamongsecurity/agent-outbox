import type { ButtonHTMLAttributes, ReactNode } from 'react'

type Variant = 'primary' | 'quiet' | 'ghost'

export function Button({ variant = 'quiet', className = '', ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  const styles: Record<Variant, string> = {
    primary: 'bg-swap text-sheet hover:bg-swap-strong disabled:bg-well-2 disabled:text-ink-3 h-11 px-5 text-sm font-semibold',
    quiet:
      'bg-sheet text-ink shadow-[0_0_0_1px_var(--color-rule)] hover:shadow-[0_0_0_1px_var(--color-rule-strong)] disabled:text-ink-4 disabled:hover:shadow-[0_0_0_1px_var(--color-rule)] h-11 px-5 text-sm font-medium',
    ghost: 'text-ink-2 hover:text-ink hover:bg-well h-9 px-3 text-xs font-medium',
  }
  return <button type="button" className={`press inline-flex items-center justify-center gap-1.5 rounded-md whitespace-nowrap ${styles[variant]} ${className}`} {...props} />
}

export function PageTitle({ title, children }: { title: string; children: ReactNode }) {
  return (
    <header className="mb-10 max-w-3xl">
      <h1 className="text-2xl font-bold tracking-[-0.02em] md:text-[34px] md:leading-[44px]">{title}</h1>
      <p className="mt-3 text-base text-ink-2">{children}</p>
    </header>
  )
}

/** File contents, commands, model text: shown exactly, never translated by the browser. */
export function Exact({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <pre translate="no" tabIndex={0} className={`max-h-80 overflow-auto rounded-md bg-well/60 px-3 py-2 font-mono text-xs whitespace-pre-wrap break-words text-ink ${className}`}>
      {children}
    </pre>
  )
}

/** `text` with every sensitive-looking value marked. */
export function Marked({ text, values }: { text: string; values: string[] }) {
  const terms = Array.from(new Set(values.filter((v) => v.length > 1))).sort((a, b) => b.length - a.length)
  if (!terms.length) return <>{text}</>
  const re = new RegExp(`(${terms.map((v) => v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'g')
  // With one capture group, `split` puts the matches at the odd positions.
  return <>{text.split(re).map((part, i) => (i % 2 ? <mark key={i} className="mark-src">{part}</mark> : part))}</>
}

/** An answer as people read it. Models write Markdown; this covers the headings, bold text and tables they use most. */
export function Prose({ text, values }: { text: string; values: string[] }) {
  const inline = (line: string) =>
    line.split(/\*\*(.+?)\*\*/g).map((part, i) => {
      const words = <Marked key={i} text={part.replace(/`([^`]+)`/g, '$1')} values={values} />
      return i % 2 ? <strong key={i} className="font-semibold">{words}</strong> : words
    })
  const blocks: (string | string[])[] = []
  for (const line of text.split('\n')) {
    const last = blocks[blocks.length - 1]
    if (!/^\s*\|.*\|\s*$/.test(line)) blocks.push(line)
    else if (Array.isArray(last)) last.push(line)
    else blocks.push([line])
  }
  return (
    <div className="text-sm leading-6 break-words">
      {blocks.map((block, i) => {
        if (Array.isArray(block)) {
          const rows = block.filter((row) => !/^[\s|:-]+$/.test(row)).map((row) => row.trim().slice(1, -1).split('|'))
          return (
            <div key={i} className="my-1 overflow-x-auto">
              <table className="text-xs">
                <tbody>
                  {rows.map((cells, r) => (
                    <tr key={r} className={`border-b border-rule-soft ${r ? '' : 'font-semibold'}`}>
                      {cells.map((cell, c) => <td key={c} className="py-1.5 pr-4 align-top">{inline(cell.trim())}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        }
        const heading = /^#{1,6}\s+(.*)$/.exec(block)
        if (heading) return <p key={i} className="mt-2 font-semibold first:mt-0">{inline(heading[1])}</p>
        return <p key={i} className="min-h-3 whitespace-pre-wrap">{inline(block.replace(/^>\s?/, ''))}</p>
      })}
    </div>
  )
}
/** The same marks taken out, for a one-line preview. */
export const unmark = (s: string) => s.replace(/^\s*(?:#{1,6}|>)\s+/gm, '').replace(/\*\*|`/g, '')

export function Chevron({ open }: { open: boolean }) {
  return (
    <svg aria-hidden viewBox="0 0 12 12" className={`size-3 shrink-0 text-ink-3 transition-transform duration-200 ${open ? 'rotate-180' : ''}`}>
      <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Notice({ tone, title, children }: { tone: 'error' | 'caution'; title: string; children?: ReactNode }) {
  return (
    <div role="alert" className={`rounded-lg px-4 py-3 text-sm ${tone === 'error' ? 'bg-secret-wash text-secret' : 'bg-caution-wash text-caution'}`}>
      <p className="font-semibold">{title}</p>
      {children}
    </div>
  )
}
