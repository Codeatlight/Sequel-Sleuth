import { useEffect, useRef, useState } from 'react'
import {
  deleteUpload, fetchDatabases, fetchExample, fetchExamples, fetchUpload, streamAsk,
  type CaseEvent, type ExampleSummary, type Upload,
} from '../api'
import { nameUpload } from '../labels'
import { CaseFile, type Case } from './CaseFile'
import { CaseForm } from './CaseForm'
import { TableBrowser } from './TableBrowser'

// Pause between clues when replaying a saved case, so it reads like the live agent
const REPLAY_STEP_MS = 650
// The visitor's upload id, so a page reload within the hour keeps their data selected
const UPLOAD_KEY = 'sequel-sleuth-upload'

function storedUploadId(): string | null {
  try {
    return sessionStorage.getItem(UPLOAD_KEY)
  } catch {
    return null
  }
}

function storeUploadId(id: string | null) {
  try {
    if (id) sessionStorage.setItem(UPLOAD_KEY, id)
    else sessionStorage.removeItem(UPLOAD_KEY)
  } catch {
    // Storage blocked: the upload still works until the page is closed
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
  const [upload, setUpload] = useState<Upload | null>(null)
  const [browseTable, setBrowseTable] = useState<string | null>(null)

  function browse(table: string) {
    setBrowseTable(table)
    requestAnimationFrame(() => document.getElementById('data')?.scrollIntoView({ block: 'start' }))
  }
  const abort = useRef<AbortController | null>(null)
  const caseRef = useRef<HTMLDivElement>(null)

  function keepUpload(next: Upload) {
    nameUpload(next.id, next.name)
    setUpload(next)
    storeUploadId(next.id)
  }

  function uploaded(next: Upload) {
    keepUpload(next)
    abort.current?.abort()
    setRunning(false)
    setCurrent(null)
    setDbId(next.id)
  }

  function removeUpload() {
    if (!upload) return
    void deleteUpload(upload.id)
    storeUploadId(null)
    setUpload(null)
    if (dbId === upload.id) setDbId(databases[0] ?? 'formula_1')
  }

  useEffect(() => {
    const saved = storedUploadId()
    if (saved)
      void fetchUpload(saved).then((found) => {
        if (found) keepUpload(found)
        else storeUploadId(null)
      })
    fetchDatabases()
      .then((ids) => {
        setDatabases(ids)
        if (ids.length && !ids.includes(dbId) && !dbId.startsWith('u_')) setDbId(ids[0])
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
    const signal = open(question, dbId, false)
    try {
      await streamAsk(dbId, question, hint, apply, signal)
    } catch {
      if (!signal.aborted) apply({ type: 'error', message: 'The connection to the server was lost.' })
    } finally {
      if (!signal.aborted) setRunning(false)
    }
  }

  async function replay(id: number, list = examples, scroll = true) {
    const summary = list.find((e) => e.id === id)
    if (!summary) return
    setDbId(summary.db_id)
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
          onDbChange={setDbId}
          examples={examples}
          running={running}
          onAsk={ask}
          onReplay={replay}
          upload={upload}
          onUploaded={uploaded}
          onRemoveUpload={removeUpload}
          onBrowse={browse}
        />
        <div ref={caseRef} className="workspace__case">
          <CaseFile current={current} running={running} />
        </div>
      </div>

      {dbId && <TableBrowser key={dbId} dbId={dbId} table={browseTable} onTableChange={setBrowseTable} />}
    </>
  )
}
