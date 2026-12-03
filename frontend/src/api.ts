export type Role = 'system' | 'user' | 'assistant'
export type Message = { role: Role; content: string }
export type Parameter = number | string[]
export type Selection = { provider: string; model: string; parameters: Record<string, Parameter> }
export type Model = { id: string; name: string; simulated: boolean; parameter_defaults: Record<string, Parameter> }
export type Run = Selection & {
  id: number
  status: 'succeeded' | 'failed' | 'cancelled'
  response: string | null
  input_tokens: number | null
  output_tokens: number | null
  total_tokens: number | null
  usage_source: string | null
  duration_ms: number
  first_text_ms: number | null
  estimated_cost_usd: string | null
  cost_source: string | null
  error: string | null
  rating: number | null
  notes: string | null
}
export type Experiment = { id: string; name: string; created_at: string; messages: Message[]; runs: Run[] }
export type ExperimentPage = { items: Experiment[]; total: number; limit: number; offset: number }
export type TemplateInput = { name: string; category: string; system_prompt: string; user_prompt: string }
export type Template = TemplateInput & { id: number; builtin: boolean; variables: string[] }
export type Analytics = {
  runs: number
  experiments: number
  statuses: Record<string, number>
  mean_duration_ms: number | null
  usage: Record<string, { runs: number; input_tokens?: number; output_tokens?: number; input_reported?: number; output_reported?: number }>
  costs_usd: Record<string, string>
  unknown_cost: number
  providers: Record<string, number>
  models: { provider: string; model: string; runs: number }[]
  daily: { date: string; runs: number }[]
}

const apiRoot = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

function errorDetail(detail: unknown, status: number): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((issue) => issue.msg).filter(Boolean).join(' ')
  return `Request failed (HTTP ${status}).`
}

async function checkResponse(response: Response): Promise<Response> {
  if (!response.ok) {
    const problem = await response.json().catch(() => null)
    throw new Error(errorDetail(problem?.detail, response.status))
  }
  return response
}

export async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const response = await checkResponse(await fetch(apiRoot + path, {
    method,
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  }))
  return response.status === 204 ? undefined as T : response.json()
}

export async function streamExperiment(
  payload: Selection & { name: string; messages: Message[] },
  signal: AbortSignal,
  append: (text: string) => void,
): Promise<Experiment> {
  const response = await checkResponse(await fetch(apiRoot + '/generate/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  }))
  if (!response.body) throw new Error('The response stream is unavailable.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let detail = 'The stream ended before it returned a saved experiment.'
  try {
    for (;;) {
      const { value, done } = await reader.read()
      if (done) throw new Error(detail)
      buffer += value
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        const [kind, data] = buffer.slice(0, boundary).split('\n')
        buffer = buffer.slice(boundary + 2)
        if (data?.startsWith('data: ')) {
          if (kind === 'event: delta') append(JSON.parse(data.slice(6)).text)
          if (kind === 'event: error') detail = JSON.parse(data.slice(6)).message
          if (kind === 'event: done') return JSON.parse(data.slice(6))
        }
        boundary = buffer.indexOf('\n\n')
      }
    }
  } finally {
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

export type ValidationResult = {
  valid: boolean
  document: unknown
  issues: { path: string; keyword: string; message: string }[]
}
export type StructuredResult = {
  mode: 'schema' | 'json_object' | 'prompt'
  attempts: { experiment: Experiment; validation: ValidationResult | null }[]
}
export type BenchmarkSummary = {
  cases: number
  passed: number
  failed_requests: number
  mean_duration_ms: number | null
  mean_total_tokens: number | null
  metrics: Record<string, { passed: number; total: number }>
}
export type BenchmarkCase = {
  case_id: string
  title: string
  category: string
  prompt: string
  response: string | null
  status: Run['status']
  error: string | null
  checks: { name: string; passed: boolean; detail: string }[]
  passed: boolean
  duration_ms: number
  total_tokens: number | null
  usage_source: string | null
  experiment_id: string
}
export type BenchmarkRun = {
  id: string
  dataset_id: string
  created_at: string
  groups: (Selection & { simulated: boolean; summary: BenchmarkSummary; cases: BenchmarkCase[] })[]
}
