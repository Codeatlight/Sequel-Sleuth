"""The tools the agent can choose to use while investigating one database.

Each tool returns short plain text, because everything it returns is sent back to
the model on the next turn and counts against the token budget.
"""

import json

from pydantic import BaseModel, Field

from app import db
from app.agent import schema

MAX_OUTPUT_CHARS = 1500
PREVIEW_ROWS = 10
MAX_CELL_CHARS = 60
MAX_VALUES = 15


class describe_table(BaseModel):
    """Show a table's columns with their types, keys, example values and notes."""

    table: str = Field(description="Table name, exactly as listed")


class find_values(BaseModel):
    """List distinct values in a column that contain some text, to get exact spellings before filtering."""

    table: str = Field(description="Table name")
    column: str = Field(description="Column name")
    contains: str = Field(default="", description="Text the value should contain; empty lists any values")


class run_sql(BaseModel):
    """Run a read-only SQLite SELECT and see the first rows, to test a query before answering."""

    sql: str = Field(description="One SQLite SELECT statement")


class submit_answer(BaseModel):
    """Give the final SQL query that answers the question. It should return only the columns asked for."""

    sql: str = Field(description="The final SQLite SELECT statement")


class give_up(BaseModel):
    """Stop without an answer when the question can't be answered reliably from this database."""

    reason: str = Field(description="Why the question can't be answered")


TOOLS = [describe_table, find_values, run_sql, submit_answer, give_up]
FINAL_TOOLS = {"submit_answer", "give_up"}


def _clip(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    return text if len(text) <= limit else text[: limit - 20] + "\n...(cut short)"


def _cell(value) -> str:
    text = json.dumps(value, default=str, ensure_ascii=False)
    return text if len(text) <= MAX_CELL_CHARS else text[: MAX_CELL_CHARS - 3] + "..."


def _find_table(db_id: str, name: str) -> dict:
    for table in db.describe_schema(db_id):
        if table["table"].lower() == name.strip().strip('"`').lower():
            return table
    known = ", ".join(schema.table_names(db_id))
    raise ValueError(f"No table named {name!r}. Tables: {known}")


def format_rows(columns: list[str], rows: list[list], truncated: bool) -> str:
    if not rows:
        return f"Columns: {', '.join(columns)}\nNo rows."
    shown = rows[:PREVIEW_ROWS]
    lines = [" | ".join(columns)] + [" | ".join(_cell(v) for v in row) for row in shown]
    count = f"{len(rows)}{' or more' if truncated else ''} rows"
    if len(rows) > len(shown):
        count += f", first {len(shown)} shown"
    return _clip(f"{count}\n" + "\n".join(lines))


def run_tool(db_id: str, name: str, args: dict) -> str:
    """Run one tool call. Errors come back as text so the agent can read them and adjust."""
    try:
        if name == "describe_table":
            table = _find_table(db_id, args["table"])
            return _clip(schema.detailed_schema(db_id, [table["table"]]))
        if name == "find_values":
            table = _find_table(db_id, args["table"])
            columns = {c["name"].lower(): c["name"] for c in table["columns"]}
            column = columns.get(args["column"].strip().strip('"`').lower())
            if column is None:
                raise ValueError(f"No column {args['column']!r} in {table['table']}. Columns: {', '.join(columns.values())}")
            return _find_values(db_id, table["table"], column, args.get("contains", ""))
        if name in ("run_sql", "submit_answer"):
            result = db.run_query(db_id, args["sql"])
            return format_rows(result.columns, result.rows, result.truncated)
        raise ValueError(f"Unknown tool {name!r}")
    except Exception as err:
        return f"Error: {err}"


def _find_values(db_id: str, table: str, column: str, contains: str) -> str:
    quoted_table = '"' + table.replace('"', '""') + '"'
    quoted_column = '"' + column.replace('"', '""') + '"'
    conn = db.connect_read_only(db.database_path(db_id))
    try:
        rows = conn.execute(
            f"SELECT DISTINCT {quoted_column} FROM {quoted_table} "
            f"WHERE {quoted_column} IS NOT NULL AND CAST({quoted_column} AS TEXT) LIKE ? "
            f"LIMIT {MAX_VALUES + 1}",
            (f"%{contains}%",),
        ).fetchall()
    finally:
        conn.close()
    if not rows:
        return f"No values in {table}.{column} contain {contains!r}."
    values = ", ".join(_cell(r[0]) for r in rows[:MAX_VALUES])
    more = " (more exist)" if len(rows) > MAX_VALUES else ""
    return f"Values in {table}.{column}{more}: {values}"
