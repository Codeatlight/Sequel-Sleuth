import { DATABASES } from '../labels'
import { useRef } from 'react'
import { useCountUp } from '../motion'
import { Lens } from './Lens'
import { HowItWorks } from './About'

// A real saved case (backend/app/examples.json), shown as it appears in the tool
const SAMPLE = {
  db: 'Formula 1',
  question: 'Which driver has won the most races?',
  clues: ['Tested a query', 'Submitted the final query'],
  answer: 'Michael Schumacher has won the most races.',
  sql: `SELECT d.forename, d.surname
FROM results r
JOIN drivers d ON r.driverId = d.driverId
WHERE r.position = 1
GROUP BY r.driverId
ORDER BY COUNT(*) DESC
LIMIT 1;`,
}

// Locked test result and the practice-set comparison (reports/eval/)
const BY_DIFFICULTY: [string, string][] = [
  ['Simple questions', '65.8%'],
  ['Moderate questions', '55.0%'],
  ['Challenging questions', '39.8%'],
]

const LIMITS: [string, string][] = [
  ['Read-only', 'Every database opens in read-only mode, and anything other than one SELECT is refused before it runs.'],
  ['Short and small', 'A query stops after 5 seconds and returns at most 200 rows.'],
  ['Free to try', 'Each visitor can ask 5 new questions a day. The solved cases replay as often as you like.'],
]

export function Home() {
  const sample = useRef<HTMLElement>(null)

  // Plays the sample case again from the first clue
  function replaySample() {
    const el = sample.current
    if (!el) return
    el.classList.remove('is-in')
    void el.offsetWidth // let the reset paint, so the entrance runs again
    el.classList.add('is-in')
  }

  return (
    <>
      <section className="hero container" aria-labelledby="hero-title">
        <div className="hero__text" data-reveal-group>
          <h1 id="hero-title">Answers that show their work</h1>
          <p className="hero__lead">
            SEQUEL Sleuth is an AI agent that answers plain-English questions about a database. It writes the SQL, tests
            it, and shows every step as evidence. When it can’t be sure, it says so instead of guessing.
          </p>
          <div className="hero__actions">
            <a className="btn" href="#/investigate">
              Open a case
            </a>
            <a className="link" href="#how">
              How the agent works
            </a>
          </div>
        </div>

        <figure className="sample" aria-label="A solved case from the tool" data-reveal ref={sample}>
          <p className="case__db">
            {SAMPLE.db} <span className="case__tag">Solved case</span>
            <button type="button" className="link-button sample__replay" onClick={replaySample}>
              Replay the case
            </button>
          </p>
          <p className="sample__question">{SAMPLE.question}</p>
          <ol className="clues">
            {SAMPLE.clues.map((c) => (
              <li key={c} className="clue">
                <span className="clue__title sample__clue">{c}</span>
              </li>
            ))}
          </ol>
          <div className="verdict">
            <p className="stamp" aria-hidden="true">
              Case solved
            </p>
            <p className="case__label">Verdict</p>
            <p className="verdict__answer">{SAMPLE.answer}</p>
            <Lens>
              <pre className="code code--evidence">
                <code>{SAMPLE.sql}</code>
              </pre>
            </Lens>
            <p className="sample__hint">Hold the pointer over the evidence to look closer.</p>
          </div>
        </figure>
      </section>

      <section id="results" className="results container" aria-labelledby="results-title">
        <div className="results__figure" data-reveal-group>
          <h2 id="results-title">Results</h2>
          <CountUp value={55} decimals={1} suffix="%" className="results__number" />
          <p className="results__caption">
            of 400 held-out questions answered correctly, scored once on the BIRD Mini-Dev benchmark.
          </p>
        </div>
        <div className="results__detail" data-reveal-group>
          <p>
            An answer counts only when its query returns the same rows as the benchmark’s correct query. For comparison,
            the benchmark’s published GPT-4 baseline scores 47.8%. This agent runs on GPT-OSS 120B, an open model, on a
            free tier.
          </p>
          <dl className="figures ruled">
            {BY_DIFFICULTY.map(([label, value]) => (
              <div key={label} className="figures__row">
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <p>
            After the test, the agent gained a final turn and stricter output rules. On the same 98 practice questions,
            that lifted accuracy from 48.0% to 53.1% and cut unsolved cases from 11.2% to 6.1%.
          </p>
        </div>
      </section>

      <HowItWorks />

      <section id="databases" className="dbs container" aria-labelledby="dbs-title">
        <div className="dbs__intro" data-reveal-group>
          <h2 id="dbs-title">Eleven databases</h2>
          <p>
            Real data from schools, sport, banking, medicine and more. Pick one to open a case about it.
          </p>
        </div>
        <ul className="dbs__list" data-reveal-group>
          {Object.entries(DATABASES).map(([id, db]) => (
            <li key={id}>
              <a className="dbs__item" href={`#/investigate?db=${id}`}>
                <span className="dbs__name">{db.name}</span>
                <span className="dbs__about">{db.about}</span>
              </a>
            </li>
          ))}
        </ul>
      </section>

      <section className="limits container" aria-labelledby="limits-title">
        <h2 id="limits-title" data-reveal>It can look, never touch</h2>
        <dl className="limits__list" data-reveal-group>
          {LIMITS.map(([name, what]) => (
            <div key={name} className="limits__row">
              <dt>{name}</dt>
              <dd>{what}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="close halftone" aria-labelledby="close-title">
        <div className="container close__inner" data-reveal-group>
          <h2 id="close-title">Bring it a question</h2>
          <a className="btn" href="#/investigate">
            Open a case
          </a>
        </div>
      </section>
    </>
  )
}

function CountUp({ value, decimals, suffix, className }: { value: number; decimals: number; suffix: string; className: string }) {
  const { ref, shown } = useCountUp(value)
  const final = `${value.toFixed(decimals)}${suffix}`
  return (
    <p className={className} ref={(el) => { ref.current = el }}>
      <span aria-hidden="true">{`${shown.toFixed(decimals)}${suffix}`}</span>
      <span className="visually-hidden">{final}</span>
    </p>
  )
}