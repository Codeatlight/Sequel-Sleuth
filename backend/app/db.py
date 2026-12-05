"""Read-only access to the SQLite databases the agent is allowed to query."""

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

import sqlglot
from sqlglot import exp

from app.config import settings


class UnsafeQueryError(ValueError):
    """Raised when a query is anything other than a single read-only SELECT."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list]
    truncated: bool


def list_databases(root: Path | None = None) -> list[str]:
    root = root or settings.databases_dir
    if not root.exists():
        return []
    return sorted(p.name for p in root.iterdir() if (p / f"{p.name}.sqlite").exists())


def database_path(db_id: str, root: Path | None = None) -> Path:
    # Visitors' own databases (app/uploads.py) live in their own folder, in the same layout
    root = root or (settings.uploads_dir if db_id.startswith("u_") else settings.databases_dir)
    path = (root / db_id / f"{db_id}.sqlite").resolve()
    # Reject ids like "../x" that would point outside the databases folder
    if root.resolve() not in path.parents or not path.exists():
        raise FileNotFoundError(f"Unknown database: {db_id}")
    return path


def connect_read_only(path: Path) -> sqlite3.Connection:
    # mode=ro makes SQLite itself refuse writes, whatever the SQL says
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, check_same_thread=False)


def check_read_only(sql: str) -> None:
    """Second guard on top of mode=ro: allow exactly one SELECT statement."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="sqlite") if s is not None]
    except sqlglot.errors.ParseError as err:
        raise UnsafeQueryError(f"Could not parse SQL: {err}") from err
    if len(statements) != 1:
        raise UnsafeQueryError("Only one statement is allowed.")
    if not isinstance(statements[0], (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise UnsafeQueryError("Only SELECT queries are allowed.")


def run_query(
    db_id: str, sql: str, max_rows: int | None = None, timeout_s: float | None = None
) -> QueryResult:
    check_read_only(sql)
    max_rows = max_rows or settings.max_result_rows
    conn = connect_read_only(database_path(db_id))
    deadline = time.monotonic() + (timeout_s or settings.query_timeout_s)
    # Returning non-zero from the progress handler aborts the query
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    try:
        cursor = conn.execute(sql)
        columns = [c[0] for c in cursor.description or []]
        rows = cursor.fetchmany(max_rows + 1)
    finally:
        conn.close()
    return QueryResult(columns, [list(r) for r in rows[:max_rows]], len(rows) > max_rows)


MAX_BROWSE_ROWS = 100
MAX_BROWSE_CELL_CHARS = 200


def _browse_cell(value):
    if isinstance(value, bytes):
        return f"<binary, {len(value)} bytes>"
    if isinstance(value, str) and len(value) > MAX_BROWSE_CELL_CHARS:
        return value[: MAX_BROWSE_CELL_CHARS - 1] + "…"
    return value


def table_rows(db_id: str, table: str, offset: int = 0, limit: int = 50) -> dict:
    """One page of a table's rows, so people can check the agent's answers against the data."""
    names = {t["table"].lower(): t["table"] for t in describe_schema(db_id)}
    name = names.get(table.lower())
    if name is None:
        raise KeyError(f"No table named {table!r}.")
    limit = max(1, min(limit, MAX_BROWSE_ROWS))
    offset = max(0, offset)
    quoted = '"' + name.replace('"', '""') + '"'
    conn = connect_read_only(database_path(db_id))
    deadline = time.monotonic() + settings.query_timeout_s
    conn.set_progress_handler(lambda: int(time.monotonic() > deadline), 10_000)
    try:
        total = conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
        cursor = conn.execute(f"SELECT * FROM {quoted} LIMIT ? OFFSET ?", (limit, offset))
        columns = [c[0] for c in cursor.description or []]
        rows = [[_browse_cell(v) for v in row] for row in cursor.fetchall()]
    finally:
        conn.close()
    return {"table": name, "columns": columns, "rows": rows, "offset": offset, "total": total}


def describe_schema(db_id: str) -> list[dict]:
    """Tables with their columns, types and keys, for the UI and the agent."""
    conn = connect_read_only(database_path(db_id))
    try:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            )
        ]
        schema = []
        for table in tables:
            quoted = table.replace('"', '""')
            columns = [
                {"name": c[1], "type": c[2], "primary_key": bool(c[5])}
                for c in conn.execute(f'PRAGMA table_info("{quoted}")')
            ]
            foreign_keys = [
                {"column": f[3], "references_table": f[2], "references_column": f[4]}
                for f in conn.execute(f'PRAGMA foreign_key_list("{quoted}")')
            ]
            schema.append({"table": table, "columns": columns, "foreign_keys": foreign_keys})
        return schema
    finally:
        conn.close()
