import { useQuery, useQueryClient } from '@tanstack/react-query'
import { BarChart3, BookOpen, FlaskConical, GitCompareArrows, GraduationCap, History as HistoryIcon, LayoutDashboard, ListChecks, Moon, ShieldCheck, Sun, TerminalSquare } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { type Experiment, type Model, type Selection, request, streamExperiment } from './api'
import { History, Review, Templates } from './Library'
import { Alert, type Draft, ModelPicker, PromptEditor, ResultPanel, effectiveSelection, freshDraft, freshSelection, validateDraft } from './Workbench'

const UsageAnalytics = lazy(() => import('./Analytics').then((module) => ({ default: module.UsageAnalytics })))

const Structured = lazy(() => import('./Structured').then((module) => ({ default: module.Structured })))
const Benchmark = lazy(() => import('./Benchmark').then((module) => ({ default: module.Benchmark })))
const Learning = lazy(() => import('./Learning').then((module) => ({ default: module.Learning })))

const navigation = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, description: 'See your recent generation activity.' },
  { id: 'playground', label: 'Prompt Playground', icon: TerminalSquare, description: 'Configure a model, build a conversation, and inspect the response.' },
  { id: 'comparison', label: 'Model Comparison', icon: GitCompareArrows, description: 'Run the same conversation against two configurations and review the results side by side.' },
  { id: 'templates', label: 'Prompt Templates', icon: BookOpen, description: 'Start from a built-in template or create a reusable prompt with variables.' },
  { id: 'structured', label: 'Structured Outputs', icon: ShieldCheck, description: 'Generate JSON from a prompt or validate a response against your schema.' },
  { id: 'history', label: 'Experiment History', icon: HistoryIcon, description: 'Find, reopen, and export saved experiments.' },
  { id: 'analytics', label: 'Usage Analytics', icon: BarChart3, description: 'Track model activity, token usage, latency, and estimated API charges.' },
  { id: 'evaluation', label: 'Evaluation', icon: ListChecks, description: 'Run the same synthetic test cases across configurations and inspect which checks pass.' },
  { id: 'learning', label: 'AI Learning Center', icon: GraduationCap, description: 'Explore the mechanics behind prompts, tokens, sampling, and validation.' },
] as const
type Page = typeof navigation[number]['id']

const navigationGroups = [
  { label: 'Workspace', items: navigation.slice(0, 5) },
  { label: 'Analysis and learning', items: navigation.slice(5) },
]

function getPage(): Page {
  return navigation.find((item) => `#${item.id}` === window.location.hash)?.id ?? 'playground'
}

function useTheme() {
  const [theme, setTheme] = useState(() => localStorage.getItem('promptlab-theme') === 'light' ? 'light' : 'dark')
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('promptlab-theme', theme)
  }, [theme])
  return { theme, toggle: () => setTheme(theme === 'dark' ? 'light' : 'dark') }
}

export function App() {
  const [page, setPage] = useState<Page>(getPage)
  const [draft, setDraft] = useState<Draft>(freshDraft)
  const [selection, setSelection] = useState<Selection>(freshSelection)
  const [pair, setPair] = useState<[Selection, Selection]>([freshSelection, { ...freshSelection, parameters: { max_output_tokens: 16 } }])
  const [result, setResult] = useState<Experiment>()
  const [compared, setCompared] = useState<Experiment[]>([])
  const [live, setLive] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [comparing, setComparing] = useState(false)
  const [notice, setNotice] = useState('')
  const controller = useRef<AbortController | null>(null)
  const noticeTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const cache = useQueryClient()
  const theme = useTheme()
  const health = useQuery({
    queryKey: ['health'],
    queryFn: () => request<{ status: string }>('/health'),
    retry: false,
    refetchInterval: 15000,
  })
  useEffect(() => {
    const sync = () => { setPage(getPage()); setError('') }
    window.addEventListener('hashchange', sync)
    return () => { window.removeEventListener('hashchange', sync); controller.current?.abort(); clearTimeout(noticeTimer.current) }
  }, [])
  const notify = (message: string) => {
    clearTimeout(noticeTimer.current)
    setNotice(message)
    noticeTimer.current = setTimeout(() => setNotice(''), 5000)
  }
  const copy = (text: string) => {
    if (!navigator.clipboard) return notify('Clipboard is unavailable.')
    void navigator.clipboard.writeText(text).then(() => notify('Response copied.')).catch(() => notify('Clipboard is unavailable.'))
  }
  const selectModels = (value: Selection) =>
    cache.fetchQuery({ queryKey: ['models', value.provider], queryFn: () => request<Model[]>(`/providers/${encodeURIComponent(value.provider)}/models`), staleTime: 15000 })
      .then((models) => effectiveSelection(value, models))
  const invalidate = () => {
    void cache.invalidateQueries({ queryKey: ['history'] })
    void cache.invalidateQueries({ queryKey: ['analytics'] })
  }
  const run = async () => {
    if (controller.current) return
    setError('')
    const active = new AbortController()
    controller.current = active
    setBusy(true)
    try {
      const conversation = validateDraft(draft)
      const chosen = await selectModels(selection)
      active.signal.throwIfAborted()
      setResult(undefined)
      setLive('')
      const next = await streamExperiment({ ...conversation, ...chosen }, active.signal, (piece) => setLive((previous) => previous + piece))
      setResult(next)
    } catch (cause) {
      if (active.signal.aborted) notify('Generation stopped.')
      else setError(cause instanceof Error ? cause.message : 'Generation failed.')
    } finally {
      controller.current = null
      setBusy(false)
      invalidate()
    }
  }
  const compare = async () => {
    if (comparing) return
    setError('')
    setComparing(true)
    try {
      const conversation = validateDraft(draft)
      const selections = await Promise.all(pair.map(selectModels))
      setCompared([])
      const results = await request<Experiment[]>('/compare', 'POST', { ...conversation, selections })
      setCompared(results)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Comparison failed.')
    } finally {
      setComparing(false)
      invalidate()
    }
  }
  const load = (next: Draft, experiment?: Experiment, showResult = false) => {
    controller.current?.abort()
    setDraft(next)
    setLive('')
    setResult(showResult ? experiment : undefined)
    setError('')
    if (experiment?.runs[0]) {
      const { provider, model, parameters } = experiment.runs[0]
      setSelection({ provider, model, parameters })
    }
    window.location.hash = 'playground'
  }
  const route = navigation.find((item) => item.id === page)!
  return <div className="shell">
    <a className="skip-link" href="#workspace">Skip to workspace</a>
    <aside className="sidebar">
      <a href="#playground" className="brand"><span className="brand-icon"><FlaskConical size={20} /></span><span>PromptLab</span></a>
      <nav aria-label="Main navigation">
        {navigationGroups.map(({ label, items }) =>
          <div className="nav-group" key={label}>
            <p>{label}</p>
            {items.map(({ id, label, icon: Icon }) => <a key={id} href={`#${id}`} aria-current={page === id ? 'page' : undefined}><Icon size={17} /><span>{label}</span></a>)}
          </div>,
        )}
      </nav>
      <label className="mobile-nav"><span className="sr-only">Workspace page</span>
        <select value={page} onChange={(event) => { window.location.hash = event.target.value }}>
          {navigation.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select>
      </label>
      <div className="sidebar-footer">
        <span className="connection"><span className={`connection-dot ${health.data ? 'online' : health.error ? 'offline' : ''}`} />{health.data ? 'API connected' : health.error ? 'API unavailable' : 'Connecting…'}</span>
        <button className="icon-button" type="button" title="Toggle color theme" aria-label="Toggle color theme" onClick={theme.toggle}>{theme.theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}</button>
      </div>
    </aside>
    <main id="workspace">
      <header className="page-head"><h1>{route.label}</h1><p>{route.description}</p></header>
      <div className="workspace stack">
        {error && <Alert message={error} />}
        {page === 'playground' && <div className="playground-grid">
          <ModelPicker selection={selection} onChange={setSelection} disabled={busy} />
          <PromptEditor draft={draft} onChange={setDraft} busy={busy} onRun={() => void run()} onStop={() => controller.current?.abort()} onClear={() => {
            setDraft(freshDraft()); setResult(undefined); setLive(''); setError('')
          }} />
          <ResultPanel experiment={result} live={live} busy={busy} onCopy={copy} />
        </div>}
        {page === 'comparison' && <>
          <div className="compare-grid">
            <ModelPicker title="Configuration A" selection={pair[0]} onChange={(next) => setPair([next, pair[1]])} disabled={comparing} />
            <PromptEditor draft={draft} onChange={setDraft} busy={comparing} onRun={() => void compare()} compare />
            <ModelPicker title="Configuration B" selection={pair[1]} onChange={(next) => setPair([pair[0], next])} disabled={comparing} />
          </div>
          {compared.length > 0 && <div className="compare-results">
            {compared.map((experiment, index) => <div className="stack" key={experiment.id}>
              <ResultPanel experiment={experiment} title={`${index === 0 ? 'A' : 'B'} · ${experiment.runs[0]?.model}`} onCopy={copy} />
              <Review experiment={experiment} onSaved={(run) => setCompared((items) => items.map((item) => item.id === experiment.id ? { ...item, runs: [run] } : item))} />
            </div>)}
          </div>}
        </>}
        {page === 'templates' && <Templates load={(next) => { load(next); notify('Template loaded.') }} notify={notify} />}
        {page === 'history' && <History copy={copy} open={(experiment, duplicate) => {
          load({ name: duplicate ? `Copy of ${experiment.name}`.slice(0, 120) : experiment.name, messages: experiment.messages }, experiment, !duplicate)
          notify(duplicate ? 'Experiment copied to the editor.' : 'Experiment opened.')
        }} />}
        {(page === 'structured' || page === 'evaluation' || page === 'learning') && <Suspense fallback={<p role="status">Loading workspace…</p>}>
          {page === 'structured' && <Structured copy={copy} />}
          {page === 'evaluation' && <Benchmark />}
          {page === 'learning' && <Learning />}
        </Suspense>}
        {(page === 'analytics' || page === 'overview') && <Suspense fallback={<p role="status">Loading usage…</p>}>
          <UsageAnalytics overview={page === 'overview'} />
        </Suspense>}
      </div>
    </main>
    {notice && <div className="toast" role="status">{notice}</div>}
  </div>
}
