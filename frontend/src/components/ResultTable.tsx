const SHOWN_ROWS = 50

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
  if (rows.length === 0) return <p className="muted">{empty}</p>
  // A column is numeric when every value in it is a number or empty
  const numeric = columns.map((_, i) => rows.every((r) => r[i] === null || typeof r[i] === 'number'))
  const shown = rows.slice(0, SHOWN_ROWS)
  const more = rows.length > shown.length || truncated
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
      {more && (
        <p className="muted table-note">
          Showing {shown.length} of {rows.length}
          {truncated ? '+' : ''} rows.
        </p>
      )}
    </div>
  )
}
