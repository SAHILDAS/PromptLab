import { useMutation } from '@tanstack/react-query'
import { BookOpen } from 'lucide-react'
import { useState } from 'react'
import { type ValidationResult, request } from './api'
import { Alert } from './Workbench'
import { ValidationDetails } from './Structured'

const concepts = [
  { id: 'tokens', title: 'Tokenization', description: 'Inspect how UTF-8 bytes represent text. Model-specific vocabularies group text differently.' },
  { id: 'sampling', title: 'Temperature and top-p', description: 'Adjust a toy next-token distribution to see which candidates remain and how likely each becomes.' },
  { id: 'context', title: 'Context window', description: 'Budget a hypothetical context window for system instructions, user input, and the expected reply.' },
  { id: 'shots', title: 'Zero-shot and few-shot', description: 'Compare message layouts with and without solved examples using fixed demonstration replies.' },
  { id: 'json', title: 'Structured outputs', description: 'See how a schema enforces field presence and types even when the output already parses as JSON.' },
  { id: 'compare', title: 'Model comparison', description: 'Hold the prompt fixed and vary the output budget. The simulated lengths demonstrate truncation.' },
] as const

type ConceptName = typeof concepts[number]['id']

function TokenDemo() {
  const [text, setText] = useState('Hello, 世界!')
  const bytes = Array.from(new TextEncoder().encode(text))
  return <>
    <label>Sample text<textarea rows={3} maxLength={300} value={text} onChange={(event) => setText(event.target.value)} /></label>
    <p className="muted">{bytes.length} bytes · one token per byte in this teaching tokenizer</p>
    <div className="actions byte-list">{bytes.map((byte, index) => <code className="neutral-chip" key={index}>{byte.toString(16).padStart(2, '0')}<small>{byte}</small></code>)}</div>
  </>
}

function SamplingDemo() {
  const [temperature, setTemperature] = useState(1)
  const [topP, setTopP] = useState(1)
  const weights = [0, -1, -2, -3].map((value) => Math.exp(value / temperature))
  const total = weights.reduce((sum, value) => sum + value, 0)
  const probabilities = weights.map((value) => value / total)
  let mass = 0
  const kept = probabilities.map((value) => {
    if (mass >= topP && topP < 1) return 0
    mass += value
    return value
  })
  return <>
    <div className="two-fields">
      <label>Temperature · {temperature.toFixed(2)}<input type="range" min=".1" max="2" step=".05" value={temperature} onChange={(event) => setTemperature(Number(event.target.value))} /></label>
      <label>Top P · {topP.toFixed(2)}<input type="range" min=".1" max="1" step=".05" value={topP} onChange={(event) => setTopP(Number(event.target.value))} /></label>
    </div>
    <div className="probabilities">{kept.map((value, index) => <div key={index}><span>{['cat', 'dog', 'fox', 'owl'][index]}</span>
      <progress value={value / mass} max={1} aria-label={`${['cat', 'dog', 'fox', 'owl'][index]} probability`} /><strong>{(value / mass * 100).toFixed(1)}%</strong></div>)}</div>
    <p className="muted">Simulated distribution. Top-p keeps the highest-probability candidates until their cumulative mass reaches the chosen threshold, then rescales them.</p>
  </>
}

function ContextDemo() {
  const [windowSize, setWindowSize] = useState(4096)
  const [input, setInput] = useState(2100)
  const [output, setOutput] = useState(768)
  const system = 340
  const remaining = windowSize - input - output - system
  return <>
    <label>Context window<select value={windowSize} onChange={(event) => setWindowSize(Number(event.target.value))}><option>2048</option><option>4096</option><option>8192</option></select></label>
    <div className="two-fields">
      <label>User input · {input} tokens<input type="range" min="0" max="7500" step="25" value={input} onChange={(event) => setInput(Number(event.target.value))} /></label>
      <label>Reserved output · {output} tokens<input type="range" min="0" max="3000" step="32" value={output} onChange={(event) => setOutput(Number(event.target.value))} /></label>
    </div>
    <progress aria-label="Context window usage" max={windowSize} value={Math.min(windowSize, input + output + system)} />
    <p className={remaining < 0 ? 'validation-state invalid' : 'muted'}>{remaining < 0 ? `${-remaining} tokens over budget` : `${remaining} tokens remaining`} · Includes {system} simulated system tokens</p>
  </>
}

function ShotsDemo() {
  const [few, setFew] = useState(false)
  return <>
    <label className="check-control"><input type="checkbox" checked={few} onChange={(event) => setFew(event.target.checked)} /> Add two worked examples</label>
    <pre>{`System: Classify reviews as positive, negative, or mixed.\n${few ? 'User: Quick delivery.\nAssistant: positive\nUser: Great sound, poor build.\nAssistant: mixed\n' : ''}User: Friendly service, slow checkout.`}</pre>
    <p><span className="pill">Simulated reply</span> <code>{few ? 'mixed' : 'The review is mixed.'}</code></p>
    <p className="muted">Examples can clarify output format. Compare on held-out prompts before drawing conclusions about a model.</p>
  </>
}

function JsonDemo() {
  const [text, setText] = useState('{"label":"mixed","confidence":"high"}')
  const validate = useMutation({ mutationFn: () => request<ValidationResult>('/structured-output/validate', 'POST', {
    response: text,
    json_schema: { type: 'object', properties: {
      label: { enum: ['positive', 'negative', 'mixed'] }, confidence: { type: 'number', minimum: 0, maximum: 1 },
    }, required: ['label', 'confidence'] },
  }) })
  return <>
    <p className="muted">The schema requires a sentiment label and numeric confidence from 0 to 1.</p>
    <label>Candidate JSON<textarea rows={4} value={text} onChange={(event) => setText(event.target.value)} /></label>
    <div className="actions">
      <button type="button" className="primary" disabled={validate.isPending} onClick={() => validate.mutate()}>Validate sample</button>
      <button type="button" className="secondary" onClick={() => setText('{"label":"mixed","confidence":0.7}')}>Use numeric confidence</button>
    </div>
    {validate.error && <Alert message={validate.error.message} />}
    {validate.data && <ValidationDetails validation={validate.data} />}
  </>
}

function CompareDemo() {
  const [budget, setBudget] = useState(5)
  const words = 'A smaller budget can truncate a correct answer before the important conclusion appears.'.split(' ')
  return <>
    <label>Configuration A output budget · {budget}<input type="range" min="1" max={words.length} value={budget} onChange={(event) => setBudget(Number(event.target.value))} /></label>
    <div className="two-fields">
      <div className="demo-sample"><h3>A · {budget} simulated tokens</h3><p>{words.slice(0, budget).join(' ')}</p></div>
      <div className="demo-sample"><h3>B · {words.length} simulated tokens</h3><p>{words.join(' ')}</p></div>
    </div>
    <p className="muted">Live models use different tokenizers, templates, and sampling implementations, so identical settings can produce different responses.</p>
  </>
}

const demos = { tokens: TokenDemo, sampling: SamplingDemo, context: ContextDemo, shots: ShotsDemo, json: JsonDemo, compare: CompareDemo }

export function Learning() {
  const [concept, setConcept] = useState<ConceptName>('tokens')
  const active = concepts.find((item) => item.id === concept)!
  const Demo = demos[concept]
  return <div className="learning-grid">
    <section className="panel"><div className="panel-head"><BookOpen size={18} /><h2>Concepts</h2></div>
      <div className="lesson-list">{concepts.map((item) => <button type="button" key={item.id} aria-pressed={item.id === concept} onClick={() => setConcept(item.id)}>{item.title}</button>)}</div>
    </section>
    <section className="panel"><div className="panel-head"><h2>{active.title}</h2></div>
      <div className="panel-body stack"><p className="muted">{active.description}</p><Demo /></div>
    </section>
  </div>
}
