"""One entry point for every mode, used by the API and the evaluation."""

from collections.abc import Iterator
from dataclasses import replace

from app.agent.graph import AgentConfig, _initial, build_graph
from app.agent.llm import LLM
from app.agent.tool_agent import build_tool_agent, initial_state
from app.config import settings
from app.db import run_query

# The three set-ups compared in the evaluation, simplest first
PIPELINES = {
    # One try, every table, names and types only
    "baseline": AgentConfig(select_tables=False, rich_schema=False, max_attempts=1),
    # Fixed steps: pick tables, write SQL with examples and notes, retry on errors
    "pipeline": AgentConfig(select_tables=True, rich_schema=True, max_attempts=3),
}
MODES = [*PIPELINES, "agent"]  # agent: the model chooses its own tools and steps


def _prepare(question: str, db_id: str, llm: LLM, mode: str, hint: str | None, explain: bool):
    if mode == "agent":
        return build_tool_agent(llm, explain=explain), initial_state(question, db_id, hint)
    if mode not in PIPELINES:
        raise ValueError(f"Unknown mode {mode!r}; choose from {MODES}")
    return build_graph(llm, replace(PIPELINES[mode], explain=explain)), _initial(question, db_id, hint)


def investigate(question: str, db_id: str, llm: LLM, mode: str = "agent", hint: str | None = None,
                explain: bool = True) -> dict:
    graph, state = _prepare(question, db_id, llm, mode, hint, explain)
    return graph.invoke(state, {"recursion_limit": 60})


def investigate_stream(question: str, db_id: str, llm: LLM, mode: str = "agent", hint: str | None = None,
                       explain: bool = True) -> Iterator[dict]:
    """Yield each step as soon as it happens, then the final result."""
    graph, state = _prepare(question, db_id, llm, mode, hint, explain)
    final: dict = {}
    for update in graph.stream(state, {"recursion_limit": 60}, stream_mode="updates"):
        for node_output in update.values():
            final.update({k: v for k, v in node_output.items() if k not in ("steps", "messages")})
            for step in node_output.get("steps", []):
                yield {"type": "step", "step": step}
    columns, rows, truncated = final.get("columns", []), final.get("rows", []), final.get("truncated", False)
    if truncated and final.get("sql"):
        # The agent saw only the first rows; fetch more of the final answer for the visitor to page through
        try:
            more = run_query(db_id, final["sql"], max_rows=settings.max_answer_rows)
            columns, rows, truncated = more.columns, more.rows, more.truncated
        except Exception:
            pass  # keep the rows the agent already had
    yield {"type": "done", "status": final.get("status"), "answer": final.get("answer"),
           "sql": final.get("sql"), "columns": columns, "rows": rows, "truncated": truncated}
