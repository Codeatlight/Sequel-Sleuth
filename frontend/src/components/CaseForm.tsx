import { useEffect, useState, type FormEvent } from 'react'
import { fetchSchema, type ExampleSummary, type TableSchema, type Upload } from '../api'
import { DATABASES, dbName } from '../labels'
import { UploadPanel } from './UploadPanel'

interface Props {
  databases: string[]
  dbId: string
  onDbChange: (dbId: string) => void
  examples: ExampleSummary[]
  running: boolean
  onAsk: (question: string, hint: string) => void
  onReplay: (id: number) => void
  upload: Upload | null
  onUploaded: (upload: Upload) => void
  onRemoveUpload: () => void
  onBrowse: (table: string) => void
}

export function CaseForm({
  databases, dbId, onDbChange, examples, running, onAsk, onReplay, upload, onUploaded, onRemoveUpload, onBrowse,
}: Props) {
  const [question, setQuestion] = useState('')
  const [hint, setHint] = useState('')

  function submit(event: FormEvent) {
    event.preventDefault()
    if (question.trim().length >= 3) onAsk(question.trim(), hint.trim())
  }

  return (
    <div className="desk">
      <form className="ask" onSubmit={submit} aria-labelledby="ask-title">
        <h2 id="ask-title">Open a case</h2>
        <label className="field">
          <span className="field__label">Database</span>
          <select value={dbId} onChange={(e) => onDbChange(e.target.value)} disabled={running}>
            {upload && <option value={upload.id}>{upload.name} (your data)</option>}
            {databases.map((id) => (
              <option key={id} value={id}>
                {dbName(id)}
              </option>
            ))}
          </select>
          <span className="field__help" id="db-about">
            {DATABASES[dbId]?.about ?? (upload?.id === dbId ? 'Your own data' : '')}
          </span>
        </label>
        <details className="field field--hint" open={Boolean(upload) || undefined}>
          <summary>Use your own data</summary>
          <UploadPanel upload={upload} disabled={running} onUploaded={onUploaded} onRemove={onRemoveUpload} />
        </details>
        <label className="field">
          <span className="field__label">Your question</span>
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={3}
            maxLength={500}
            required
            minLength={3}
            placeholder={upload?.id === dbId ? 'Ask anything about your tables' : 'Which driver has won the most races?'}
            disabled={running}
          />
        </label>
        <details className="field field--hint">
          <summary>Add a hint</summary>
          <label className="field">
            <span className="field__label">Hint for the agent</span>
            <input
              value={hint}
              onChange={(e) => setHint(e.target.value)}
              maxLength={500}
              placeholder="For example: a win means position = 1"
              disabled={running}
            />
          </label>
        </details>
        <button className="btn" type="submit" disabled={running || question.trim().length < 3}>
          {running ? 'Investigating…' : 'Investigate'}
        </button>
      </form>

      {examples.length > 0 && (
        <section className="examples" aria-labelledby="examples-title">
          <h2 id="examples-title">Solved cases</h2>
          <ul className="ruled">
            {examples.map((e) => (
              <li key={e.id}>
                <button type="button" className="example" onClick={() => onReplay(e.id)} disabled={running}>
                  <span className="example__q">{e.question}</span>
                  <span className="example__meta">
                    {dbName(e.db_id)}
                    {e.status === 'unsolved' ? ', closed unsolved' : ''}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <SchemaPanel dbId={dbId} onBrowse={onBrowse} />
    </div>
  )
}

function SchemaPanel({ dbId, onBrowse }: { dbId: string; onBrowse: (table: string) => void }) {
  const [tables, setTables] = useState<TableSchema[] | null>(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    let live = true
    setTables(null)
    setError(false)
    if (dbId)
      fetchSchema(dbId)
        .then((t) => live && setTables(t))
        .catch(() => live && setError(true))
    return () => {
      live = false
    }
  }, [dbId])

  return (
    <details className="schema">
      <summary>Tables in {dbName(dbId)}</summary>
      {error && <p className="muted">The table list could not be loaded.</p>}
      {!tables && !error && <p className="muted">Loading tables…</p>}
      {tables && (
        <ul className="schema__list">
          {tables.map((t) => (
            <li key={t.table}>
              <button type="button" className="schema__table" onClick={() => onBrowse(t.table)}>
                {t.table}
                <span className="visually-hidden">: see its rows</span>
              </button>
              <span className="schema__cols">{t.columns.map((c) => c.name).join(', ')}</span>
            </li>
          ))}
        </ul>
      )}
    </details>
  )
}
