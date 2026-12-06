import { useId, useRef, useState } from 'react'
import { addTables, uploadFiles, type Upload } from '../api'

const ANY_DATA = '.sqlite,.sqlite3,.db,.csv,.tsv,.xlsx'
const TABLES_ONLY = '.csv,.tsv,.xlsx'

interface Props {
  selected: Upload | null
  count: number // how many of their own databases the visitor has
  disabled: boolean
  onUploaded: (upload: Upload) => void // a new database
  onUpdated: (upload: Upload) => void // tables added to the selected one
  onRemove: (id: string) => void
}

/** The visitor's own data: the selected database with its tables, and uploads for new ones. */
export function UploadPanel({ selected, count, disabled, onUploaded, onUpdated, onRemove }: Props) {
  const newDatabase = (
    <FilePicker
      key="new"
      accept={ANY_DATA}
      help="Choose all its files at once: one SQLite file, or any mix of CSV and Excel files. Each CSV file and each Excel sheet becomes a table, with its first row as the column names. Up to 25 MB, kept privately for one hour."
      action="Upload"
      disabled={disabled}
      send={uploadFiles}
      onDone={onUploaded}
    />
  )

  if (!selected)
    return (
      <div className="upload">
        <p className="upload__title">No data of your own yet</p>
        {newDatabase}
      </div>
    )

  const until = new Date(selected.expires * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  return (
    <div className="own">
      <div className="upload upload--done">
        <ul className="upload__tables">
          {selected.tables.map((t) => (
            <li key={t.table}>
              <span className="upload__table">{t.table}</span>{' '}
              <span className="muted">
                {t.rows.toLocaleString()} {t.rows === 1 ? 'row' : 'rows'}, {t.columns.length}{' '}
                {t.columns.length === 1 ? 'column' : 'columns'}
              </span>
            </li>
          ))}
        </ul>
        <p className="muted">Only you can query it. It is deleted at {until}.</p>
        <details className="field field--hint">
          <summary>Add tables to this database</summary>
          <FilePicker
            key={selected.id}
            accept={TABLES_ONLY}
            help="CSV and Excel files. Each file and each sheet becomes a new table here; a name already in use gets a number. The hour still runs from the first upload."
            action="Add tables"
            disabled={disabled}
            send={(files) => addTables(selected.id, files)}
            onDone={onUpdated}
          />
        </details>
        <button type="button" className="link-button" onClick={() => onRemove(selected.id)} disabled={disabled}>
          Delete this database
        </button>
      </div>
      <details className="field field--hint">
        <summary>Upload another database</summary>
        {newDatabase}
      </details>
      {count > 1 && <p className="field__help">Switch between your {count} databases in the list above.</p>}
    </div>
  )
}

interface PickerProps {
  accept: string
  help: string
  action: string
  disabled: boolean
  send: (files: File[]) => Promise<Upload>
  onDone: (upload: Upload) => void
}

function FilePicker({ accept, help, action, disabled, send, onDone }: PickerProps) {
  const input = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const helpId = useId()

  async function submit() {
    if (!files.length) return
    setBusy(true)
    setError(null)
    try {
      onDone(await send(files))
      setFiles([])
      if (input.current) input.current.value = ''
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The upload failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="upload">
      <label className="field">
        <span className="field__label">Files</span>
        <input
          ref={input}
          type="file"
          accept={accept}
          multiple
          disabled={disabled || busy}
          aria-describedby={helpId}
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        />
        <span className="field__help" id={helpId}>
          {help}
        </span>
      </label>
      {error && (
        <p className="upload__error" role="alert">
          {error}
        </p>
      )}
      <button type="button" className="btn btn--quiet" onClick={submit} disabled={disabled || busy || !files.length}>
        {busy ? 'Uploading…' : action}
      </button>
    </div>
  )
}
