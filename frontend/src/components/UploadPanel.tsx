import { useRef, useState } from 'react'
import { uploadFiles, type Upload } from '../api'

const ACCEPT = '.sqlite,.sqlite3,.db,.csv,.tsv,.xlsx'

interface Props {
  upload: Upload | null
  disabled: boolean
  onUploaded: (upload: Upload) => void
  onRemove: () => void
}

/** Lets a visitor question their own SQLite, CSV or Excel data. */
export function UploadPanel({ upload, disabled, onUploaded, onRemove }: Props) {
  const input = useRef<HTMLInputElement>(null)
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function send() {
    if (!files.length) return
    setBusy(true)
    setError(null)
    try {
      onUploaded(await uploadFiles(files))
      setFiles([])
      if (input.current) input.current.value = ''
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The upload failed.')
    } finally {
      setBusy(false)
    }
  }

  if (upload) {
    const until = new Date(upload.expires * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    return (
      <div className="upload upload--done">
        <p className="upload__title">Your data: {upload.name}</p>
        <ul className="upload__tables">
          {upload.tables.map((t) => (
            <li key={t.table}>
              <span className="upload__table">{t.table}</span>{' '}
              <span className="muted">
                {t.rows.toLocaleString()} {t.rows === 1 ? 'row' : 'rows'}, {t.columns.length}{' '}
                {t.columns.length === 1 ? 'column' : 'columns'}
              </span>
            </li>
          ))}
        </ul>
        <p className="muted">
          Only you can query it. It is deleted at {until}. To add more tables, delete it and upload all the files
          together.
        </p>
        <button type="button" className="link-button" onClick={onRemove} disabled={disabled}>
          Delete it now
        </button>
      </div>
    )
  }

  return (
    <div className="upload">
      <label className="field">
        <span className="field__label">Files</span>
        <input
          ref={input}
          type="file"
          accept={ACCEPT}
          multiple
          disabled={disabled || busy}
          aria-describedby="upload-help"
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        />
        <span className="field__help" id="upload-help">
          Choose all your files at once: one SQLite file, or any mix of CSV and Excel files. Each CSV file and each Excel
          sheet becomes a table, with its first row as the column names. Up to 25 MB, kept privately for one hour.
        </span>
      </label>
      {error && (
        <p className="upload__error" role="alert">
          {error}
        </p>
      )}
      <button type="button" className="btn btn--quiet" onClick={send} disabled={disabled || busy || !files.length}>
        {busy ? 'Uploading…' : 'Upload'}
      </button>
    </div>
  )
}
