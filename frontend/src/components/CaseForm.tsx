import { useEffect, useState, type FormEvent } from 'react'
import { fetchSchema, type ExampleSummary, type Limits, type TableSchema, type Upload } from '../api'
import { DATABASES, dbName } from '../labels'
import type { HistoryEntry } from '../history'
import { History } from './History'
import { UploadPanel } from './UploadPanel'

export type Source = 'preloaded' | 'own'

interface Props {
  databases: string[]
  dbId: string
  onDbChange: (dbId: string) => void
  examples: ExampleSummary[]
  running: boolean
  limits: Limits | null
  evidence: string
  onAsk: (question: string, hint: string) => void
  onReplay: (id: number) => void
  source: Source
  onSourceChange: (source: Source) => void
  uploads: Upload[]
  onUploaded: (upload: Upload) => void
  onUpdated: (upload: Upload) => void
  onRemoveUpload: (id: string) => void
  onBrowse: (table: string) => void
  history: HistoryEntry[]
  onOpenHistory: (entry: HistoryEntry) => void
  onClearHistory: () => void
}

export function CaseForm({
  databases, dbId, onDbChange, examples, running, limits, evidence, onAsk, onReplay, source, onSourceChange, uploads,
  onUploaded, onUpdated, onRemoveUpload, onBrowse, history, onOpenHistory, onClearHistory,
}: Props) {
  const selected = uploads.find((u) => u.id === dbId) ?? null
  const [question, setQuestion] = useState('')
  const [hint, setHint] = useState('')
  const outOfAsks = limits?.asks_left === 0

  function submit(event: FormEvent) {
    event.preventDefault()
    if (question.trim().length >= 3) onAsk(question.trim(), hint.trim())
  }

  return (
    <div className="desk">
      <form className="ask" onSubmit={submit} aria-labelledby="ask-title">
        <h2 id="ask-title">Open a case</h2>
        <label className="field">
          <span className="field__label">Data source</span>
          <select value={source} onChange={(e) => onSourceChange(e.target.value as Source)} disabled={running}>
            <option value="preloaded">Preloaded databases ({databases.length})</option>
            <option value="own">Your own data ({uploads.length})</option>
          </select>
        </label>
        {source === 'preloaded' ? (
          <label className="field field--pop" key="preloaded">
            <span className="field__label">Database</span>
            <select value={dbId} onChange={(e) => onDbChange(e.target.value)} disabled={running} aria-describedby="db-about">
              {databases.map((id) => (
                <option key={id} value={id}>
                  {dbName(id)}
                </option>
              ))}
            </select>
            <span className="field__help" id="db-about">
              {DATABASES[dbId]?.about ?? ''}
            </span>
          </label>
        ) : (
          <div className="own-data field--pop" key="own">
            {uploads.length > 0 && (
              <label className="field">
                <span className="field__label">Your database</span>
                <select value={dbId} onChange={(e) => onDbChange(e.target.value)} disabled={running}>
                  {uploads.map((u) => (
                    <option key={u.id} value={u.id}>
                      {u.name} ({u.tables.length} {u.tables.length === 1 ? 'table' : 'tables'})
                    </option>
                  ))}
                </select>
              </label>
            )}
            <UploadPanel
              selected={selected}
              count={uploads.length}
              disabled={running}
              onUploaded={onUploaded}
              onUpdated={onUpdated}
              onRemove={onRemoveUpload}
            />
          </div>
        )}
        <label className="field">
          <span className="field__label">Your question</span>
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            rows={3}
            maxLength={500}
            required
            minLength={3}
            placeholder={selected ? 'Ask anything about your tables' : 'Which driver has won the most races?'}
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
        <button className="btn" type="submit" disabled={running || outOfAsks || !dbId || question.trim().length < 3}>
          {running ? 'Investigating…' : 'Investigate'}
        </button>
        {limits && (
          <p className={`asks-left${outOfAsks ? ' asks-left--none' : ''}`} aria-live="polite">
            {outOfAsks
              ? 'No new questions left today. The solved cases below still replay, and new questions open again tomorrow.'
              : `${limits.asks_left} of ${limits.asks_per_day} new ${limits.asks_per_day === 1 ? 'question' : 'questions'} left today. Solved cases replay free.`}
          </p>
        )}
      </form>

      <History entries={history} running={running} onOpen={onOpenHistory} onClear={onClearHistory} />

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

      {dbId && (
        <SchemaPanel key={`${dbId}:${selected?.tables.length ?? 0}`} dbId={dbId} evidence={evidence} onBrowse={onBrowse} />
      )}
    </div>
  )
}

/** Whether a query names this table, as a whole word, quoted or not. */
function mentions(sql: string, table: string) {
  const name = table.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return new RegExp(`(^|[^\\w])[\`"\\[]?${name}[\`"\\]]?($|[^\\w])`, 'i').test(sql)
}

function SchemaPanel({ dbId, evidence, onBrowse }: { dbId: string; evidence: string; onBrowse: (table: string) => void }) {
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

  const used = new Set(evidence && tables ? tables.filter((t) => mentions(evidence, t.table)).map((t) => t.table) : [])

  return (
    <details className="schema">
      <summary>
        Tables in {dbName(dbId)}
        {used.size > 0 && <span className="schema__count"> · {used.size} in evidence</span>}
      </summary>
      {error && <p className="muted">The table list could not be loaded.</p>}
      {!tables && !error && <p className="muted">Loading tables…</p>}
      {tables && (
        <ul className="schema__list">
          {tables.map((t) => (
            <li key={t.table} className={used.has(t.table) ? 'schema__item--used' : undefined}>
              <button type="button" className="schema__table" onClick={() => onBrowse(t.table)}>
                {t.table}
                <span className="visually-hidden">{used.has(t.table) ? ', used in this case' : ''}: see its rows</span>
              </button>
              {used.has(t.table) && (
                <span className="evidence-tag" aria-hidden="true">
                  Evidence
                </span>
              )}
              <span className="schema__cols">{t.columns.map((c) => c.name).join(', ')}</span>
            </li>
          ))}
        </ul>
      )}
    </details>
  )
}
