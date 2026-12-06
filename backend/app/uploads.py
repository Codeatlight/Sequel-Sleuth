"""Visitors' own databases: a SQLite file, or CSV and Excel files turned into one.

Each upload gets an unguessable id ("u_" and 24 hex digits) and its own folder under
data/uploads, laid out like the BIRD databases (<id>/<id>.sqlite), so the agent, the
query guard and the schema code work on it unchanged. Only someone who has the id can
use it, and it is deleted after settings.upload_ttl_minutes.
"""

import csv
import io
import json
import re
import secrets
import shutil
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, time as dtime
from pathlib import Path

from app.config import settings

ID_PATTERN = re.compile(r"^u_[0-9a-f]{24}$")
SQLITE_HEADER = b"SQLite format 3\x00"
SQLITE_EXTENSIONS = {".sqlite", ".sqlite3", ".db"}
TABLE_EXTENSIONS = {".csv", ".tsv", ".xlsx"}
MAX_COLUMNS = 100


class UploadError(ValueError):
    """The upload can't be used; the message is shown to the visitor."""


@dataclass
class Table:
    name: str
    columns: list[str]
    rows: list[list]


def is_upload_id(db_id: str) -> bool:
    return bool(ID_PATTERN.match(db_id))


def _folder(upload_id: str) -> Path:
    return settings.uploads_dir / upload_id


def _expired(meta: dict) -> bool:
    return time.time() - meta["created"] > settings.upload_ttl_minutes * 60


def get(upload_id: str) -> dict | None:
    """The upload's details, or None if it doesn't exist or has expired."""
    if not is_upload_id(upload_id):
        return None
    meta_file = _folder(upload_id) / "meta.json"
    if not meta_file.exists():
        return None
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    if _expired(meta):
        delete(upload_id)
        return None
    return meta


def delete(upload_id: str) -> None:
    if is_upload_id(upload_id):
        shutil.rmtree(_folder(upload_id), ignore_errors=True)


def remove_expired() -> None:
    if not settings.uploads_dir.exists():
        return
    for folder in settings.uploads_dir.iterdir():
        if folder.is_dir():
            get(folder.name)  # deletes it when expired or broken
            if is_upload_id(folder.name) and not (folder / "meta.json").exists():
                shutil.rmtree(folder, ignore_errors=True)


def create(files: list[tuple[str, bytes]]) -> dict:
    """Store the files as one database and return its details."""
    if not files:
        raise UploadError("Choose at least one file.")
    if sum(len(data) for _, data in files) > settings.max_upload_mb * 1024 * 1024:
        raise UploadError(f"The files add up to more than {settings.max_upload_mb} MB.")
    remove_expired()
    active = [f for f in settings.uploads_dir.iterdir() if f.is_dir()] if settings.uploads_dir.exists() else []
    if len(active) >= settings.max_active_uploads:
        raise UploadError("Too many databases are uploaded right now. Try again in a few minutes.")

    upload_id = "u_" + secrets.token_hex(12)
    folder = _folder(upload_id)
    folder.mkdir(parents=True)
    target = folder / f"{upload_id}.sqlite"
    try:
        sqlite_files = [f for f in files if f[1].startswith(SQLITE_HEADER)]
        if sqlite_files:
            if len(files) > 1:
                raise UploadError("Upload one SQLite file on its own, or only CSV and Excel files.")
            target.write_bytes(files[0][1])
            summary = _check_sqlite(target)
        else:
            tables: list[Table] = []
            for filename, data in files:
                tables.extend(_read_tables(filename, data))
            summary = _write_tables(target, tables)
        created = time.time()
        meta = {"id": upload_id, "name": _display_name(files), "created": created,
                "expires": created + settings.upload_ttl_minutes * 60, "tables": summary}
        (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        return meta
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def add_tables(upload_id: str, files: list[tuple[str, bytes]]) -> dict:
    """Add CSV and Excel tables to an upload the visitor already has. Its hour runs on unchanged."""
    meta = get(upload_id)
    if meta is None:
        raise LookupError(upload_id)
    if not files:
        raise UploadError("Choose at least one file.")
    if any(data.startswith(SQLITE_HEADER) for _, data in files):
        raise UploadError("Only CSV and Excel files can be added to a database. Upload a SQLite file as a new database.")
    target = _folder(upload_id) / f"{upload_id}.sqlite"
    if target.stat().st_size + sum(len(data) for _, data in files) > settings.max_upload_mb * 1024 * 1024:
        raise UploadError(f"With these files the database would be over {settings.max_upload_mb} MB.")
    tables: list[Table] = []
    for filename, data in files:
        tables.extend(_read_tables(filename, data))
    existing = {t["table"].lower() for t in meta["tables"]}
    meta["tables"] = meta["tables"] + _write_tables(target, tables, existing)
    (_folder(upload_id) / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    return meta


def _display_name(files: list[tuple[str, bytes]]) -> str:
    stems = [Path(name).stem or "upload" for name, _ in files]
    return stems[0] if len(stems) == 1 else f"{stems[0]} and {len(stems) - 1} more"


# ---------- A SQLite file ----------

def _check_sqlite(path: Path) -> list[dict]:
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise UploadError("This SQLite file is damaged.")
            names = [r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            if not names:
                raise UploadError("This SQLite file has no tables.")
            if len(names) > settings.max_upload_tables:
                raise UploadError(f"This file has {len(names)} tables; the limit is {settings.max_upload_tables}.")
            summary = []
            for name in names:
                quoted = '"' + name.replace('"', '""') + '"'
                columns = [c[1] for c in conn.execute(f"PRAGMA table_info({quoted})")]
                rows = conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
                summary.append({"table": name, "columns": columns, "rows": rows})
            return summary
        finally:
            conn.close()
    except sqlite3.DatabaseError as err:
        raise UploadError("This file could not be read as a SQLite database.") from err


# ---------- CSV and Excel files ----------

def _read_tables(filename: str, data: bytes) -> list[Table]:
    suffix = Path(filename).suffix.lower()
    if suffix in SQLITE_EXTENSIONS:
        raise UploadError(f"{filename} is not a SQLite database.")
    if suffix not in TABLE_EXTENSIONS:
        raise UploadError(f"{filename}: upload .sqlite, .db, .csv, .tsv or .xlsx files.")
    if suffix == ".xlsx":
        return _read_excel(filename, data)
    return [_read_csv(filename, data, "\t" if suffix == ".tsv" else None)]


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _read_csv(filename: str, data: bytes, delimiter: str | None) -> Table:
    text = _decode(data)
    if delimiter is None:
        # The separator is whichever of these the header row uses most; commas when it has none
        header = text.split("\n", 1)[0]
        delimiter = max(",;\t|", key=header.count) if any(c in header for c in ",;\t|") else ","
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    return _table(Path(filename).stem, rows, filename)


def _read_excel(filename: str, data: bytes) -> list[Table]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as err:
        raise UploadError(f"{filename} could not be read as an Excel file.") from err
    tables = []
    try:
        for sheet in book.worksheets:
            rows = [list(r) for r in sheet.iter_rows(values_only=True)]
            rows = [r for r in rows if any(v not in (None, "") for v in r)]
            if rows:
                name = Path(filename).stem if len(book.worksheets) == 1 else sheet.title
                tables.append(_table(name, rows, f"{filename} ({sheet.title})"))
    finally:
        book.close()
    if not tables:
        raise UploadError(f"{filename} has no data.")
    return tables


def _table(name: str, rows: list[list], source: str) -> Table:
    if len(rows) < 2:
        raise UploadError(f"{source} needs a header row and at least one row of data.")
    header, body = rows[0], rows[1:]
    width = max(len(header), *(len(r) for r in body))
    if width > MAX_COLUMNS:
        raise UploadError(f"{source} has {width} columns; the limit is {MAX_COLUMNS}.")
    columns = _unique([_clean_column(header[i] if i < len(header) else None, i) for i in range(width)])
    body = [[_cell(r[i]) if i < len(r) else None for i in range(width)] for r in body]
    return Table(name, columns, body)


def _clean_column(value, index: int) -> str:
    text = " ".join(str(value).split()) if value not in (None, "") else ""
    return text[:60] or f"column_{index + 1}"


def _unique(names: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    result = []
    for name in names:
        key = name.lower()
        seen[key] = seen.get(key, 0) + 1
        result.append(name if seen[key] == 1 else f"{name}_{seen[key]}")
    return result


def _cell(value):
    if isinstance(value, str):
        value = value.strip()
        return value or None
    if isinstance(value, (datetime, date, dtime)):
        return value.isoformat()
    return value


def _table_name(name: str, taken: set[str]) -> str:
    base = re.sub(r"[^0-9a-zA-Z]+", "_", name).strip("_").lower() or "table"
    if base[0].isdigit():
        base = "t_" + base
    candidate, n = base, 1
    while candidate in taken:
        n += 1
        candidate = f"{base}_{n}"
    taken.add(candidate)
    return candidate


def _column_type(values: list) -> str:
    present = [v for v in values if v is not None]
    if not present:
        return "TEXT"
    if all(isinstance(v, bool) or _is_int(v) for v in present):
        return "INTEGER"
    if all(_is_number(v) for v in present):
        return "REAL"
    return "TEXT"


def _is_int(value) -> bool:
    if isinstance(value, int):
        return True
    return isinstance(value, str) and re.fullmatch(r"[-+]?\d{1,18}", value) is not None


def _is_number(value) -> bool:
    if isinstance(value, (int, float)):
        return True
    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def _convert(value, column_type: str):
    if value is None or column_type == "TEXT":
        return value if value is None or isinstance(value, str) else str(value)
    return int(value) if column_type == "INTEGER" else float(value)


def _write_tables(path: Path, tables: list[Table], taken: set[str] | None = None) -> list[dict]:
    """Write the tables into the database at path. taken holds the (lowercase) names already in it."""
    taken = set(taken or ())
    if not tables:
        raise UploadError("No tables were found in these files.")
    if len(taken) + len(tables) > settings.max_upload_tables:
        raise UploadError(f"That would make {len(taken) + len(tables)} tables; the limit is {settings.max_upload_tables}.")
    conn = sqlite3.connect(path)
    summary = []
    try:
        for table in tables:
            name = _table_name(table.name, taken)
            types = [_column_type([r[i] for r in table.rows]) for i in range(len(table.columns))]
            columns_sql = ", ".join('"' + c.replace('"', '""') + f'" {t}' for c, t in zip(table.columns, types))
            conn.execute(f'CREATE TABLE "{name}" ({columns_sql})')
            marks = ", ".join("?" * len(table.columns))
            conn.executemany(f'INSERT INTO "{name}" VALUES ({marks})',
                             ([_convert(v, t) for v, t in zip(row, types)] for row in table.rows))
            summary.append({"table": name, "columns": table.columns, "rows": len(table.rows)})
        conn.commit()
    finally:
        conn.close()
    return summary
