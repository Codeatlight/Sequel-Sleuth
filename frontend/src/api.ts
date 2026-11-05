export interface Step {
  kind: string
  tool?: string
  args?: Record<string, unknown>
  output?: string
  // Pipeline-mode fields
  tables?: string[]
  sql?: string | null
  ok?: boolean
  error?: string
  answer?: string | null
  reason?: string | null
  text?: string
}

export interface Done {
  type: 'done'
  status: 'answered' | 'unsolved' | null
  answer: string | null
  sql: string | null
  columns: string[]
  rows: unknown[][]
  truncated: boolean
}

export type CaseEvent = { type: 'step'; step: Step } | Done | { type: 'error'; message: string }

export interface ExampleSummary {
  id: number
  db_id: string
  question: string
  status: string | null
}

export interface TableSchema {
  table: string
  columns: { name: string; type: string; primary_key: boolean }[]
}

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url)
  if (!response.ok) throw new Error(`The server answered ${response.status}.`)
  return response.json() as Promise<T>
}

export const fetchDatabases = () => getJson<string[]>('/api/databases')
export const fetchSchema = (dbId: string) => getJson<TableSchema[]>(`/api/databases/${encodeURIComponent(dbId)}/schema`)
export const fetchExamples = () => getJson<ExampleSummary[]>('/api/examples')
export const fetchExample = (id: number) =>
  getJson<ExampleSummary & { events: CaseEvent[] }>(`/api/examples/${id}`)

/** Ask a new question and call onEvent for each server-sent event as it arrives. */
export async function streamAsk(
  dbId: string,
  question: string,
  hint: string | null,
  onEvent: (event: CaseEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ db_id: dbId, question, hint: hint || null }),
    signal,
  })
  if (!response.ok || !response.body) {
    let message = `The server answered ${response.status}.`
    try {
      message = (await response.json()).detail ?? message
    } catch {
      // Not JSON; keep the status message
    }
    onEvent({ type: 'error', message })
    return
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() ?? ''
    for (const part of parts) {
      const line = part.split('\n').find((l) => l.startsWith('data: '))
      if (line) onEvent(JSON.parse(line.slice(6)) as CaseEvent)
    }
  }
}
