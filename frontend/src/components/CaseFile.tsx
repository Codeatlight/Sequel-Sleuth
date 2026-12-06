import type { Done, Step } from '../api'
import { clueSql, clueTitle, dbName, isClue } from '../labels'
import { ResultTable } from './ResultTable'
import { Typewriter } from './Typewriter'

export interface Case {
  question: string
  dbId: string
  steps: Step[]
  done: Done | null
  error: string | null
  replay: boolean
  fromHistory?: boolean
}

export function CaseFile({ current, running }: { current: Case | null; running: boolean }) {
  if (!current) return <EmptyCase />

  const clues = current.steps.filter(isClue)
  const unsolved = current.steps.find((s) => s.kind === 'unsolved')
  return (
    <article className="case" aria-busy={running}>
      <header className="case__head">
        <p className="case__db">
          {dbName(current.dbId)} {current.replay && (
            <span className="case__tag">{current.fromHistory ? 'From your history' : 'Replay of a saved case'}</span>
          )}
        </p>
        <h2 className="case__question">{current.question}</h2>
      </header>

      <section aria-labelledby="clues-title">
        <h3 id="clues-title" className="case__label">
          What the agent did
        </h3>
        <ol className="clues">
          {clues.map((step, i) => (
            <Clue key={i} step={step} />
          ))}
          {running && (
            <li className="clue clue--pending" aria-live="polite">
              <span className="clue__title">Investigating</span>
              <svg className="sweep" viewBox="0 0 28 24" aria-hidden="true">
                <circle cx="10" cy="10" r="6.5" fill="none" stroke="currentColor" strokeWidth="2.6" />
                <path d="M14.8 14.8 L20 20" stroke="currentColor" strokeWidth="3.4" strokeLinecap="round" />
              </svg>
            </li>
          )}
          {!running && clues.length === 0 && !current.error && <li className="clue">No steps were recorded.</li>}
        </ol>
      </section>

      {current.error && (
        <section className="well well--error" role="alert">
          <h3>The investigation stopped</h3>
          <p>{current.error}</p>
        </section>
      )}

      {current.done?.status === 'answered' && <Verdict done={current.done} />}

      {(unsolved || current.done?.status === 'unsolved') && (
        <section className="unsolved" aria-labelledby="unsolved-title">
          <div className="unsolved__text">
            <h3 id="unsolved-title" className="unsolved__stamp">
              Case unsolved
            </h3>
            <p>{unsolved?.reason || 'The agent could not find a reliable answer, so it gave none.'}</p>
          </div>
          <div className="unsolved__screen halftone" aria-hidden="true" />
        </section>
      )}
    </article>
  )
}

function Clue({ step }: { step: Step }) {
  const sql = clueSql(step)
  const output = step.output ?? step.error ?? ''
  const failed = output.startsWith('Error') || step.ok === false
  const hasDetail = Boolean(sql || output)
  return (
    <li className={`clue ${failed ? 'clue--failed' : ''}`}>
      {hasDetail ? (
        <details>
          <summary className="clue__title">{clueTitle(step)}</summary>
          <div className="clue__body">
            {sql && <pre className="code">{sql}</pre>}
            {output && <pre className="output">{output}</pre>}
          </div>
        </details>
      ) : (
        <span className="clue__title">{clueTitle(step)}</span>
      )}
    </li>
  )
}

function Verdict({ done }: { done: Done }) {
  return (
    <section className="verdict" aria-labelledby="verdict-title">
      <p className="stamp" aria-hidden="true">
        Case solved
      </p>
      <h3 id="verdict-title" className="case__label">
        Verdict
      </h3>
      <p className="verdict__answer">{done.answer ?? 'The query below answers the question.'}</p>
      <h3 className="case__label">Evidence</h3>
      {done.sql && <Typewriter text={done.sql} />}
      <ResultTable columns={done.columns} rows={done.rows} truncated={done.truncated} />
    </section>
  )
}

function EmptyCase() {
  return (
    <article className="case case--empty">
      <h2 className="case__question">No case open yet</h2>
      <p className="lead">
        Ask your own question on the left, or replay a solved case to watch how the agent works it out, step by step.
      </p>
    </article>
  )
}
