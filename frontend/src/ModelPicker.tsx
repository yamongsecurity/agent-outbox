import type { Config } from './api'
import { useI18n } from './i18n'

/** claude-sonnet-5-6 -> Claude Sonnet 5.6; any other name stays as it is. */
const label = (id: string) => {
  const m = /^claude-([a-z]+)-(\d+)(?:-(\d+))?$/.exec(id)
  return m ? `Claude ${m[1][0].toUpperCase()}${m[1].slice(1)} ${m[2]}${m[3] ? `.${m[3]}` : ''}` : id
}

/** Which model outside gets the requests. */
export function ModelPicker({ config, model, disabled, onPick }: { config: Config; model: string; disabled: boolean; onPick: (model: string) => void }) {
  const { t } = useI18n()
  return (
    <label className="order-last flex w-full min-w-0 items-center gap-2 pt-1 pb-3 sm:order-none sm:ml-auto sm:w-auto sm:py-0">
      <span className="shrink-0 text-xs text-ink-2 sm:hidden lg:inline">{t('model.label')}</span>
      <span className="relative min-w-0 flex-1 sm:flex-none">
        <select
          value={model}
          disabled={disabled}
          aria-label={t('model.label')}
          title={disabled ? t('model.locked') : undefined}
          onChange={(e) => onPick(e.target.value)}
          className="h-9 w-full cursor-pointer appearance-none truncate rounded-md bg-sheet pr-8 pl-3 text-xs font-semibold text-ink shadow-[inset_0_0_0_1px_var(--color-rule)] hover:shadow-[inset_0_0_0_1px_var(--color-rule-strong)] disabled:cursor-not-allowed disabled:text-ink-3 sm:max-w-60"
        >
          {config.models.map((m) => (
            <option key={m} value={m}>
              {label(m) + (m === config.model && config.models.length > 1 ? ` ${t('model.default')}` : '')}
            </option>
          ))}
        </select>
        <svg aria-hidden viewBox="0 0 12 12" className="pointer-events-none absolute top-3 right-3 size-3 text-ink-3">
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </span>
    </label>
  )
}
