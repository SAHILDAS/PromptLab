import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Braces, CheckCircle2, CircleAlert, Clipboard, Play, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { type Model, type Selection, type StructuredResult, type ValidationResult, request } from './api'
import { Alert, Empty, HighlightedJson, ModelPicker, effectiveSelection, freshSelection } from './Workbench'

function objectSchema(properties: Record<string, object>) {
  return { type: 'object', properties, required: Object.keys(properties), additionalProperties: false }
}

const stringField = { type: 'string', minLength: 1 }
const presets = {
  Employee: {
    schema: objectSchema({ name: stringField, department: stringField, active: { type: 'boolean' } }),
    prompt: 'Create an employee record for Avery Chen. Avery works in Operations and is active.',
  },
  Product: {
    schema: objectSchema({ name: stringField, price: { type: 'number', minimum: 0 }, in_stock: { type: 'boolean' } }),
    prompt: 'Extract the product record: the Studio notebook costs 12.50 and is in stock.',
  },
  Sentiment: {
    schema: objectSchema({ label: { enum: ['positive', 'negative', 'mixed'] }, confidence: { type: 'number', minimum: 0, maximum: 1 } }),
    prompt: 'Classify the sentiment: setup was easy, but the app was slow.',
  },
  Resume: {
    schema: objectSchema({ name: stringField, skills: { type: 'array', items: stringField, minItems: 1 }, years_experience: { type: 'integer', minimum: 0 } }),
    prompt: 'Extract a resume summary: Amira Patel has 4 years of experience and works with Python and SQL.',
  },
  Invoice: {
    schema: objectSchema({ invoice_id: stringField, currency: { enum: ['USD', 'EUR', 'GBP'] }, total: { type: 'number', minimum: 0 } }),
    prompt: 'Extract invoice INV-42. The payable total is 40.00 USD.',
  },
}

export function parseSchema(text: string): Record<string, unknown> {
  let parsed: unknown
  try { parsed = JSON.parse(text) } catch { throw new Error('Enter a valid JSON Schema document.') }
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Enter a JSON Schema object.')
  return parsed as Record<string, unknown>
}

export function ValidationDetails({ validation }: { validation: ValidationResult }) {
  return <div className="stack validation-details">
    {validation.valid
      ? <p className="validation-state valid"><CheckCircle2 size={17} /> Valid against schema</p>
      : <><p className="validation-state invalid"><CircleAlert size={17} /> Validation failed</p>
        <ul className="issue-list">{validation.issues.map((issue, index) => <li key={index}>
          <code>{issue.path}</code><span>{issue.message}</span>
        </li>)}</ul></>}
    {(validation.valid || validation.document !== null) && <HighlightedJson value={validation.document} />}
  </div>
}

export function Structured({ copy }: { copy: (text: string) => void }) {
  const cache = useQueryClient()
  const [selection, setSelection] = useState<Selection>(freshSelection)
  const [preset, setPreset] = useState<keyof typeof presets | 'Custom'>('Employee')
  const [schema, setSchema] = useState(JSON.stringify(presets.Employee.schema, null, 2))
  const [prompt, setPrompt] = useState(presets.Employee.prompt)
  const [candidate, setCandidate] = useState('')
  const [validateOnly, setValidateOnly] = useState(false)
  const [retries, setRetries] = useState(0)
  const [native, setNative] = useState(true)
  const [attempt, setAttempt] = useState(0)
  const config = useQuery({
    queryKey: ['structured-config'],
    queryFn: () => request<{ max_correction_retries: number }>('/structured-output/config'),
  })
  const generate = useMutation({
    mutationFn: async () => {
      const json_schema = parseSchema(schema)
      const models = await cache.fetchQuery({
        queryKey: ['models', selection.provider],
        queryFn: () => request<Model[]>(`/providers/${encodeURIComponent(selection.provider)}/models`),
        staleTime: 15000,
      })
      return request<StructuredResult>('/structured-output', 'POST', {
        selection: effectiveSelection(selection, models), prompt, json_schema,
        correction_retries: retries, prefer_native: native,
      })
    },
    onSuccess: (result) => {
      setAttempt(result.attempts.length - 1)
      void cache.invalidateQueries({ queryKey: ['history'] })
      void cache.invalidateQueries({ queryKey: ['analytics'] })
    },
  })
  const validate = useMutation({
    mutationFn: () => request<ValidationResult>('/structured-output/validate', 'POST', {
      json_schema: parseSchema(schema), response: candidate,
    }),
  })
  const current = generate.data?.attempts[attempt]
  const result = validateOnly ? validate.data : current?.validation
  const raw = validateOnly ? candidate : current?.experiment.runs[0]?.response
  const error = validateOnly ? validate.error : generate.error
  const pending = generate.isPending || validate.isPending
  return <div className="feature-grid">
    <div className="stack">
      {!validateOnly && <ModelPicker selection={selection} onChange={setSelection} disabled={pending} />}
      <section className="panel">
        <div className="panel-head"><Braces size={18} /><h2>JSON Schema</h2></div>
        <div className="panel-body stack">
          <label>Schema preset<select disabled={pending} value={preset} onChange={(event) => {
            const name = event.target.value as typeof preset
            validate.reset()
            setPreset(name)
            if (name !== 'Custom') { setSchema(JSON.stringify(presets[name].schema, null, 2)); setPrompt(presets[name].prompt) }
          }}>
            {Object.keys(presets).map((name) => <option key={name}>{name}</option>)}<option>Custom</option>
          </select></label>
          <label>Schema document<textarea spellCheck={false} rows={13} disabled={pending} value={schema} onChange={(event) => { validate.reset(); setPreset('Custom'); setSchema(event.target.value) }} /></label>
        </div>
      </section>
    </div>
    <div className="stack">
      <form className="panel" onSubmit={(event) => {
        event.preventDefault()
        if (validateOnly) validate.mutate()
        else if (selection.provider !== 'openai' || window.confirm(`Send up to ${retries + 1} requests to OpenAI? API charges may apply.`)) generate.mutate()
      }}>
        <div className="panel-head"><ShieldCheck size={18} /><h2>Structured request</h2></div>
        <div className="result-toolbar" aria-label="Structured output mode">
          <button type="button" className={!validateOnly ? 'selected' : ''} aria-pressed={!validateOnly} disabled={pending} onClick={() => setValidateOnly(false)}>Generate JSON</button>
          <button type="button" className={validateOnly ? 'selected' : ''} aria-pressed={validateOnly} disabled={pending} onClick={() => setValidateOnly(true)}>Validate JSON</button>
        </div>
        <fieldset className="panel-body stack" disabled={pending}>
          {validateOnly
            ? <label>Candidate JSON<textarea rows={7} spellCheck={false} required value={candidate} onChange={(event) => { validate.reset(); setCandidate(event.target.value) }} placeholder='{"name": "Avery Chen", "department": "Operations", "active": true}' /></label>
            : <>
              <label>Prompt<textarea rows={5} required value={prompt} onChange={(event) => setPrompt(event.target.value)} /></label>
              <div className="two-fields">
                <label>Correction retries<select value={retries} onChange={(event) => setRetries(Number(event.target.value))}>
                  {Array.from({ length: (config.data?.max_correction_retries ?? 0) + 1 }, (_, index) => <option key={index}>{index}</option>)}
                </select></label>
                <label className="check-control"><input type="checkbox" checked={native} onChange={(event) => setNative(event.target.checked)} /> Use provider format when available</label>
              </div>
            </>}
          {error && <Alert message={error.message} />}
        </fieldset>
        <div className="panel-foot"><button type="submit" className="primary" disabled={pending}>
          {validateOnly ? <ShieldCheck size={16} /> : <Play size={16} />}{pending ? 'Processing…' : validateOnly ? 'Check JSON' : 'Run structured prompt'}
        </button></div>
      </form>
      <section className="panel">
        <div className="panel-head"><Braces size={18} /><h2>Validation result</h2>
          {raw && (result || current) && <button className="icon-button push" title="Copy output" aria-label="Copy output" onClick={() => copy(raw)}><Clipboard size={16} /></button>}
        </div>
        <div className="panel-body stack">
          {!validateOnly && generate.data && <div className="toolbar">
            <span className="pill">{current?.experiment.runs[0]?.usage_source === 'simulated' ? 'Simulated fixture' : generate.data.mode === 'schema' ? 'Provider schema mode' : generate.data.mode === 'json_object' ? 'Provider JSON mode' : 'Prompt-based JSON'}</span>
            <label className="compact-label push">Attempt<select value={attempt} onChange={(event) => setAttempt(Number(event.target.value))}>
              {generate.data.attempts.map((item, index) => <option key={item.experiment.id} value={index}>{index + 1} · {item.validation?.valid ? 'valid' : item.validation ? 'invalid' : 'failed'}</option>)}
            </select></label>
          </div>}
          {!validateOnly && current?.experiment.runs[0]?.error && <Alert message={current.experiment.runs[0].error} />}
          {result ? <ValidationDetails validation={result} /> : !current && <Empty icon={<ShieldCheck size={23} />} title={pending ? 'Waiting for the result' : 'No validation yet'} text="Generate or paste JSON to check it against your schema." />}
          {raw && result && !result.valid && <details><summary>Raw output</summary><pre>{raw}</pre></details>}
        </div>
      </section>
    </div>
  </div>
}
