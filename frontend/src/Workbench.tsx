import { useQuery } from '@tanstack/react-query'
import {
  Braces, ChevronDown, ChevronUp, Clipboard, FlaskConical, Play, Plus, RotateCcw,
  SlidersHorizontal, Square, Trash2,
} from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { z } from 'zod/mini'
import { type Experiment, type Message, type Model, type Parameter, type Run, type Selection, request } from './api'

const ResponseMarkdown = lazy(() => import('./ResponseMarkdown'))

export type Draft = { name: string; messages: Message[] }
export const freshDraft = (): Draft => ({
  name: '',
  messages: [{ role: 'system', content: '' }, { role: 'user', content: '' }],
})
export const freshSelection: Selection = { provider: 'mock', model: 'mock-echo', parameters: {} }

const numberOptions: Record<string, { label: string; help: string; min: number; max: number; step: number }> = {
  temperature: { label: 'Temperature', help: 'Lower values concentrate probability on higher-scoring tokens.', min: 0, max: 2, step: 0.1 },
  top_p: { label: 'Top P', help: 'Keep candidates up to this cumulative probability.', min: 0, max: 1, step: 0.01 },
  top_k: { label: 'Top K', help: 'Limit sampling to this many candidate tokens.', min: 1, max: 1000, step: 1 },
  max_output_tokens: { label: 'Max output tokens', help: 'Cap the amount of text the model can generate.', min: 1, max: 4096, step: 1 },
  frequency_penalty: { label: 'Frequency penalty', help: 'Adjust the likelihood of repeating tokens based on how often they appeared.', min: -2, max: 2, step: 0.1 },
  presence_penalty: { label: 'Presence penalty', help: 'Adjust the likelihood of selecting tokens that have already appeared.', min: -2, max: 2, step: 0.1 },
}
const messagesSchema = z.array(z.object({
  role: z.enum(['system', 'user', 'assistant']),
  content: z.string().check(z.maxLength(8000)),
})).check(z.maxLength(20))

export function validateDraft(draft: Draft) {
  // The initial system message is optional. Empty additional messages are treated as placeholders.
  const result = messagesSchema.safeParse(draft.messages.filter((message) => message.content.trim()))
  if (!result.success) throw new Error('Use up to 20 messages with at most 8,000 characters each.')
  if (!result.data.some((message) => message.role === 'user')) throw new Error('Enter a user message before running.')
  if (result.data.reduce((sum, message) => sum + message.content.length, 0) > 32000) {
    throw new Error('The conversation exceeds 32,000 characters.')
  }
  return { name: draft.name.trim() || 'Untitled experiment', messages: result.data }
}

export function Alert({ message }: { message: string }) {
  return <p className="alert" role="alert">{message}</p>
}

export function Empty({ icon, title, text }: { icon: React.ReactNode; title: string; text: string }) {
  return <div className="empty"><span className="empty-icon">{icon}</span><strong>{title}</strong><p>{text}</p></div>
}

export function ModelPicker({ selection, onChange, disabled, title = 'Model settings' }: {
  selection: Selection; onChange: (next: Selection) => void; disabled?: boolean; title?: string
}) {
  const providers = useQuery({ queryKey: ['providers'], queryFn: () => request<string[]>('/providers') })
  const models = useQuery({
    queryKey: ['models', selection.provider],
    queryFn: () => request<Model[]>(`/providers/${encodeURIComponent(selection.provider)}/models`),
    enabled: Boolean(selection.provider),
  })
  const current = models.data?.find((model) => model.id === selection.model) ?? models.data?.[0]
  const defaults = current?.parameter_defaults ?? {}
  const modelId = current?.id ?? selection.model
  const [expanded, setExpanded] = useState(false)
  const update = (name: string, value?: Parameter) => {
    const parameters = modelId === selection.model ? { ...selection.parameters } : {}
    if (value === undefined) delete parameters[name]
    else parameters[name] = value
    onChange({ ...selection, model: modelId, parameters })
  }
  return <section className="panel model-panel">
    <div className="panel-head"><SlidersHorizontal size={17} /><h2>{title}</h2></div>
    <fieldset disabled={disabled} className="panel-body stack">
      {providers.error && <Alert message={providers.error.message} />}
      {models.error && <Alert message={models.error.message} />}
      <label>Provider<select value={selection.provider} onChange={(event) => onChange({ provider: event.target.value, model: '', parameters: {} })}>
        {(providers.data ?? [selection.provider]).map((provider) => <option key={provider} value={provider}>{provider === 'mock' ? 'Mock provider' : provider === 'openai' ? 'OpenAI' : 'Ollama'}</option>)}
      </select></label>
      <label>Model<select value={modelId} onChange={(event) => onChange({ ...selection, model: event.target.value, parameters: {} })}>
        {models.data?.map((model) => <option key={model.id} value={model.id}>{model.name}</option>)}
        {!models.data?.length && <option value={modelId}>{models.isPending ? 'Loading models…' : 'No models available'}</option>}
      </select></label>
      {current?.simulated && <span className="pill"><FlaskConical size={13} /> Simulated responses</span>}
      <div className="parameter-header"><h3>Generation parameters</h3><button className="icon-button" title="Reset parameters" aria-label="Reset parameters" type="button" onClick={() => onChange({ ...selection, model: modelId, parameters: {} })}><RotateCcw size={15} /></button></div>
      {Object.entries(defaults).map(([name, fallback]) => {
        const option = numberOptions[name]
        const value = modelId === selection.model ? selection.parameters[name] ?? fallback : fallback
        if (name === 'stop' && Array.isArray(value)) return <label key={name} title="Stop generation when any listed text appears.">Stop sequences<input placeholder="Comma-separated text" defaultValue={value.join(',')} key={`${modelId}-${value.join(',')}`} onBlur={(event) => update(name, event.target.value.split(',').map((item) => item.trim()).filter(Boolean))} /></label>
        if (!option || typeof value !== 'number') return null
        return <label key={name} title={option.help}>{option.label}<input type="number" min={option.min} max={option.max} step={option.step === 1 ? 1 : 'any'} value={value}
          onChange={(event) => update(name, event.target.value === '' ? undefined : event.target.valueAsNumber)} /></label>
      })}
      {current && <><button className="text-button" type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
        {expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />} Parameter compatibility
      </button>{expanded && <p className="muted">Unavailable for {current.name}: {[
        ...Object.entries(numberOptions).filter(([name]) => !(name in defaults)).map(([, option]) => option.label),
        ...(!('stop' in defaults) ? ['Stop sequences'] : []),
      ].join(', ') || 'none'}.</p>}</>}
    </fieldset>
  </section>
}

export function effectiveSelection(selection: Selection, models: Model[] | undefined): Selection {
  const selected = models?.find((model) => model.id === selection.model) ?? models?.[0]
  if (!selected) throw new Error('Select an available model.')
  const candidate = selected.id === selection.model ? selection.parameters : {}
  for (const [name, value] of Object.entries(candidate)) {
    const rule = numberOptions[name]
    if (name === 'top_p' && value === 0) throw new Error('Top P must be greater than zero.')
    if (rule && (typeof value !== 'number' || !Number.isFinite(value) || value < rule.min || value > rule.max || (rule.step === 1 && !Number.isInteger(value)))) {
      throw new Error(`${rule.label} must be between ${rule.min} and ${rule.max}.`)
    }
    if (name === 'stop' && Array.isArray(value) && (value.length > 4 || value.some((stop) => stop.length > 128))) {
      throw new Error('Use up to four stop sequences of at most 128 characters each.')
    }
  }
  return { ...selection, model: selected.id, parameters: candidate }
}

export function PromptEditor({ draft, onChange, busy, onRun, onStop, onClear, compare = false }: {
  draft: Draft; onChange: (draft: Draft) => void; busy: boolean; onRun: () => void; onStop?: () => void; onClear?: () => void; compare?: boolean
}) {
  const changeMessages = (messages: Message[]) => onChange({ ...draft, messages })
  const patchMessage = (index: number, next: Message) => changeMessages(draft.messages.map((message, position) => position === index ? next : message))
  const move = (index: number, shift: number) => {
    const messages = [...draft.messages]
    ;[messages[index], messages[index + shift]] = [messages[index + shift], messages[index]]
    changeMessages(messages)
  }
  return <section className="panel prompt-panel">
    <div className="panel-head"><Braces size={17} /><h2>Prompt editor</h2>
      {onClear && <button type="button" className="text-button push" disabled={busy} onClick={onClear}>Clear</button>}
    </div>
    <form onSubmit={(event) => { event.preventDefault(); onRun() }}>
      <fieldset disabled={busy} className="panel-body stack">
        <label>Experiment name<input placeholder="Untitled experiment" value={draft.name} maxLength={120}
          onChange={(event) => onChange({ ...draft, name: event.target.value })} /></label>
        <div className="message-list">
          {draft.messages.map((message, index) => <div className="message" key={index}>
            <div className="message-head">
              <label><span className="sr-only">Message {index + 1} role</span><select value={message.role}
                onChange={(event) => patchMessage(index, { ...message, role: event.target.value as Message['role'] })}>
                <option value="system">System</option><option value="user">User</option><option value="assistant">Assistant</option>
              </select></label>
              <div className="message-order">
                <button type="button" className="icon-button" title="Move message up" aria-label={`Move message ${index + 1} up`} disabled={index === 0} onClick={() => move(index, -1)}><ChevronUp size={15} /></button>
                <button type="button" className="icon-button" title="Move message down" aria-label={`Move message ${index + 1} down`} disabled={index === draft.messages.length - 1} onClick={() => move(index, 1)}><ChevronDown size={15} /></button>
                <button type="button" className="icon-button" title="Remove message" aria-label={`Remove message ${index + 1}`} onClick={() => changeMessages(draft.messages.filter((_, position) => position !== index))}><Trash2 size={14} /></button>
              </div>
            </div>
            <textarea aria-label={`${message.role} message ${index + 1}`} rows={message.role === 'system' ? 3 : 5}
              placeholder={message.role === 'system' ? 'Set the model’s role or give it instructions…' : 'Write a message…'}
              value={message.content} maxLength={8000} onChange={(event) => patchMessage(index, { ...message, content: event.target.value })} />
          </div>)}
        </div>
        <button type="button" className="secondary self-start" disabled={draft.messages.length >= 20} onClick={() => changeMessages([...draft.messages, { role: 'user', content: '' }])}><Plus size={16} /> Add message</button>
      </fieldset>
      <div className="panel-foot">
        {busy && onStop
          ? <button type="button" className="secondary" onClick={onStop}><Square size={15} /> Stop generation</button>
          : <button type="submit" className="primary" disabled={busy}><Play size={16} /> {busy ? 'Comparing…' : compare ? 'Run comparison' : 'Run prompt'}</button>}
      </div>
    </form>
  </section>
}

export const tokens = (value: number | null | undefined) => value == null ? '—' : value.toLocaleString()
export const duration = (value: number | null | undefined) => value == null ? '—' : value < 1000 ? `${value.toFixed(1)} ms` : `${(value / 1000).toFixed(2)} s`
export const cost = (value: string | undefined | null) => value == null ? '—' : `$${Number(value).toFixed(Number(value) === 0 ? 2 : 8).replace(/(\.\d{2,}?)0+$/, '$1')}`

export function HighlightedJson({ value }: { value: unknown }) {
  const text = JSON.stringify(value, null, 2)
  return <pre><code>{text.split(/("(?:[^"\\]|\\.)*"|\b(?:true|false|null)\b|-?\d+(?:\.\d+)?)/g).map((piece, index) =>
    <span key={index} className={piece.startsWith('"') ? 'json-string' : /^(?:-?\d|true|false|null)/.test(piece) ? 'json-value' : undefined}>{piece}</span>,
  )}</code></pre>
}

export function ResultPanel({ experiment, live, busy, title = 'Response', onCopy }: {
  experiment?: Experiment; live?: string; busy?: boolean; title?: string; onCopy: (text: string) => void
}) {
  const [raw, setRaw] = useState(false)
  const run: Run | undefined = experiment?.runs[0]
  const text = run?.response ?? live
  const hasResponse = Boolean(text || run || busy)
  return <section className="panel result-panel">
    <div className="panel-head"><FlaskConical size={17} /><h2>{title}</h2>
      {text && <button type="button" className="icon-button push" title="Copy response" aria-label="Copy response" onClick={() => onCopy(text)}><Clipboard size={16} /></button>}
    </div>
    <div className="result-toolbar" aria-label="Response view">
      <button type="button" className={!raw ? 'selected' : ''} aria-pressed={!raw} onClick={() => setRaw(false)}>Preview</button>
      <button type="button" className={raw ? 'selected' : ''} aria-pressed={raw} onClick={() => setRaw(true)}>Raw JSON</button>
      {run && <span className={`status ${run.status}`}>{run.status}</span>}
      {busy && <span className="status streaming">Streaming</span>}
    </div>
    <div className="response-body" aria-busy={Boolean(busy)}>
      {!hasResponse && <Empty icon={<Braces size={24} />} title="No response yet" text="Run a prompt to see the response and execution metrics." />}
      {busy && !text && <p role="status" className="muted">Waiting for the first response…</p>}
      {run?.error && <Alert message={run.error} />}
      {raw && run && <HighlightedJson value={run} />}
      {(!raw || !run) && text && <div className="markdown"><Suspense fallback={<p className="muted">Formatting response…</p>}><ResponseMarkdown text={text} /></Suspense></div>}
    </div>
    <dl className="metrics">
      <div><dt>Input</dt><dd>{tokens(run?.input_tokens)}</dd></div>
      <div><dt>Output</dt><dd>{tokens(run?.output_tokens)}</dd></div>
      <div><dt>Total</dt><dd>{tokens(run?.total_tokens)}</dd></div>
      <div><dt>Latency</dt><dd>{duration(run?.duration_ms)}</dd></div>
      <div><dt>First text</dt><dd>{duration(run?.first_text_ms)}</dd></div>
      <div><dt>Est. API cost</dt><dd>{cost(run?.estimated_cost_usd)}</dd></div>
    </dl>
    {run && (run.usage_source || run.cost_source) && <p className="metric-source">
      {run.usage_source === 'simulated' ? 'Simulated token counts' : run.usage_source === 'provider' ? 'Provider-reported usage' : 'Usage unavailable'}
      {run.cost_source === 'local' ? ' · Local model, no external API fee' : ''}
    </p>}
  </section>
}
