"""Execution accuracy, the BIRD way: a prediction is correct when running it returns
the same set of rows as running the correct query. Column names and row order are ignored."""

from app import db

FULL_RESULT_ROWS = 10_000_000
TIMEOUT_S = 30.0


def result_set(db_id: str, sql: str) -> set[tuple]:
    result = db.run_query(db_id, sql, max_rows=FULL_RESULT_ROWS, timeout_s=TIMEOUT_S)
    return {tuple(row) for row in result.rows}


def is_correct(db_id: str, predicted_sql: str | None, gold_sql: str) -> tuple[bool, str | None]:
    """(correct, error). error is set when the predicted query could not be scored."""
    if not predicted_sql:
        return False, "no query"
    try:
        predicted = result_set(db_id, predicted_sql)
    except Exception as err:
        return False, str(err)
    return predicted == result_set(db_id, gold_sql), None
