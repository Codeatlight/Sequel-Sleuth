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

/** New questions this visitor has left today. */
export interface Limits {
  asks_left: number
  asks_per_day: number
}

export const fetchLimits = () => getJson<Limits>('/api/limits')
export const fetchDatabases = () => getJson<string[]>('/api/databases')
export const fetchSchema = (dbId: string) => getJson<TableSchema[]>(`/api/databases/${encodeURIComponent(dbId)}/schema`)
export interface RowsPage {
  table: string
  columns: string[]
  rows: unknown[][]
  offset: number
  total: number
}

export async function fetchRows(dbId: string, table: string, offset: number, limit: number): Promise<RowsPage> {
  const url = `/api/databases/${encodeURIComponent(dbId)}/tables/${encodeURIComponent(table)}/rows?offset=${offset}&limit=${limit}`
  const response = await fetch(url)
  if (!response.ok) throw new Error(await detail(response))
  return response.json() as Promise<RowsPage>
}

export const fetchExamples = () => getJson<ExampleSummary[]>('/api/examples')
export const fetchExample = (id: number) =>
  getJson<ExampleSummary & { events: CaseEvent[] }>(`/api/examples/${id}`)

/** A visitor's own database, kept privately on the server for a limited time. */
export interface Upload {
  id: string
  name: string
  created: number // seconds since 1970
  expires: number // when the server deletes it, seconds since 1970
  tables: { table: string; columns: string[]; rows: number }[]
}

async function detail(response: Response): Promise<string> {
  try {
    return (await response.json()).detail ?? `The server answered ${response.status}.`
  } catch {
    return `The server answered ${response.status}.`
  }
}

export async function uploadFiles(files: File[]): Promise<Upload> {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  const response = await fetch('/api/uploads', { method: 'POST', body: form })
  if (!response.ok) throw new Error(await detail(response))
  return response.json() as Promise<Upload>
}

/** Add CSV and Excel tables to one of the visitor's databases. */
export async function addTables(id: string, files: File[]): Promise<Upload> {
  const form = new FormData()
  for (const file of files) form.append('files', file)
  const response = await fetch(`/api/uploads/${encodeURIComponent(id)}/tables`, { method: 'POST', body: form })
  if (!response.ok) throw new Error(await detail(response))
  return response.json() as Promise<Upload>
}

/** The upload's details, or null once it has expired. */
export async function fetchUpload(id: string): Promise<Upload | null> {
  const response = await fetch(`/api/uploads/${encodeURIComponent(id)}`)
  return response.ok ? (response.json() as Promise<Upload>) : null
}

export const deleteUpload = (id: string) => fetch(`/api/uploads/${encodeURIComponent(id)}`, { method: 'DELETE' })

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

/** Visitors' own databases have ids like u_ and 24 hex digits; the preloaded ones never do. */
export const isUploadId = (id: string) => /^u_[0-9a-f]{24}$/.test(id)
