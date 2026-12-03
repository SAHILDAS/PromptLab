import { useQuery } from '@tanstack/react-query'
import { Activity, ChartNoAxesColumn } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { type Analytics, request } from './api'
import { Alert, Empty, cost, duration, tokens } from './Workbench'

export function UsageAnalytics({ overview = false }: { overview?: boolean }) {
  const query = useQuery({ queryKey: ['analytics'], queryFn: () => request<Analytics>('/analytics/summary') })
  if (query.error) return <Alert message={query.error.message} />
  const data = query.data
  if (!data) return <p role="status">Loading usage…</p>
  return <div className="stack">
    <div className="summary-grid">
      {[['Experiments', tokens(data.experiments)], ['Succeeded', tokens(data.statuses.succeeded ?? 0)], ['Failed', tokens(data.statuses.failed ?? 0)], ['Mean latency', duration(data.mean_duration_ms)]].map(([label, value]) =>
        <div className="panel summary" key={label}><span>{label}</span><strong>{value}</strong></div>,
      )}
    </div>
    {!data.runs ? <section className="panel"><Empty icon={<Activity size={24} />} title="No usage yet" text="Run a prompt to start collecting metrics." /></section> : <>
      <section className="panel">
        <div className="panel-head"><ChartNoAxesColumn size={18} /><h2>Runs by day</h2></div>
        <div className="chart" role="img" aria-label={data.daily.map((row) => `${row.date}: ${row.runs} runs`).join(', ')}>
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={data.daily} margin={{ top: 8, right: 14, bottom: 0, left: -24 }}>
              <CartesianGrid vertical={false} stroke="var(--border)" /><XAxis dataKey="date" stroke="var(--muted)" />
              <YAxis allowDecimals={false} stroke="var(--muted)" /><Tooltip contentStyle={{ background: 'var(--surface)', borderColor: 'var(--border)' }} />
              <Bar dataKey="runs" fill="var(--accent)" radius={[4, 4, 0, 0]} maxBarSize={42} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
      {!overview && <>
        <div className="two-fields">
          <section className="panel panel-body stack"><h2>Token usage</h2>
            {Object.entries(data.usage).map(([source, usage]) => <div key={source} className="data-line">
              <span>{source === 'provider' ? 'Provider-reported' : source === 'simulated' ? 'Simulated' : 'Unavailable'} · {usage.runs} runs</span>
              <span>{tokens(usage.input_tokens)} input / {tokens(usage.output_tokens)} output · {usage.input_tokens == null || usage.output_tokens == null ? '—' : tokens(usage.input_tokens + usage.output_tokens)} total</span>
            </div>)}
          </section>
          <section className="panel panel-body stack"><h2>Estimated API cost</h2>
            <div className="data-line"><span>External</span><strong>{cost(data.costs_usd.token_rate_estimate)}</strong></div>
            <div className="data-line"><span>Local external fees</span><strong>{cost(data.costs_usd.local)}</strong></div>
            <div className="data-line"><span>Simulated</span><strong>{cost(data.costs_usd.simulated)}</strong></div>
            <p className="muted">Unavailable for {data.unknown_cost} runs.</p>
          </section>
        </div>
        <section className="panel panel-body stack"><h2>Usage by provider and model</h2>
          {Object.entries(data.providers).map(([provider, runs]) => <div key={provider} className="data-line"><strong>{provider}</strong><span>{runs} runs</span></div>)}
          {data.models.map((item) => <div key={`${item.provider}/${item.model}`} className="data-line muted"><span>{item.provider} / {item.model}</span><span>{item.runs} runs</span></div>)}
        </section>
      </>}
    </>}
  </div>
}
