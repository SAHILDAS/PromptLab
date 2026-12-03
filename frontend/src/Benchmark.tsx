import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, ClipboardList, Play } from 'lucide-react'
import { useState } from 'react'
import { type BenchmarkCase, type BenchmarkRun, type Experiment, type Model, type Selection, request } from './api'
import { Review } from './Library'
import { Alert, Empty, ModelPicker, duration, effectiveSelection, freshSelection, tokens } from './Workbench'

type Dataset = { id: string; title: string; cases: number; categories: string[] }
type SavedRun = { id: string; created_at: string; dataset_id: string; models: string[] }
const checkLabels = { exact_match: 'Exact match', keywords: 'Keyword coverage', schema: 'Schema validity' }

function CaseDetails({ row }: { row: BenchmarkCase }) {
  const cache = useQueryClient()
  const experiment = useQuery({
    queryKey: ['experiment', row.experiment_id],
    queryFn: () => request<Experiment>(`/experiments/${row.experiment_id}`),
    retry: false,
  })
  return <div className="stack case-details">
    <div><h3>Prompt</h3><pre>{row.prompt}</pre></div>
    <div><h3>Response</h3>{row.error && <Alert message={row.error} />}<pre>{row.response ?? 'No response'}</pre></div>
    <ul className="issue-list">{row.checks.map((check) => <li key={check.name}>
      <span className={`status ${check.passed ? 'succeeded' : 'failed'}`}>{check.passed ? 'Pass' : 'Fail'}</span>
      <strong>{checkLabels[check.name as keyof typeof checkLabels]}</strong><span>{check.detail}</span>
    </li>)}</ul>
    {experiment.data && <Review experiment={experiment.data} onSaved={(run) => {
      cache.setQueryData<Experiment>(['experiment', row.experiment_id], (previous) => previous && { ...previous, runs: [run, ...previous.runs.slice(1)] })
    }} />}
    {experiment.isPending && <p className="muted" role="status">Loading the saved experiment…</p>}
    {experiment.error && <p className="muted">The original experiment could not be opened for review.</p>}
  </div>
}

export function Benchmark() {
  const cache = useQueryClient()
  const [first, setFirst] = useState<Selection>(freshSelection)
  const [second, setSecond] = useState<Selection>({ ...freshSelection, parameters: { max_output_tokens: 8 } })
  const [compare, setCompare] = useState(false)
  const [savedId, setSavedId] = useState('')
  const [openCase, setOpenCase] = useState('')
  const dataset = useQuery({ queryKey: ['evaluation-dataset'], queryFn: () => request<Dataset>('/evaluations/dataset') })
  const previous = useQuery({ queryKey: ['evaluations'], queryFn: () => request<SavedRun[]>('/evaluations') })
  const saved = useQuery({
    queryKey: ['evaluation', savedId],
    queryFn: () => request<BenchmarkRun>(`/evaluations/${encodeURIComponent(savedId)}`),
    enabled: Boolean(savedId),
  })
  const run = useMutation({
    mutationFn: async (allow_external: boolean) => {
      const selected = compare ? [first, second] : [first]
      const selections = await Promise.all(selected.map(async (item) => {
        const models = await cache.fetchQuery({
          queryKey: ['models', item.provider],
          queryFn: () => request<Model[]>(`/providers/${encodeURIComponent(item.provider)}/models`),
          staleTime: 15000,
        })
        return effectiveSelection(item, models)
      }))
      return request<BenchmarkRun>('/evaluations/run', 'POST', { selections, allow_external })
    },
    onSuccess: (result) => {
      cache.setQueryData(['evaluation', result.id], result)
      setSavedId(result.id)
      setOpenCase('')
      void cache.invalidateQueries({ queryKey: ['evaluations'] })
      void cache.invalidateQueries({ queryKey: ['history'] })
      void cache.invalidateQueries({ queryKey: ['analytics'] })
    },
  })
  return <div className="stack">
    <section className="panel">
      <div className="panel-head"><ClipboardList size={18} /><h2>{dataset.data?.title ?? 'Benchmark dataset'}</h2>
        {dataset.data && <span className="pill push">{dataset.data.cases} synthetic cases</span>}
      </div>
      <div className="panel-body stack">
        {dataset.error && <Alert message={dataset.error.message} />}
        {dataset.data && <p className="muted">{dataset.data.categories.join(' · ')}</p>}
        <label className="check-control"><input type="checkbox" checked={compare} disabled={run.isPending} onChange={(event) => setCompare(event.target.checked)} /> Include a second configuration</label>
        <div className={compare ? 'two-fields' : 'benchmark-model'}>
          <ModelPicker title="Configuration A" selection={first} onChange={setFirst} disabled={run.isPending} />
          {compare && <ModelPicker title="Configuration B" selection={second} onChange={setSecond} disabled={run.isPending} />}
        </div>
        {run.error && <Alert message={run.error.message} />}
      </div>
      <div className="panel-foot"><button type="button" className="primary" disabled={!dataset.data || run.isPending} onClick={() => {
        const externalCount = [first, ...(compare ? [second] : [])].filter((item) => item.provider === 'openai').length
        if (!externalCount || window.confirm(`Run ${externalCount * (dataset.data?.cases ?? 0)} OpenAI requests? API charges may apply.`)) run.mutate(externalCount > 0)
      }}><Play size={16} /> {run.isPending ? 'Running benchmark…' : 'Run benchmark'}</button></div>
    </section>
    <div className="toolbar">
      <label className="compact-label">Saved benchmark<select value={savedId} onChange={(event) => { setSavedId(event.target.value); setOpenCase('') }}>
        <option value="">Select a run</option>
        {previous.data?.map((item) => <option key={item.id} value={item.id}>{new Date(item.created_at).toLocaleString()} · {item.models.join(' / ')}</option>)}
        {saved.data && !previous.data?.some((item) => item.id === saved.data.id) && <option value={saved.data.id}>Latest run</option>}
      </select></label>
    </div>
    {(saved.error || previous.error) && <Alert message={(saved.error || previous.error)!.message} />}
    {savedId && saved.isPending && <p role="status">Loading benchmark results…</p>}
    {!savedId && !run.isPending && <section className="panel"><Empty icon={<Activity size={24} />} title="No benchmark selected" text="Run the synthetic dataset or open a saved result." /></section>}
    {saved.data && <div className={saved.data.groups.length === 2 ? 'compare-results' : 'stack'}>
      {saved.data.groups.map((group, index) => <section className="panel" key={index}>
        <div className="panel-head"><Activity size={17} /><h2>{saved.data!.groups.length === 2 ? `${index === 0 ? 'A' : 'B'} · ` : ''}{group.model}</h2>
          {group.simulated && <span className="pill push">Simulated</span>}
        </div>
        <div className="panel-body stack">
          <dl className="bench-stats">
            <div><dt>Cases passed</dt><dd>{group.summary.passed} / {group.summary.cases}</dd></div>
            <div><dt>Mean latency</dt><dd>{duration(group.summary.mean_duration_ms)}</dd></div>
            <div><dt>Mean total tokens</dt><dd>{group.summary.mean_total_tokens == null ? '—' : tokens(Math.round(group.summary.mean_total_tokens))}</dd></div>
          </dl>
          <div className="actions">{Object.entries(group.summary.metrics).map(([name, metric]) => <span className="neutral-chip" key={name}>
            {checkLabels[name as keyof typeof checkLabels]} {metric.passed}/{metric.total}
          </span>)}</div>
          {group.summary.failed_requests > 0 && <p className="muted">{group.summary.failed_requests} generation requests did not complete successfully.</p>}
          <div className="benchmark-cases">{group.cases.map((row) => {
            const key = `${index}-${row.case_id}`
            return <div key={key} className="case-row">
              <button type="button" aria-expanded={openCase === key} onClick={() => setOpenCase(openCase === key ? '' : key)}>
                <span>{row.title}<small>{row.category} · {duration(row.duration_ms)} · {tokens(row.total_tokens)} tokens</small></span>
                <span className={`status ${row.passed ? 'succeeded' : 'failed'}`}>{row.passed ? 'Passed' : 'Failed'}</span>
              </button>
              {openCase === key && <CaseDetails row={row} />}
            </div>
          })}</div>
        </div>
      </section>)}
    </div>}
  </div>
}
