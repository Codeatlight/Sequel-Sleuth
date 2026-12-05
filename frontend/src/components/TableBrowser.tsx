import { useEffect, useState } from 'react'
import { fetchRows, fetchSchema, type RowsPage } from '../api'
import { dbName } from '../labels'
import { ResultTable } from './ResultTable'

const PAGE_SIZE = 50

interface Props {
  dbId: string
  table: string | null
  onTableChange: (table: string) => void
}

/** Page through a table's rows, to check an answer against the data itself. */
export function TableBrowser({ dbId, table, onTableChange }: Props) {
  const [tables, setTables] = useState<string[]>([])
  const [offset, setOffset] = useState(0)
  const [page, setPage] = useState<RowsPage | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    setTables([])
    fetchSchema(dbId)
      .then((schema) => live && setTables(schema.map((t) => t.table)))
      .catch(() => live && setTables([]))
    return () => {
      live = false
    }
  }, [dbId])

  const current = table && tables.includes(table) ? table : tables[0] ?? null

  // A different table starts at its first page (the parent remounts this for a new database)
  const [pagedTable, setPagedTable] = useState(current)
  if (pagedTable !== current) {
    setPagedTable(current)
    setOffset(0)
  }

  useEffect(() => {
    if (!current || pagedTable !== current) return
    let live = true
    setLoading(true)
    setError(null)
    fetchRows(dbId, current, offset, PAGE_SIZE)
      .then((rows) => live && setPage(rows))
      .catch((err) => live && setError(err instanceof Error ? err.message : 'The rows could not be loaded.'))
      .finally(() => live && setLoading(false))
    return () => {
      live = false
    }
  }, [dbId, current, pagedTable, offset])

  const shown = page && page.table === current ? page : null
  const first = shown && shown.total ? shown.offset + 1 : 0
  const last = shown ? shown.offset + shown.rows.length : 0

  return (
    <section id="data" className="browser container" aria-labelledby="browser-title" data-reveal>
      <div className="browser__head">
        <div className="browser__intro">
          <h2 id="browser-title">Look at the data</h2>
          <p>Check an answer against the rows themselves. Every table in {dbName(dbId)} can be read here, a page at a time.</p>
        </div>
        <label className="field browser__pick">
          <span className="field__label">Table</span>
          <select value={current ?? ''} onChange={(e) => onTableChange(e.target.value)} disabled={!tables.length}>
            {tables.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <p className="upload__error" role="alert">
          {error}
        </p>
      )}
      {!shown && !error && <p className="muted">Loading rows…</p>}
      {shown && (
        <div className={loading ? 'browser__rows browser__rows--loading' : 'browser__rows'} aria-busy={loading}>
          <ResultTable
            columns={shown.columns}
            rows={shown.rows}
            truncated={false}
            label={`Rows of ${current}`}
            empty="This table has no rows."
          />
          <div className="pager">
            <p className="muted" aria-live="polite">
              Rows {first.toLocaleString('en-IN')}–{last.toLocaleString('en-IN')} of {shown.total.toLocaleString('en-IN')}
            </p>
            <div className="pager__buttons">
              <button
                type="button"
                className="link-button"
                onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                disabled={loading || offset === 0}
              >
                Previous page
              </button>
              <button
                type="button"
                className="link-button"
                onClick={() => setOffset(offset + PAGE_SIZE)}
                disabled={loading || last >= shown.total}
              >
                Next page
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
