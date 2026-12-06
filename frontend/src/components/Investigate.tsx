import { useEffect, useRef, useState } from 'react'
import {
  deleteUpload, fetchDatabases, fetchExample, fetchExamples, fetchLimits, fetchUpload, isUploadId, streamAsk,
  type CaseEvent, type ExampleSummary, type Limits, type Upload,
} from '../api'
import { addEntry, loadHistory, storeHistory, toEntry, type HistoryEntry } from '../history'
import { clueSql, dbName, nameUpload } from '../labels'
import { CaseFile, type Case } from './CaseFile'
import { CaseForm, type Source } from './CaseForm'
import { TableBrowser } from './TableBrowser'

// Pause between clues when replaying a saved case, so it reads like the live agent
const REPLAY_STEP_MS = 650
// The visitor's upload ids, so a page reload within the hour keeps their data
const UPLOADS_KEY = 'sequel-sleuth-uploads'
const OLD_UPLOAD_KEY = 'sequel-sleuth-upload' // one id, from before visitors could keep several

function storedUploadIds(): string[] {
  try {
    const list: unknown = JSON.parse(sessionStorage.getItem(UPLOADS_KEY) ?? '[]')
    const ids = Array.isArray(list) ? list.filter((id): id is string => typeof id === 'string' && isUploadId(id)) : []
    const old = sessionStorage.getItem(OLD_UPLOAD_KEY)
    return old && isUploadId(old) && !ids.includes(old) ? [...ids, old] : ids
  } catch {
    return []
  }
}

function storeUploadIds(ids: string[]) {
  try {
    sessionStorage.setItem(UPLOADS_KEY, JSON.stringify(ids))
    sessionStorage.removeItem(OLD_UPLOAD_KEY)
  } catch {
    // Storage blocked: the uploads still work until the page is closed
  }
}

/** The tool page: the question form on the left, the case file on the right. */
export function Investigate({ initialDb }: { initialDb: string | null }) {
  const [databases, setDatabases] = useState<string[]>([])
  const [dbId, setDbId] = useState(initialDb ?? 'formula_1')
  const [examples, setExamples] = useState<ExampleSummary[]>([])
  const [current, setCurrent] = useState<Case | null>(null)
  const [running, setRunning] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [uploads, setUploads] = useState<Upload[]>([])
  const [source, setSource] = useState<Source>(initialDb && isUploadId(initialDb) ? 'own' : 'preloaded')
  const [history, setHistory] = useState<HistoryEntry[]>(loadHistory)
  // The preloaded database last chosen, to return to when switching back from the visitor's own data
  const lastPreloaded = useRef(initialDb && !isUploadId(initialDb) ? initialDb : 'formula_1')

  function chooseDb(id: string) {
    setDbId(id)
    if (!id) return
    setSource(isUploadId(id) ? 'own' : 'preloaded')
    if (!isUploadId(id)) lastPreloaded.current = id
  }

  function changeSource(next: Source) {
    setSource(next)
    if (next === 'preloaded') setDbId(lastPreloaded.current)
    else setDbId(uploads[uploads.length - 1]?.id ?? '')
  }
  const [browseTable, setBrowseTable] = useState<string | null>(null)
  const [limits, setLimits] = useState<Limits | null>(null)

  function refreshLimits() {
    fetchLimits()
      .then(setLimits)
      .catch(() => setLimits(null))
  }

  function browse(table: string) {
    setBrowseTable(table)
    requestAnimationFrame(() => document.getElementById('data')?.scrollIntoView({ block: 'start' }))
  }
  const abort = useRef<AbortController | null>(null)
  const caseRef = useRef<HTMLDivElement>(null)

  // Adds an upload, or replaces it with its newer details once tables are added
  function keepUpload(next: Upload) {
    nameUpload(next.id, next.name)
    setUploads((list) => {
      const out = list.some((u) => u.id === next.id) ? list.map((u) => (u.id === next.id ? next : u)) : [...list, next]
      storeUploadIds(out.map((u) => u.id))
      return out
    })
  }

  function uploaded(next: Upload) {
    keepUpload(next)
    abort.current?.abort()
    setRunning(false)
    setCurrent(null)
    chooseDb(next.id)
  }

  function removeUpload(id: string) {
    void deleteUpload(id)
    const rest = uploads.filter((u) => u.id !== id)
    setUploads(rest)
    storeUploadIds(rest.map((u) => u.id))
    if (dbId === id) setDbId(rest[rest.length - 1]?.id ?? '')
  }

  function remember(entry: HistoryEntry) {
    setHistory((list) => {
      const out = addEntry(list, entry)
      storeHistory(out)
      return out
    })
  }

  function clearHistory() {
    setHistory([])
    storeHistory([])
  }

  function openHistory(entry: HistoryEntry) {
    abort.current?.abort()
    setRunning(false)
    if (isUploadId(entry.dbId)) nameUpload(entry.dbId, entry.dbLabel)
    // Select its database when it is still here; an expired upload's case can still be read
    if (!isUploadId(entry.dbId) || uploads.some((u) => u.id === entry.dbId)) chooseDb(entry.dbId)
    const { question, dbId: caseDb, steps, done, error } = entry
    setCurrent({ question, dbId: caseDb, steps, done, error, replay: true, fromHistory: true })
    requestAnimationFrame(() => caseRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

  useEffect(() => {
    refreshLimits()
    const saved = storedUploadIds()
    if (saved.length)
      void Promise.all(saved.map(fetchUpload)).then((found) => {
        const live = found.filter((u): u is Upload => u !== null)
        live.forEach((u) => nameUpload(u.id, u.name))
        setUploads(live)
        storeUploadIds(live.map((u) => u.id))
      })
    fetchDatabases()
      .then((ids) => {
        setDatabases(ids)
        if (ids.length && !ids.includes(dbId) && !isUploadId(dbId)) chooseDb(ids[0])
      })
      .catch(() => setLoadError('The server could not be reached. It may be waking up; try again in a minute.'))
    fetchExamples()
      .then((list) => {
        setExamples(list)
        // Open with a solved case playing, unless the visitor arrived with a database already chosen
        const first = list.find((e) => e.status === 'answered')
        if (first && !initialDb) void replay(first.id, list, false)
      })
      .catch(() => setExamples([]))
    return () => abort.current?.abort()
    // Load once on start
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  function apply(event: CaseEvent) {
    setCurrent((c) => {
      if (!c) return c
      if (event.type === 'step') return { ...c, steps: [...c.steps, event.step] }
      if (event.type === 'done') return { ...c, done: event }
      return { ...c, error: event.message }
    })
  }

  function open(question: string, caseDb: string, replay: boolean, scroll = true) {
    abort.current?.abort()
    abort.current = new AbortController()
    setCurrent({ question, dbId: caseDb, steps: [], done: null, error: null, replay })
    setRunning(true)
    // On a phone the case file sits below the form; bring it into view
    if (scroll) requestAnimationFrame(() => caseRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    return abort.current.signal
  }

  async function ask(question: string, hint: string) {
    const caseDb = dbId
    const signal = open(question, caseDb, false)
    const events: CaseEvent[] = []
    const record = (event: CaseEvent) => {
      events.push(event)
      apply(event)
    }
    try {
      await streamAsk(caseDb, question, hint, record, signal)
    } catch {
      if (!signal.aborted) record({ type: 'error', message: 'The connection to the server was lost.' })
    } finally {
      if (!signal.aborted) setRunning(false)
      refreshLimits()
      const entry = toEntry(question, caseDb, dbName(caseDb), events)
      if (entry) remember(entry)
    }
  }

  async function replay(id: number, list = examples, scroll = true) {
    const summary = list.find((e) => e.id === id)
    if (!summary) return
    chooseDb(summary.db_id)
    const signal = open(summary.question, summary.db_id, true, scroll)
    try {
      const example = await fetchExample(id)
      for (const event of example.events) {
        if (signal.aborted) return
        if (event.type === 'step') await new Promise((r) => setTimeout(r, REPLAY_STEP_MS))
        apply(event)
      }
    } catch {
      apply({ type: 'error', message: 'This saved case could not be loaded.' })
    } finally {
      if (!signal.aborted) setRunning(false)
    }
  }

  // Every query the agent wrote for the open case, so the table list can mark what it used
  const evidence =
    current && current.dbId === dbId
      ? [...current.steps.map(clueSql), current.done?.sql].filter((s): s is string => Boolean(s)).join('\n')
      : ''

  return (
    <>
      <section className="intro container" data-reveal-group>
        <h1>Investigate a database</h1>
        <p className="lead">
          Pick one of 11 databases, or bring your own, and ask in plain English. Each step the agent takes is filed as a
          clue you can open, and the answer comes with the query and rows behind it.
        </p>
      </section>

      {loadError && (
        <p className="container banner" role="alert">
          {loadError}
        </p>
      )}

      <div className="workspace container">
        <CaseForm
          databases={databases}
          dbId={dbId}
          onDbChange={chooseDb}
          examples={examples}
          running={running}
          limits={limits}
          evidence={evidence}
          onAsk={ask}
          onReplay={replay}
          source={source}
          onSourceChange={changeSource}
          uploads={uploads}
          onUploaded={uploaded}
          onUpdated={keepUpload}
          onRemoveUpload={removeUpload}
          onBrowse={browse}
          history={history}
          onOpenHistory={openHistory}
          onClearHistory={clearHistory}
        />
        <div ref={caseRef} className="workspace__case">
          <CaseFile current={current} running={running} />
        </div>
      </div>

      {dbId && <TableBrowser key={`${dbId}:${uploads.find((u) => u.id === dbId)?.tables.length ?? 0}`} dbId={dbId} table={browseTable} onTableChange={setBrowseTable} />}
    </>
  )
}
