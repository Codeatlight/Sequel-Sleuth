"""The tool-using agent: the model decides which tool to use next, as often as it needs.

    think --(tool calls)--> act --(not finished)--> think
      |                      |--(submitted, it ran)--> explain
      |                      |--(gave up)------------> unsolved
      |                      |--(out of calls)-------> last_call
      |--(no tool call, after one reminder)----------> last_call

    last_call --(submitted, it ran)--> explain
        |--(anything else)-----------> unsolved

last_call is one final turn with only submit_answer and give_up on offer, so an
agent that ran out of calls, or stopped early, still hands in its best tested
query instead of leaving the case open.

Unlike the fixed pipeline in graph.py, nothing here sets the order of the steps.
The model looks at tables, checks values and tests queries in whatever order it
chooses, and stops when it is confident or decides the question can't be answered.
"""

import json
import operator
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph

from app import db
from app.agent import prompts, schema
from app.agent.graph import extract_sql
from app.agent.llm import LLM, ToolCallFailed
from app.agent.tools import TOOLS, give_up, run_tool, submit_answer
from app.agent.verdict import explain_result

MAX_TOOL_CALLS = 10
STEP_OUTPUT_CHARS = 600


class AgentState(TypedDict, total=False):
    question: str
    db_id: str
    hint: str | None
    messages: list[BaseMessage]
    calls_used: int
    nudged: bool
    sql: str | None
    columns: list[str]
    rows: list[list]
    truncated: bool
    outcome: Literal["thinking", "submitted", "gave_up", "stuck"]
    reason: str | None
    attempts: int
    answer: str | None
    status: Literal["answered", "unsolved"]
    steps: Annotated[list[dict], operator.add]


def _sql_value(data) -> str | None:
    """The first string stored under a key containing "sql", at any depth of a parsed JSON value."""
    if isinstance(data, dict):
        for key, value in data.items():
            if "sql" in key.lower() and isinstance(value, str) and value.strip():
                return value
        data = list(data.values())
    if isinstance(data, list):
        for item in data:
            if (found := _sql_value(item)) is not None:
                return found
    return None


def sql_in_text(text: str) -> str | None:
    """Find a SELECT query in a plain-text reply.

    Accepts JSON such as {"sql": ...} or {"submit_answer": {"sql": ...}}, a code block, or bare SQL.
    """
    if not text:
        return None
    try:
        sql = _sql_value(json.loads(text))
    except json.JSONDecodeError:
        sql = extract_sql(text) if "```" in text else text
    sql = (sql or "").strip().rstrip(";").strip()
    return sql if sql.lstrip("(").upper().startswith(("SELECT", "WITH")) else None


def initial_messages(question: str, db_id: str, hint: str | None) -> list[BaseMessage]:
    return [
        SystemMessage(prompts.AGENT_SYSTEM.format(max_calls=MAX_TOOL_CALLS)),
        HumanMessage(prompts.AGENT_USER.format(
            overview=schema.table_overview(db_id), question=question, hint=prompts.hint_line(hint))),
    ]


def build_tool_agent(llm: LLM, explain: bool = True):
    def think(state: AgentState) -> dict:
        calls_used = state.get("calls_used", 0)
        if calls_used >= MAX_TOOL_CALLS:
            return {"outcome": "stuck", "reason": f"Used all {MAX_TOOL_CALLS} tool calls without an answer."}
        try:
            message = llm.chat(state["messages"], TOOLS)
        except ToolCallFailed:
            # A malformed call costs one of the agent's calls, so this can't loop forever
            names = ", ".join(t.__name__ for t in TOOLS)
            return {"messages": state["messages"] + [HumanMessage(f"That tool call was invalid. Use one of: {names}.")],
                    "calls_used": calls_used + 1, "outcome": "thinking",
                    "steps": [{"kind": "note", "text": "Made an invalid tool call and was corrected."}]}
        messages = state["messages"] + [message]
        text = str(message.content).strip()
        if message.tool_calls:
            steps = [{"kind": "note", "text": text}] if text else []
            return {"messages": messages, "outcome": "thinking", "steps": steps}
        # GPT-OSS sometimes writes its final query as text instead of calling submit_answer.
        # Accept that as a submission if the query runs.
        if (sql := sql_in_text(text)) is not None:
            step, update = submit(state, sql)
            if update:
                return {"messages": messages, "steps": [step], **update}
            return {"messages": messages + [HumanMessage(f"That query failed. {step['output']}")],
                    "calls_used": calls_used + 1, "outcome": "thinking", "steps": [step]}
        steps = [{"kind": "note", "text": text}] if text else []
        if not state.get("nudged"):
            return {"messages": messages + [HumanMessage(prompts.AGENT_NUDGE)], "nudged": True,
                    "outcome": "thinking", "steps": steps}
        return {"messages": messages, "outcome": "stuck", "reason": "The agent stopped without submitting a query.",
                "steps": steps}

    def act(state: AgentState) -> dict:
        message: AIMessage = state["messages"][-1]
        replies, steps = [], []
        calls_used = state.get("calls_used", 0)
        attempts = state.get("attempts", 0)
        update: dict = {}
        for call in message.tool_calls:
            name, args = call["name"], call.get("args") or {}
            if update.get("outcome") in ("submitted", "gave_up"):
                # Already finished; still answer the call so the message history stays valid
                replies.append(ToolMessage("Ignored: the case is closed.", tool_call_id=call["id"]))
                continue
            if calls_used >= MAX_TOOL_CALLS:
                update = {"outcome": "stuck", "reason": f"Used all {MAX_TOOL_CALLS} tool calls without an answer."}
                replies.append(ToolMessage("Out of tool calls.", tool_call_id=call["id"]))
                continue
            calls_used += 1
            if name == "give_up":
                reason = str(args.get("reason") or "No reason given.")
                output = "Case closed as unsolved."
                update = {"outcome": "gave_up", "reason": reason}
            else:
                output = run_tool(state["db_id"], name, args)
                if name == "submit_answer" and not output.startswith("Error"):
                    result = db.run_query(state["db_id"], args["sql"])
                    update = {"outcome": "submitted", "sql": args["sql"], "columns": result.columns,
                              "rows": result.rows, "truncated": result.truncated}
            if name in ("run_sql", "submit_answer"):
                attempts += 1
            replies.append(ToolMessage(output, tool_call_id=call["id"]))
            steps.append({"kind": "tool", "tool": name, "args": args, "output": output[:STEP_OUTPUT_CHARS]})
        return {"messages": state["messages"] + replies, "calls_used": calls_used, "attempts": attempts,
                "steps": steps, **update}

    def submit(state: AgentState, sql: str) -> tuple[dict, dict]:
        """Run a final query. Returns the step to record and, if it ran, the state update."""
        output = run_tool(state["db_id"], "submit_answer", {"sql": sql})
        step = {"kind": "tool", "tool": "submit_answer", "args": {"sql": sql}, "output": output[:STEP_OUTPUT_CHARS]}
        if output.startswith("Error"):
            return step, {}
        result = db.run_query(state["db_id"], sql)
        return step, {"outcome": "submitted", "sql": sql, "columns": result.columns, "rows": result.rows,
                      "truncated": result.truncated, "attempts": state.get("attempts", 0) + 1}

    def last_call(state: AgentState) -> dict:
        """One final turn for an agent that is stuck: hand in the best query, or give up."""
        note = {"kind": "note", "text": "Out of investigation steps; asked for a final answer."}
        try:
            message = llm.chat(state["messages"] + [HumanMessage(prompts.AGENT_LAST_CALL)], [submit_answer, give_up])
        except ToolCallFailed:
            return {"steps": [note]}
        calls = {c["name"]: c.get("args") or {} for c in message.tool_calls}
        if "give_up" in calls:
            return {"outcome": "gave_up", "reason": str(calls["give_up"].get("reason") or "No reason given."),
                    "steps": [note]}
        sql = calls["submit_answer"].get("sql") if "submit_answer" in calls else sql_in_text(str(message.content).strip())
        if not sql:
            return {"steps": [note]}
        step, update = submit(state, sql)
        return {"steps": [note, step], **update}

    def after_think(state: AgentState) -> str:
        if state["outcome"] == "stuck":
            return "last_call"
        if state["outcome"] == "submitted":
            return "explain"
        # After a reminder the last message is the reminder, which has no tool calls
        return "act" if getattr(state["messages"][-1], "tool_calls", None) else "think"

    def after_act(state: AgentState) -> str:
        outcome = state.get("outcome")
        if outcome == "submitted":
            return "explain"
        if outcome == "gave_up":
            return "unsolved"
        return "last_call" if outcome == "stuck" else "think"

    def after_last_call(state: AgentState) -> str:
        return "explain" if state.get("outcome") == "submitted" else "unsolved"

    def explain_node(state: AgentState) -> dict:
        answer = (explain_result(llm, state["question"], state["columns"], state["rows"], state["truncated"])
                  if explain else None)
        return {"answer": answer, "status": "answered", "steps": [{"kind": "verdict", "answer": answer}]}

    def unsolved(state: AgentState) -> dict:
        return {"status": "unsolved", "answer": None, "sql": None,
                "steps": [{"kind": "unsolved", "reason": state.get("reason")}]}

    graph = StateGraph(AgentState)
    graph.add_node("think", think)
    graph.add_node("act", act)
    graph.add_node("explain", explain_node)
    graph.add_node("unsolved", unsolved)
    graph.add_edge(START, "think")
    graph.add_node("last_call", last_call)
    graph.add_conditional_edges("think", after_think, ["act", "think", "explain", "last_call"])
    graph.add_conditional_edges("act", after_act, ["think", "explain", "unsolved", "last_call"])
    graph.add_conditional_edges("last_call", after_last_call, ["explain", "unsolved"])
    graph.add_edge("explain", END)
    graph.add_edge("unsolved", END)
    return graph.compile()


def initial_state(question: str, db_id: str, hint: str | None) -> AgentState:
    return {"question": question, "db_id": db_id, "hint": hint, "calls_used": 0, "attempts": 0,
            "messages": initial_messages(question, db_id, hint), "steps": []}
