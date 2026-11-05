"""Turning a final result into a plain-English answer, shared by every mode."""

import json

from app.agent import prompts
from app.agent.llm import LLM

EXPLAIN_ROWS = 20
NO_ROWS_ANSWER = "The data has no records matching this question."


def explain_result(llm: LLM, question: str, columns: list[str], rows: list[list], truncated: bool) -> str:
    if not rows:
        return NO_ROWS_ANSWER
    shown = rows[:EXPLAIN_ROWS]
    return llm.complete(
        prompts.EXPLAIN_SYSTEM,
        prompts.EXPLAIN_USER.format(
            question=question,
            columns=", ".join(columns),
            shown=len(shown),
            total=len(rows),
            more=" or more" if truncated else "",
            rows="\n".join(json.dumps(r, default=str) for r in shown),
        ),
    ).strip()
