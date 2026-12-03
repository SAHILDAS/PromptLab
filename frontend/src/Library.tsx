import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Copy, Download, History as HistoryIcon, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { type Experiment, type ExperimentPage, type Model, type Run, type Template, type TemplateInput, request } from './api'
import { Alert, Empty, ResultPanel, duration, type Draft } from './Workbench'

const blankTemplate: TemplateInput = { name: '', category: '', system_prompt: '', user_prompt: '' }

function TemplateForm({ initial, onSave, onCancel, error, saving }: {
  initial: TemplateInput; onSave: (value: TemplateInput) => void; onCancel: () => void; error?: string; saving: boolean
}) {
  const { register, handleSubmit, formState } = useForm<TemplateInput>({ defaultValues: initial })
  return <form className="panel panel-body stack" onSubmit={handleSubmit((values) => onSave({
    ...values, name: values.name.trim(), category: values.category.trim(),
  }))}>
    <div className="two-fields"><label>Name<input {...register('name', { required: true, maxLength: 120, validate: (name) => Boolean(name.trim()) })} /></label>
      <label>Category<input {...register('category', { required: true, maxLength: 80, validate: (category) => Boolean(category.trim()) })} /></label></div>
    <label>System prompt<textarea rows={4} {...register('system_prompt', { maxLength: 8000 })} /></label>
    <label>User prompt<textarea rows={5} {...register('user_prompt', { required: true, maxLength: 8000, validate: (text) => Boolean(text.trim()) })} /></label>
    <p className="muted">Write variables like <code>{'{{topic}}'}</code> to fill them when using the template.</p>
    {Object.keys(formState.errors).length > 0 && <Alert message="Enter a name, category, and user prompt within the field limits." />}
    {error && <Alert message={error} />}
    <div className="actions"><button type="submit" className="primary" disabled={saving}>Save template</button><button type="button" className="secondary" onClick={onCancel}>Cancel</button></div>
  </form>
}

function TemplateVariables({ template, load }: { template: Template; load: (draft: Draft) => void }) {
  const [values, setValues] = useState<Record<string, string>>({})
  const fill = (text: string) => text.replace(/\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}/g, (_, key: string) => values[key] ?? '')
  return <form className="panel panel-body stack" onSubmit={(event) => {
    event.preventDefault()
    load({
      name: template.name,
      messages: [{ role: 'system', content: fill(template.system_prompt) }, { role: 'user', content: fill(template.user_prompt) }],
    })
  }}>
    <h2>{template.name}</h2>
    {template.variables.map((name) => <label key={name}>{name}<textarea required rows={2} value={values[name] ?? ''} onChange={(event) => setValues({ ...values, [name]: event.target.value })} /></label>)}
    <button className="primary self-start" type="submit">Load into playground</button>
  </form>
}

export function Templates({ load, notify }: { load: (draft: Draft) => void; notify: (message: string) => void }) {
  const cache = useQueryClient()
  const [q, setQuery] = useState('')
  const [category, setCategory] = useState('')
  const [edit, setEdit] = useState<{ id?: number; value: TemplateInput }>()
  const [using, setUsing] = useState<Template>()
  const query = useQuery({ queryKey: ['templates'], queryFn: () => request<Template[]>('/templates') })
  const templates = query.data ?? []
  const filtered = templates.filter((template) => (!category || category === template.category) &&
    `${template.name} ${template.category}`.toLowerCase().includes(q.trim().toLowerCase()))
  const save = useMutation({
    mutationFn: ({ id, value }: { id?: number; value: TemplateInput }) =>
      request<Template>(id ? `/templates/${id}` : '/templates', id ? 'PUT' : 'POST', value),
    onSuccess: () => { setEdit(undefined); void cache.invalidateQueries({ queryKey: ['templates'] }); notify('Template saved.') },
  })
  const remove = useMutation({
    mutationFn: (id: number) => request(`/templates/${id}`, 'DELETE'),
    onSuccess: () => { setUsing(undefined); void cache.invalidateQueries({ queryKey: ['templates'] }); notify('Template deleted.') },
  })
  const openEditor = (template?: Template, copy = false) => {
    save.reset()
    setUsing(undefined)
    if (!template) return setEdit({ value: blankTemplate })
    const { name, category, system_prompt, user_prompt } = template
    setEdit({ id: copy ? undefined : template.id, value: { name: copy ? `Copy of ${name}`.slice(0, 120) : name, category, system_prompt, user_prompt } })
  }
  return <div className="stack">
    <div className="toolbar">
      <label className="search"><Search size={17} /><input aria-label="Search templates" placeholder="Search templates" value={q} onChange={(event) => setQuery(event.target.value)} /></label>
      <label className="compact-label">Category<select value={category} onChange={(event) => setCategory(event.target.value)}>
        <option value="">All</option>{[...new Set(templates.map((template) => template.category))].sort().map((item) => <option key={item}>{item}</option>)}
      </select></label>
      <button className="primary push" onClick={() => openEditor()}><Plus size={16} /> New template</button>
    </div>
    {query.isPending && <p role="status">Loading templates…</p>}
    {query.error && <Alert message={query.error.message} />}
    {remove.error && <Alert message={remove.error.message} />}
    {edit && <TemplateForm key={edit.id ?? edit.value.name} initial={edit.value} saving={save.isPending} error={save.error?.message}
      onCancel={() => setEdit(undefined)} onSave={(value) => save.mutate({ id: edit.id, value })} />}
    {using && <TemplateVariables key={using.id} template={using} load={load} />}
    {query.data && filtered.length === 0 && <Empty icon={<BookOpen size={24} />} title="No templates match" text="Change the search or category to see more templates." />}
    <div className="card-grid">{filtered.map((template) => <article key={template.id} className="panel template-card">
      <div className="card-category">{template.category}</div><h2>{template.name}</h2><p>{template.system_prompt || template.user_prompt}</p>
      <div className="actions">
        <button className="secondary" onClick={() => { setEdit(undefined); setUsing(template) }}>Use template</button>
        <button className="icon-button" title="Duplicate template" aria-label={`Duplicate ${template.name}`} onClick={() => openEditor(template, true)}><Copy size={16} /></button>
        {!template.builtin && <>
          <button className="icon-button" title="Edit template" aria-label={`Edit ${template.name}`} onClick={() => openEditor(template)}><Pencil size={16} /></button>
          <button className="icon-button" title="Delete template" aria-label={`Delete ${template.name}`} onClick={() => { if (window.confirm(`Delete “${template.name}”?`)) remove.mutate(template.id) }}><Trash2 size={16} /></button>
        </>}
      </div>
    </article>)}</div>
  </div>
}

export function Review({ experiment, onSaved }: { experiment: Experiment; onSaved: (run: Run) => void }) {
  const cache = useQueryClient()
  const run = experiment.runs[0]
  const [rating, setRating] = useState(run.rating ?? '')
  const [notes, setNotes] = useState(run.notes ?? '')
  const save = useMutation({
    mutationFn: () => request<Run>(`/experiments/${experiment.id}/runs/${run.id}`, 'PATCH', { rating: rating || null, notes: notes || null }),
    onSuccess: (next) => { onSaved(next); void cache.invalidateQueries({ queryKey: ['history'] }) },
  })
  return <form className="panel panel-body stack" onSubmit={(event) => { event.preventDefault(); save.mutate() }}>
    <label>Quality rating<select value={rating} onChange={(event) => setRating(event.target.value ? Number(event.target.value) : '')}>
      <option value="">Unrated</option>{[1, 2, 3, 4, 5].map((score) => <option key={score} value={score}>{score} / 5</option>)}
    </select></label>
    <label>Notes<textarea rows={2} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} /></label>
    <button type="submit" className="secondary self-start" disabled={save.isPending}>Save review</button>
    {save.isSuccess && <p role="status" className="muted">Review saved.</p>}
    {save.error && <Alert message={save.error.message} />}
  </form>
}

function download(experiment: Experiment, format: 'json' | 'csv') {
  // Neutralize spreadsheet formulas in text cells.
  const csvCell = (value: unknown) => {
    const text = typeof value === 'string' ? value : String(value ?? '')
    return `"${(typeof value === 'string' && /^[\s]*[=+@-]/.test(text) ? "'" + text : text).replaceAll('"', '""')}"`
  }
  const keys = ['name', 'created_at', 'provider', 'model', 'status', 'input_tokens', 'output_tokens', 'duration_ms', 'estimated_cost_usd', 'rating', 'notes', 'response'] as const
  const rows = experiment.runs.map((run) => {
    const values = { ...run, name: experiment.name, created_at: experiment.created_at }
    return keys.map((key) => csvCell(values[key])).join(',')
  })
  const blob = new Blob([format === 'json' ? JSON.stringify(experiment, null, 2) : [keys.join(','), ...rows].join('\r\n')], {
    type: format === 'json' ? 'application/json' : 'text/csv;charset=utf-8',
  })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `promptlab-${experiment.id}.${format}`
  anchor.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export function History({ open, copy }: {
  open: (experiment: Experiment, duplicate: boolean) => void
  copy: (text: string) => void
}) {
  const cache = useQueryClient()
  const [q, setQuery] = useState('')
  const [provider, setProvider] = useState('')
  const [model, setModel] = useState('')
  const [offset, setOffset] = useState(0)
  const [current, setCurrent] = useState<Experiment>()
  const providers = useQuery({ queryKey: ['providers'], queryFn: () => request<string[]>('/providers') })
  const models = useQuery({
    queryKey: ['models', provider],
    queryFn: () => request<Model[]>(`/providers/${encodeURIComponent(provider)}/models`),
    enabled: Boolean(provider),
  })
  const history = useQuery({ queryKey: ['history', q, provider, model, offset], queryFn: () => {
    const parameters = new URLSearchParams({ limit: '10', offset: String(offset), q: q.trim(), provider, model: model.trim() })
    return request<ExperimentPage>(`/experiments?${parameters}`)
  } })
  const remove = useMutation({
    mutationFn: (experimentId: string) => request(`/experiments/${experimentId}`, 'DELETE'),
    onSuccess: () => {
      setCurrent(undefined)
      if (history.data?.items.length === 1) setOffset(Math.max(0, offset - 10))
      void cache.invalidateQueries({ queryKey: ['history'] })
      void cache.invalidateQueries({ queryKey: ['analytics'] })
    },
  })
  const page = history.data
  return <div className="stack">
    <div className="toolbar">
      <label className="search"><Search size={17} /><input aria-label="Search experiments" placeholder="Search experiments" maxLength={120} value={q} onChange={(event) => { setOffset(0); setQuery(event.target.value) }} /></label>
      <label className="compact-label">Provider<select value={provider} onChange={(event) => { setOffset(0); setProvider(event.target.value); setModel('') }}>
        <option value="">All</option>{(providers.data ?? []).map((item) => <option key={item}>{item}</option>)}
      </select></label>
      <label className="compact-label">Model<input value={model} list="history-models" placeholder="All models" maxLength={120} onChange={(event) => { setOffset(0); setModel(event.target.value) }} /></label>
      <datalist id="history-models">{models.data?.map((item) => <option key={item.id} value={item.id} />)}</datalist>
    </div>
    {history.isPending && <p role="status">Loading experiments…</p>}
    {history.error && <Alert message={history.error.message} />}
    {remove.error && <Alert message={remove.error.message} />}
    {page?.items.length === 0 && <section className="panel"><Empty icon={<HistoryIcon size={24} />} title="No experiments found" text="Run a prompt or change the search filters." /></section>}
    {page && page.items.length > 0 && <div className="panel table-wrap"><table><thead><tr><th>Experiment</th><th>Model</th><th>Status</th><th>Latency</th><th>Date</th></tr></thead>
      <tbody>{page.items.map((item) => <tr key={item.id}><td><button className="text-button" onClick={() => setCurrent(item)}>{item.name}</button></td>
        <td>{item.runs[0]?.model}</td><td><span className={`status ${item.runs[0]?.status}`}>{item.runs[0]?.status}</span></td><td>{duration(item.runs[0]?.duration_ms)}</td>
        <td>{new Date(item.created_at).toLocaleString()}</td></tr>)}</tbody></table></div>}
    {page && page.total > 10 && <div className="actions"><button className="secondary" disabled={!offset} onClick={() => setOffset(offset - 10)}>Previous</button>
      <span>{offset + 1}–{offset + page.items.length} of {page.total}</span>
      <button className="secondary" disabled={offset + 10 >= page.total} onClick={() => setOffset(offset + 10)}>Next</button></div>}
    {current && <div className="stack">
      <div className="toolbar"><h2>{current.name}</h2>
        <button className="primary" onClick={() => open(current, false)}>Open in playground</button>
        <button className="secondary" onClick={() => open(current, true)}><Copy size={16} /> Duplicate</button>
        <button className="secondary" onClick={() => download(current, 'json')}><Download size={16} /> JSON</button>
        <button className="secondary" onClick={() => download(current, 'csv')}><Download size={16} /> CSV</button>
        <button className="icon-button" aria-label="Delete experiment" title="Delete experiment" disabled={remove.isPending} onClick={() => {
          if (window.confirm(`Delete “${current.name}” and its results?`)) remove.mutate(current.id)
        }}><Trash2 size={17} /></button>
      </div>
      <ResultPanel experiment={current} onCopy={copy} />
      {current.runs[0] && <Review key={current.id} experiment={current} onSaved={(run) => setCurrent({ ...current, runs: [run, ...current.runs.slice(1)] })} />}
    </div>}
  </div>
}
