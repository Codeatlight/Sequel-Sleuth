import { useEffect, useRef, useState } from 'react'
import { fetchDatabases, fetchExample, fetchExamples, streamAsk, type CaseEvent, type ExampleSummary } from './api'
import { CaseFile, type Case } from './components/CaseFile'
import { CaseForm } from './components/CaseForm'
import { Footer, HowItWorks } from './components/About'

// Pause between clues when replaying a saved case, so it reads like the live agent
const REPLAY_STEP_MS = 650

export default function App() {
  const [databases, setDatabases] = useState<string[]>([])
  const [dbId, setDbId] = useState('formula_1')
  const [examples, setExamples] = useState<ExampleSummary[]>([])
  const [current, setCurrent] = useState<Case | null>(null)
  const [running, setRunning] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const abort = useRef<AbortController | null>(null)
  const caseRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    fetchDatabases()
      .then((ids) => {
        setDatabases(ids)
        if (ids.length && !ids.includes(dbId)) setDbId(ids[0])
      })
      .catch(() => setLoadError('The server could not be reached. It may be waking up; try again in a minute.'))
    fetchExamples()
      .then((list) => {
        setExamples(list)
        // Open with a solved case playing, so a first-time visitor sees the agent at work
        const first = list.find((e) => e.status === 'answered')
        if (first) void replay(first.id, list, false)
      })
      .catch(() => setExamples([]))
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
    } catch (err) {
      if (!signal.aborted) apply({ type: 'error', message: 'The connection to the server was lost.' })
      void err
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
      <header className="topbar">
        <div className="container topbar__inner">
          <a className="wordmark" href="#top">
            SEQUEL Sleuth
          </a>
          <nav aria-label="Main">
            <a href="#how">How it works</a>
            <a href="https://github.com/Codeatlight" rel="noreferrer">
              GitHub
            </a>
          </nav>
        </div>
      </header>

      <main id="top">
        <section className="intro container">
          <h1>Answers that show their work</h1>
          <p className="lead">
            Ask a question about one of 11 real databases. An AI agent investigates with SQL, files each step it takes as
            a clue, and closes the case unsolved when it can’t be sure.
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
          />
          <div ref={caseRef} className="workspace__case">
            <CaseFile current={current} running={running} />
          </div>
        </div>

        <HowItWorks />
      </main>
      <Footer />
    </>
  )
}
