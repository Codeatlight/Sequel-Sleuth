"""Schema descriptions the agent reads: a short table list, and full detail for chosen tables."""

import csv
from functools import lru_cache

from app import db

SAMPLE_VALUES = 3
MAX_VALUE_CHARS = 40
MAX_DESCRIPTION_CHARS = 120


def _quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 3] + "..."


@lru_cache(maxsize=32)
def _descriptions(db_id: str) -> dict[tuple[str, str], str]:
    """Column notes from BIRD's database_description CSVs, keyed by (table, column), lower case."""
    folder = db.database_path(db_id).parent / "database_description"
    notes: dict[tuple[str, str], str] = {}
    if not folder.exists():
        return notes
    for path in folder.glob("*.csv"):
        table = path.stem.lower()
        # BIRD's CSVs mix encodings; ignore undecodable bytes rather than fail
        with open(path, encoding="utf-8-sig", errors="ignore", newline="") as f:
            for row in csv.DictReader(f):
                column = (row.get("original_column_name") or "").strip().lower()
                parts = [row.get("column_description") or "", row.get("value_description") or ""]
                text = "; ".join(p.strip() for p in parts if p and p.strip())
                if column and text:
                    notes[(table, column)] = _clip(text, MAX_DESCRIPTION_CHARS)
    return notes


@lru_cache(maxsize=32)
def _samples(db_id: str) -> dict[tuple[str, str], list]:
    conn = db.connect_read_only(db.database_path(db_id))
    samples: dict[tuple[str, str], list[str]] = {}
    try:
        for table in db.describe_schema(db_id):
            for column in table["columns"]:
                rows = conn.execute(
                    f"SELECT DISTINCT {_quote(column['name'])} FROM {_quote(table['table'])} "
                    f"WHERE {_quote(column['name'])} IS NOT NULL LIMIT {SAMPLE_VALUES}"
                ).fetchall()
                # Numbers stay numbers, so the model sees 12 rather than '12'
                samples[(table["table"], column["name"])] = [
                    _clip(r[0], MAX_VALUE_CHARS) if isinstance(r[0], str) else r[0] for r in rows
                ]
    finally:
        conn.close()
    return samples


def table_overview(db_id: str) -> str:
    """One line per table with its column names: cheap enough to show for every question."""
    return "\n".join(
        f"{t['table']}: {', '.join(c['name'] for c in t['columns'])}" for t in db.describe_schema(db_id)
    )


def table_names(db_id: str) -> list[str]:
    return [t["table"] for t in db.describe_schema(db_id)]


def detailed_schema(db_id: str, tables: list[str] | None = None, rich: bool = True) -> str:
    """CREATE-style text for the chosen tables (all if None).

    rich=True adds example values and BIRD's column notes; rich=False is the plain
    schema used by the simplest baseline.
    """
    wanted = {t.lower() for t in tables} if tables else None
    notes = _descriptions(db_id) if rich else {}
    samples = _samples(db_id) if rich else {}
    blocks = []
    for table in db.describe_schema(db_id):
        name = table["table"]
        if wanted is not None and name.lower() not in wanted:
            continue
        lines, comments = [], []
        keys = [c["name"] for c in table["columns"] if c["primary_key"]]
        for column in table["columns"]:
            line = f"  {_quote(column['name'])} {column['type'] or 'TEXT'}"
            if column["primary_key"] and len(keys) == 1:
                line += " PRIMARY KEY"
            extras = []
            if values := samples.get((name, column["name"])):
                extras.append("e.g. " + ", ".join(repr(v) for v in values))
            if note := notes.get((name.lower(), column["name"].lower())):
                extras.append(note)
            lines.append(line)
            comments.append("  -- " + " | ".join(extras) if extras else "")
        if len(keys) > 1:
            lines.append(f"  PRIMARY KEY ({', '.join(_quote(k) for k in keys)})")
            comments.append("")
        for fk in table["foreign_keys"]:
            # Some BIRD keys omit the referenced column; SQLite then means the primary key
            target = f"({_quote(fk['references_column'])})" if fk["references_column"] else ""
            lines.append(
                f"  FOREIGN KEY ({_quote(fk['column'])}) REFERENCES {_quote(fk['references_table'])}{target}"
            )
            comments.append("")
        # Commas go before each comment so the text stays valid SQL
        body = [line + ("," if i < len(lines) - 1 else "") + comment
                for i, (line, comment) in enumerate(zip(lines, comments))]
        blocks.append(f"CREATE TABLE {_quote(name)} (\n" + "\n".join(body) + "\n);")
    return "\n\n".join(blocks)
