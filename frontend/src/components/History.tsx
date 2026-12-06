import type { HistoryEntry } from '../history'

interface Props {
  entries: HistoryEntry[]
  running: boolean
  onOpen: (entry: HistoryEntry) => void
  onClear: () => void
}

const when = (at: number) =>
  new Date(at).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

function outcome(entry: HistoryEntry) {
  if (entry.done?.status === 'answered') return 'solved'
  if (entry.done?.status === 'unsolved') return 'closed unsolved'
  return entry.error ? 'stopped' : ''
}

/** The visitor's own past questions, newest first. Reopening one asks nothing new. */
export function History({ entries, running, onOpen, onClear }: Props) {
  function clear() {
    if (window.confirm(`Remove all ${entries.length} questions from your history? This can't be undone.`)) onClear()
  }

  return (
    <section className="history" aria-labelledby="history-title">
      <div className="history__head">
        <h2 id="history-title">Your history</h2>
        {entries.length > 0 && (
          <button type="button" className="link-button" onClick={clear} disabled={running}>
            Clear history
          </button>
        )}
      </div>
      {entries.length === 0 ? (
        <p className="muted">
          Questions you ask are kept here, in this browser only. Reopening one shows the whole case again and uses none
          of today’s questions.
        </p>
      ) : (
        <ul className="ruled">
          {entries.map((e) => (
            <li key={e.id}>
              <button type="button" className="example" onClick={() => onOpen(e)} disabled={running}>
                <span className="example__q">{e.question}</span>
                <span className="example__meta">
                  {[e.dbLabel, when(e.at), outcome(e)].filter(Boolean).join(' · ')}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
