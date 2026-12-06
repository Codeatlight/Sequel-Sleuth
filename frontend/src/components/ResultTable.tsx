import { useState } from 'react'

const PAGE_ROWS = 50
const n = (x: number) => x.toLocaleString('en-IN')

function cell(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'number') return Number.isInteger(value) ? value.toLocaleString('en-IN') : value.toLocaleString('en-IN', { maximumFractionDigits: 4 })
  return String(value)
}

interface Props {
  columns: string[]
  rows: unknown[][]
  truncated: boolean
  label?: string
  empty?: string
}

export function ResultTable({ columns, rows, truncated, label = 'Query result', empty = 'The query returned no rows.' }: Props) {
  const [page, setPage] = useState(0)
  // New rows (another answer) start again at the first page
  const [seen, setSeen] = useState(rows)
  if (seen !== rows) {
    setSeen(rows)
    setPage(0)
  }
  if (rows.length === 0) return <p className="muted">{empty}</p>
  // A column is numeric when every value in it is a number or empty
  const numeric = columns.map((_, i) => rows.every((r) => r[i] === null || typeof r[i] === 'number'))
  const pages = Math.ceil(rows.length / PAGE_ROWS)
  const start = Math.min(page, pages - 1) * PAGE_ROWS
  const shown = rows.slice(start, start + PAGE_ROWS)
  return (
    <div className="table-wrap" tabIndex={0} role="region" aria-label={label}>
      <table className="result">
        <thead>
          <tr>
            {columns.map((c, i) => (
              <th key={i} scope="col" className={numeric[i] ? 'num' : undefined}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {shown.map((row, r) => (
            <tr key={r}>
              {row.map((v, i) => (
                <td key={i} className={numeric[i] ? 'num' : undefined}>
                  {cell(v)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {pages > 1 && (
        <div className="pager table-note">
          <p className="muted" aria-live="polite">
            Rows {n(start + 1)}–{n(start + shown.length)} of {n(rows.length)}
            {truncated ? '+' : ''}
          </p>
          <div className="pager__buttons">
            <button type="button" className="link-button" onClick={() => setPage(start / PAGE_ROWS - 1)} disabled={start === 0}>
              Previous page
            </button>
            <button
              type="button"
              className="link-button"
              onClick={() => setPage(start / PAGE_ROWS + 1)}
              disabled={start + PAGE_ROWS >= rows.length}
            >
              Next page
            </button>
          </div>
        </div>
      )}
      {truncated && (
        <p className="muted table-note">
          {pages > 1 ? 'The query returned more rows than this; only the first ' + n(rows.length) + ' are kept.' : 'The query returned more rows than shown.'}
        </p>
      )}
    </div>
  )
}
