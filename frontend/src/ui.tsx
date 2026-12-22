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
