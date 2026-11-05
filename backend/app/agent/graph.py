"""The fixed pipeline, used as the middle rung of the evaluation.

The order of steps is set in code; the model only fills each one in. The
tool-using agent in tool_agent.py lets the model choose its own steps instead.

    select_tables -> write_sql -> run_sql --(error or no rows, tries left)--> write_sql
                                     |--(rows)----------------------------> explain
                                     |--(still failing, no tries left)----> unsolved

Every node adds a step to `steps`. The interface shows these as the case file's
clues, and the evaluation stores them so each answer can be inspected later.
"""

import json
import operator
import re
from dataclasses import dataclass
from typing import Annotated, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app import db
from app.agent import prompts, schema
from app.agent.llm import LLM

EXPLAIN_ROWS = 20
# A failed run clears any result left from an earlier attempt
NO_RESULT = {"columns": [], "rows": [], "truncated": False}


@dataclass(frozen=True)
class AgentConfig:
    select_tables: bool = True
    rich_schema: bool = True
    max_attempts: int = 3
    explain: bool = True


class CaseState(TypedDict, total=False):
    question: str
    db_id: str
    hint: str | None
    tables: list[str]
    sql: str | None
    columns: list[str]
    rows: list[list]
    truncated: bool
    problem: str | None
    attempts: int
    answer: str | None
    status: Literal["answered", "unsolved"]
    steps: Annotated[list[dict], operator.add]


def extract_sql(text: str) -> str | None:
    match = re.search(r"```(?:sql)?\s*(.+?)```", text, re.DOTALL | re.IGNORECASE)
    sql = (match.group(1) if match else text).strip().rstrip(";").strip()
    return sql or None


def parse_tables(text: str, known: list[str]) -> list[str]:
    by_lower = {t.lower(): t for t in known}
    match = re.search(r"\[.*?\]", text, re.DOTALL)
    try:
        names = json.loads(match.group(0)) if match else []
    except json.JSONDecodeError:
        names = re.findall(r'"([^"]+)"', match.group(0)) if match else []
    picked = [by_lower[n.lower()] for n in names if isinstance(n, str) and n.lower() in by_lower]
    return list(dict.fromkeys(picked))


def build_graph(llm: LLM, config: AgentConfig):
    def select_tables(state: CaseState) -> dict:
        known = schema.table_names(state["db_id"])
        if not config.select_tables:
            return {"tables": known, "steps": [{"kind": "tables", "tables": known, "chosen_by": "all"}]}
        reply = llm.complete(
            prompts.SELECT_TABLES_SYSTEM,
            prompts.SELECT_TABLES_USER.format(
                overview=schema.table_overview(state["db_id"]),
                question=state["question"],
                hint=prompts.hint_line(state.get("hint")),
            ),
        )
        picked = parse_tables(reply, known)
        chosen_by = "agent" if picked else "all (could not read the agent's choice)"
        tables = picked or known
        return {"tables": tables, "steps": [{"kind": "tables", "tables": tables, "chosen_by": chosen_by}]}

    def write_sql(state: CaseState) -> dict:
        request = prompts.WRITE_SQL_USER.format(
            schema=schema.detailed_schema(state["db_id"], state["tables"], rich=config.rich_schema),
            question=state["question"],
            hint=prompts.hint_line(state.get("hint")),
        )
        is_fix = state.get("problem") is not None
        if is_fix:
            request = prompts.FIX_SQL_USER.format(
                previous=request, sql=state.get("sql") or "", problem=state["problem"]
            )
        sql = extract_sql(llm.complete(prompts.WRITE_SQL_SYSTEM, request))
        attempts = state.get("attempts", 0) + 1
        return {
            "sql": sql,
            "attempts": attempts,
            "steps": [{"kind": "fix" if is_fix else "sql", "attempt": attempts, "sql": sql}],
        }

    def run_sql(state: CaseState) -> dict:
        if not state.get("sql"):
            problem = "The reply did not contain a query."
            return {**NO_RESULT, "problem": problem, "steps": [{"kind": "run", "ok": False, "error": problem}]}
        try:
            result = db.run_query(state["db_id"], state["sql"])
        except Exception as err:  # SQL errors, the read-only guard and timeouts all come back to the agent
            problem = f"Running it failed with this error: {err}"
            return {**NO_RESULT, "problem": problem, "steps": [{"kind": "run", "ok": False, "error": str(err)}]}
        step = {
            "kind": "run",
            "ok": True,
            "columns": result.columns,
            "row_count": len(result.rows),
            "truncated": result.truncated,
            "preview": result.rows[:5],
        }
        problem = None
        if not result.rows:
            problem = "It ran but returned no rows. Check the filters and that text values match the examples exactly."
        return {
            "columns": result.columns,
            "rows": result.rows,
            "truncated": result.truncated,
            "problem": problem,
            "steps": [step],
        }

    def route(state: CaseState) -> str:
        if state.get("problem") and state.get("attempts", 0) < config.max_attempts:
            return "write_sql"
        failed = state.get("problem") and not state.get("columns")
        if failed or not state.get("sql"):
            return "unsolved"
        return "explain" if config.explain else "close"

    def explain(state: CaseState) -> dict:
        rows = state.get("rows", [])
        if not rows:
            answer = "The data has no records matching this question."
        else:
            shown = rows[:EXPLAIN_ROWS]
            answer = llm.complete(
                prompts.EXPLAIN_SYSTEM,
                prompts.EXPLAIN_USER.format(
                    question=state["question"],
                    columns=", ".join(state.get("columns", [])),
                    shown=len(shown),
                    total=len(rows),
                    more=" or more" if state.get("truncated") else "",
                    rows="\n".join(json.dumps(r, default=str) for r in shown),
                ),
            ).strip()
        return {"answer": answer, "status": "answered", "steps": [{"kind": "verdict", "answer": answer}]}

    def close(state: CaseState) -> dict:
        return {"status": "answered", "steps": [{"kind": "verdict", "answer": None}]}

    def unsolved(state: CaseState) -> dict:
        reason = state.get("problem") or "No query could be written."
        return {"status": "unsolved", "answer": None, "steps": [{"kind": "unsolved", "reason": reason}]}

    graph = StateGraph(CaseState)
    for name, node in [
        ("select_tables", select_tables),
        ("write_sql", write_sql),
        ("run_sql", run_sql),
        ("explain", explain),
        ("close", close),
        ("unsolved", unsolved),
    ]:
        graph.add_node(name, node)
    graph.add_edge(START, "select_tables")
    graph.add_edge("select_tables", "write_sql")
    graph.add_edge("write_sql", "run_sql")
    graph.add_conditional_edges("run_sql", route, ["write_sql", "explain", "close", "unsolved"])
    for name in ("explain", "close", "unsolved"):
        graph.add_edge(name, END)
    return graph.compile()


def _initial(question: str, db_id: str, hint: str | None) -> CaseState:
    db.database_path(db_id)  # fail fast on an unknown database
    return {"question": question, "db_id": db_id, "hint": hint, "attempts": 0, "steps": []}
