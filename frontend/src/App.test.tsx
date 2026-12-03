// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import { type Experiment } from './api'

const saved: Experiment = {
  id: 'experiment-1',
  name: 'Test experiment',
  created_at: '2026-12-03T00:00:00Z',
  messages: [{ role: 'user', content: 'Hello' }],
  runs: [{
    id: 1, provider: 'mock', model: 'mock-echo', parameters: { max_output_tokens: 128 },
    status: 'succeeded', response: '**Ready**', input_tokens: 1, output_tokens: 1, total_tokens: 2,
    usage_source: 'simulated', duration_ms: 2, estimated_cost_usd: '0', first_text_ms: null,
    cost_source: 'simulated', error: null, rating: null, notes: null,
  }],
}

function setup(overrides: (path: string, init?: RequestInit) => Response | Promise<Response> | undefined = () => undefined) {
  const fetcher = vi.fn(async (path: string, init?: RequestInit) => {
    const override = overrides(path, init)
    if (override) return await override
    if (path.endsWith('/health')) return Response.json({ status: 'ok' })
    if (path.endsWith('/providers')) return Response.json(['mock', 'ollama'])
    if (path.endsWith('/mock/models')) return Response.json([{ id: 'mock-echo', name: 'Mock Echo', simulated: true, parameter_defaults: { max_output_tokens: 128 } }])
    if (path.endsWith('/ollama/models')) return Response.json([{ id: 'local-model', name: 'Local Model', simulated: false, parameter_defaults: { temperature: 0.7 } }])
    if (path.includes('/experiments?')) return Response.json({ items: [saved], total: 1, limit: 10, offset: 0 })
    throw new Error(`Unexpected URL ${path}`)
  })
  vi.stubGlobal('fetch', fetcher)
  const cache = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: Infinity } } })
  render(<QueryClientProvider client={cache}><App /></QueryClientProvider>)
  return fetcher
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
  localStorage.clear()
})

describe('PromptLab workspace', () => {
  it('submits a conversation and renders the saved streamed Markdown', async () => {
    const fetcher = setup((path) => path.endsWith('/generate/stream') ? new Response(
      'event: delta\ndata: {"text":"**Ready**"}\n\n' +
      `event: done\ndata: ${JSON.stringify(saved)}\n\n`,
      { headers: { 'Content-Type': 'text/event-stream' } },
    ) : undefined)
    await screen.findByRole('option', { name: 'Mock Echo' })
    fireEvent.change(screen.getByRole('textbox', { name: 'user message 2' }), { target: { value: 'Hello' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run prompt' }))
    const rendered = await screen.findByText('Ready')
    expect(rendered.tagName).toBe('STRONG')
    const call = fetcher.mock.calls.find(([path]) => path.endsWith('/generate/stream'))
    expect(JSON.parse(call![1]!.body as string).messages).toEqual(saved.messages)
    fireEvent.click(screen.getByRole('button', { name: 'Raw JSON' }))
    expect(screen.getByText('"mock-echo"').className).toBe('json-string')
  })

  it('requires a user message and shows the controls supported by a selected model', async () => {
    const fetcher = setup()
    await screen.findByRole('option', { name: 'Mock Echo' })
    fireEvent.click(screen.getByRole('button', { name: 'Run prompt' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Enter a user message')
    expect(fetcher.mock.calls.some(([path]) => path.endsWith('/generate/stream'))).toBe(false)
    fireEvent.change(screen.getByLabelText('Provider'), { target: { value: 'ollama' } })
    await screen.findByRole('option', { name: 'Local Model' })
    expect(screen.getByRole('spinbutton', { name: 'Temperature' })).toBeTruthy()
    expect(screen.queryByRole('spinbutton', { name: 'Max output tokens' })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Parameter compatibility' }))
    expect(screen.getByText(/Unavailable for Local Model/).textContent).toContain('Max output tokens')
  })

  it('shows loading and generation errors', async () => {
    let finish: (response: Response) => void = () => undefined
    setup((path) => path.endsWith('/generate/stream') ? new Promise((resolve) => { finish = resolve }) : undefined)
    await screen.findByRole('option', { name: 'Mock Echo' })
    fireEvent.change(screen.getByRole('textbox', { name: 'user message 2' }), { target: { value: 'Hello' } })
    fireEvent.click(screen.getByRole('button', { name: 'Run prompt' }))
    await screen.findByRole('button', { name: 'Stop generation' })
    await waitFor(() => expect(screen.getByText('Waiting for the first response…')).toBeTruthy())
    await waitFor(() => {
      finish(Response.json({ detail: 'Provider unavailable' }, { status: 503 }))
      expect(screen.queryByRole('alert')).toBeTruthy()
    })
    expect(screen.getByRole('alert').textContent).toBe('Provider unavailable')
  })

  it('opens history and restores a saved prompt', async () => {
    window.history.replaceState(null, '', '/#history')
    setup()
    fireEvent.click(await screen.findByRole('button', { name: 'Test experiment' }))
    fireEvent.click(screen.getByRole('button', { name: 'Open in playground' }))
    expect((await screen.findByRole('textbox', { name: 'user message 1' }) as HTMLTextAreaElement).value).toBe('Hello')
    expect(await screen.findByText('Ready')).toBeTruthy()
  })
})

describe('Phase 5 workspace', () => {
  it('validates JSON and displays a field-level issue', async () => {
    window.history.replaceState(null, '', '/#structured')
    const fetcher = setup((path) => {
      if (path.endsWith('/structured-output/config')) return Response.json({ max_correction_retries: 2 })
      if (path.endsWith('/structured-output/validate')) return Response.json({
        valid: false, document: { active: 'yes' },
        issues: [{ path: '$["active"]', keyword: 'type', message: 'Expected a boolean.' }],
      })
    })
    fireEvent.click(await screen.findByRole('button', { name: 'Validate JSON' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Candidate JSON' }), { target: { value: '{"active":"yes"}' } })
    fireEvent.click(screen.getByRole('button', { name: 'Check JSON' }))
    expect(await screen.findByText('Expected a boolean.')).toBeTruthy()
    expect(screen.getByText('$["active"]')).toBeTruthy()
    const call = fetcher.mock.calls.find(([path]) => path.endsWith('/structured-output/validate'))
    expect(JSON.parse(call![1]!.body as string).response).toBe('{"active":"yes"}')
  })

  it('changes the sampling distribution when top-p changes', async () => {
    window.history.replaceState(null, '', '/#learning')
    setup()
    fireEvent.click(await screen.findByRole('button', { name: 'Temperature and top-p' }))
    const cat = screen.getByRole('progressbar', { name: 'cat probability' }) as HTMLProgressElement
    expect(cat.value).toBeLessThan(1)
    fireEvent.change(screen.getByRole('slider', { name: /Top P/ }), { target: { value: '0.3' } })
    expect(cat.value).toBe(1)
  })
})
