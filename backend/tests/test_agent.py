"""Agent tests with a scripted model, so they run without an API key."""

import json
import sqlite3

import pytest
from langchain_core.messages import AIMessage

from app import db
from app.agent import schema
from app.agent.graph import extract_sql, parse_tables
from app.agent.investigate import investigate, investigate_stream
from app.agent.tool_agent import MAX_TOOL_CALLS, sql_in_text
from app.agent.tools import run_tool


class ScriptedLLM:
    """Returns the queued replies in order and records every request it was sent."""

    model = "scripted"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list = []
        self.tools: list = []

    def complete(self, system: str, user: str) -> str:
        self.requests.append((system, user))
        return self._next().content

    def chat(self, messages, tools=None) -> AIMessage:
        self.requests.append(messages)
        self.tools.append(tools)
        return self._next()

    def _next(self) -> AIMessage:
        reply = self.replies.pop(0)
        return reply if isinstance(reply, AIMessage) else AIMessage(content=reply)


def call(name: str, **args) -> AIMessage:
    """A model reply that asks for one tool call."""
    call.counter += 1
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": f"call_{call.counter}"}])


call.counter = 0


@pytest.fixture(autouse=True)
def shop(tmp_path, monkeypatch):
    folder = tmp_path / "shop"
    folder.mkdir()
    conn = sqlite3.connect(folder / "shop.sqlite")
    conn.executescript(
        """
        CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, city TEXT);
        CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), total REAL);
        CREATE TABLE suppliers (id INTEGER PRIMARY KEY, name TEXT);
        INSERT INTO customers VALUES (1, 'Asha', 'Pune'), (2, 'Ravi', 'New Delhi');
        INSERT INTO orders VALUES (1, 1, 250.0), (2, 1, 100.0), (3, 2, 80.0);
        """
    )
    conn.commit()
    conn.close()
    monkeypatch.setattr(db.settings, "databases_dir", tmp_path)
    schema._samples.cache_clear()
    schema._descriptions.cache_clear()


def kinds(state) -> list[str]:
    return [s["kind"] if s["kind"] != "tool" else s["tool"] for s in state["steps"]]


# --- Helpers ---------------------------------------------------------------

def test_extract_sql_from_code_block():
    assert extract_sql("Here:\n```sql\nSELECT 1;\n```") == "SELECT 1"
    assert extract_sql("SELECT 2") == "SELECT 2"
    assert extract_sql("```sql\n```") is None


def test_parse_tables_keeps_known_names_only():
    known = ["customers", "orders"]
    assert parse_tables('Sure: ["Orders", "customers", "nope"]', known) == ["orders", "customers"]
    assert parse_tables("no list here", known) == []


# --- Tools -----------------------------------------------------------------

def test_find_values_gives_exact_spellings():
    assert "New Delhi" in run_tool("shop", "find_values", {"table": "customers", "column": "city", "contains": "delhi"})
    assert "No values" in run_tool("shop", "find_values", {"table": "customers", "column": "city", "contains": "Mumbai"})


def test_tool_errors_come_back_as_text():
    assert run_tool("shop", "describe_table", {"table": "nope"}).startswith("Error: No table named 'nope'. Tables:")
    assert "Columns: id, name, city" in run_tool("shop", "find_values", {"table": "customers", "column": "town"})
    assert "Only SELECT" in run_tool("shop", "run_sql", {"sql": "DELETE FROM orders"})


def test_describe_table_shows_examples():
    text = run_tool("shop", "describe_table", {"table": "Customers"})
    assert 'CREATE TABLE "customers"' in text and "'Asha'" in text


# --- The tool-using agent --------------------------------------------------

def test_agent_investigates_then_answers():
    llm = ScriptedLLM(
        call("describe_table", table="customers"),
        call("find_values", table="customers", column="city", contains="delhi"),
        call("run_sql", sql="SELECT name FROM customers WHERE city = 'New Delhi'"),
        call("submit_answer", sql="SELECT name FROM customers WHERE city = 'New Delhi'"),
        "Ravi lives in New Delhi.",
    )
    state = investigate("Who lives in Delhi?", "shop", llm)
    assert state["status"] == "answered"
    assert state["rows"] == [["Ravi"]]
    assert state["answer"] == "Ravi lives in New Delhi."
    assert kinds(state) == ["describe_table", "find_values", "run_sql", "submit_answer", "verdict"]
    assert state["attempts"] == 2
    # Each tool's output went back to the model on the next turn
    assert "New Delhi" in llm.requests[2][-1].content


def test_agent_reads_submit_error_and_corrects_itself():
    llm = ScriptedLLM(
        call("submit_answer", sql="SELECT nam FROM customers"),
        call("submit_answer", sql="SELECT name FROM customers"),
        "Asha and Ravi.",
    )
    state = investigate("List customers", "shop", llm)
    assert state["status"] == "answered"
    assert "no such column" in llm.requests[1][-1].content


def test_agent_can_give_up():
    llm = ScriptedLLM(call("give_up", reason="There is no product data."))
    state = investigate("Which product sells best?", "shop", llm)
    assert state["status"] == "unsolved"
    assert state["sql"] is None
    assert state["steps"][-1] == {"kind": "unsolved", "reason": "There is no product data."}


def test_agent_stops_when_out_of_tool_calls():
    # The extra reply is the final turn, where the model still doesn't hand in a query
    llm = ScriptedLLM(*[call("describe_table", table="orders") for _ in range(MAX_TOOL_CALLS + 1)])
    state = investigate("Anything?", "shop", llm)
    assert state["status"] == "unsolved"
    assert "tool calls" in state["steps"][-1]["reason"]
    assert len(llm.requests) == MAX_TOOL_CALLS + 1


def test_agent_out_of_calls_hands_in_its_tested_query():
    llm = ScriptedLLM(
        *[call("run_sql", sql="SELECT COUNT(*) FROM orders") for _ in range(MAX_TOOL_CALLS)],
        call("submit_answer", sql="SELECT COUNT(*) FROM orders"),
        "3 orders.",
    )
    state = investigate("How many orders?", "shop", llm)
    assert state["status"] == "answered" and state["rows"] == [[3]]
    # The final turn offers only the two closing tools
    assert "out of investigation steps" in llm.requests[MAX_TOOL_CALLS][-1].content
    assert [t.__name__ for t in llm.tools[MAX_TOOL_CALLS]] == ["submit_answer", "give_up"]


def test_agent_that_stops_early_gets_a_final_turn():
    llm = ScriptedLLM("I think it's Asha.", "Still Asha.", call("submit_answer", sql="SELECT name FROM customers WHERE id = 1"), "Asha.")
    state = investigate("Who spent most?", "shop", llm)
    assert state["status"] == "answered" and state["rows"] == [["Asha"]]


def test_final_turn_can_still_give_up():
    llm = ScriptedLLM("Not sure.", "Still not sure.", call("give_up", reason="No spending data."))
    state = investigate("Who spent most?", "shop", llm)
    assert state["status"] == "unsolved"
    assert state["steps"][-1] == {"kind": "unsolved", "reason": "No spending data."}


def test_final_turn_with_a_failing_query_stays_unsolved():
    llm = ScriptedLLM("Hmm.", "Hmm.", call("submit_answer", sql="SELECT nope FROM customers"))
    state = investigate("Who spent most?", "shop", llm)
    assert state["status"] == "unsolved" and state["sql"] is None


def test_agent_accepts_a_query_written_as_text():
    llm = ScriptedLLM('{"final_sql": "SELECT COUNT(*) FROM orders"}', "3 orders.")
    state = investigate("How many orders?", "shop", llm)
    assert state["status"] == "answered" and state["rows"] == [[3]]


def test_agent_accepts_a_tool_call_written_as_text():
    # GPT-OSS often writes the call out as JSON text instead of making it
    reply = json.dumps({"submit_answer": {"sql": "SELECT COUNT(*) FROM orders;"}}, indent=2)
    llm = ScriptedLLM(reply, "3 orders.")
    state = investigate("How many orders?", "shop", llm)
    assert state["status"] == "answered" and state["rows"] == [[3]]
    assert state["sql"] == "SELECT COUNT(*) FROM orders"


def test_sql_in_text_ignores_text_that_is_not_a_query():
    assert sql_in_text('{"give_up": {"reason": "no data"}}') is None
    assert sql_in_text("I think the answer is Asha.") is None
    assert sql_in_text("\n".join(["```sql", "SELECT 1", "```"])) == "SELECT 1"


def test_agent_gets_one_reminder_to_use_tools():
    llm = ScriptedLLM("I think it's Asha.", "Still Asha.", "Asha, as I said.")
    state = investigate("Who spent most?", "shop", llm)
    assert state["status"] == "unsolved"
    assert "Use a tool" in llm.requests[1][-1].content


def test_agent_cannot_write():
    llm = ScriptedLLM(call("submit_answer", sql="DELETE FROM orders"), call("give_up", reason="Can't delete."))
    state = investigate("Delete all orders", "shop", llm)
    assert state["status"] == "unsolved"
    assert db.run_query("shop", "SELECT COUNT(*) FROM orders").rows == [[3]]


# --- The fixed pipeline and the baseline -----------------------------------

def test_pipeline_answers_with_evidence_trail():
    llm = ScriptedLLM(
        '["customers", "orders"]',
        "```sql\nSELECT c.name, SUM(o.total) FROM customers c JOIN orders o ON o.customer_id = c.id GROUP BY c.name ORDER BY 2 DESC LIMIT 1\n```",
        "Asha has spent the most, 350 in total.",
    )
    state = investigate("Which customer spent the most?", "shop", llm, mode="pipeline")
    assert state["status"] == "answered"
    assert state["rows"] == [["Asha", 350.0]]
    assert kinds(state) == ["tables", "sql", "run", "verdict"]
    sql_prompt = llm.requests[1][1]
    assert '"orders"' in sql_prompt and '"suppliers"' not in sql_prompt


def test_pipeline_fixes_its_own_error():
    llm = ScriptedLLM(
        '["customers"]',
        "```sql\nSELECT nam FROM customers\n```",
        "```sql\nSELECT name FROM customers WHERE city = 'Pune'\n```",
        "Asha lives in Pune.",
    )
    state = investigate("Who lives in Pune?", "shop", llm, mode="pipeline")
    assert state["attempts"] == 2
    assert kinds(state) == ["tables", "sql", "run", "fix", "run", "verdict"]
    assert "no such column" in llm.requests[2][1]


def test_pipeline_marks_case_unsolved_after_max_attempts():
    llm = ScriptedLLM('["customers"]', *["```sql\nSELECT nope FROM customers\n```"] * 3)
    state = investigate("Who?", "shop", llm, mode="pipeline")
    assert state["status"] == "unsolved"
    assert state["attempts"] == 3


def test_baseline_is_one_shot_with_plain_schema():
    llm = ScriptedLLM("```sql\nSELECT COUNT(*) FROM orders\n```")
    state = investigate("How many orders?", "shop", llm, mode="baseline", explain=False)
    assert len(llm.requests) == 1
    assert state["tables"] == ["customers", "orders", "suppliers"]
    assert "e.g." not in llm.requests[0][1]


def test_baseline_refuses_writes():
    llm = ScriptedLLM("```sql\nDELETE FROM orders\n```")
    state = investigate("Delete everything", "shop", llm, mode="baseline")
    assert state["status"] == "unsolved"
    assert "Only SELECT" in state["steps"][-1]["reason"]


# --- Streaming and the API -------------------------------------------------

def test_stream_yields_steps_then_done():
    llm = ScriptedLLM(call("submit_answer", sql="SELECT COUNT(*) FROM orders"), "There are 3 orders.")
    events = list(investigate_stream("How many orders?", "shop", llm))
    assert [e["type"] for e in events] == ["step", "step", "done"]
    assert events[-1]["status"] == "answered" and events[-1]["rows"] == [[3]]


def test_stream_fetches_more_rows_of_the_final_answer(monkeypatch):
    from app.config import settings

    # The agent sees one row, but the visitor gets up to max_answer_rows to page through
    monkeypatch.setattr(settings, "max_result_rows", 1)
    monkeypatch.setattr(settings, "max_answer_rows", 2)
    llm = ScriptedLLM(call("submit_answer", sql="SELECT id FROM orders ORDER BY id"), "Here are the orders.")
    done = list(investigate_stream("List the orders", "shop", llm))[-1]
    assert len(done["rows"]) == 2 and done["truncated"]


def test_ask_endpoint_streams_events(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    llm = ScriptedLLM(call("submit_answer", sql="SELECT COUNT(*) FROM orders"), "There are 3 orders.")
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    monkeypatch.setattr(main.settings, "groq_api_key", "test-key")
    with TestClient(main.app) as client:
        response = client.post("/api/ask", json={"db_id": "shop", "question": "How many orders?"})
        assert client.post("/api/ask", json={"db_id": "nope", "question": "How many?"}).status_code == 404
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "done" and events[-1]["answer"] == "There are 3 orders."


def test_agent_recovers_from_an_invalid_tool_call():
    from app.agent.llm import ToolCallFailed

    class FlakyLLM(ScriptedLLM):
        def chat(self, messages, tools=None):
            if not getattr(self, "failed", False):
                self.failed = True
                raise ToolCallFailed("attempted to call tool 'commentary'")
            return super().chat(messages, tools)

    llm = FlakyLLM(call("submit_answer", sql="SELECT COUNT(*) FROM orders"), "3 orders.")
    state = investigate("How many orders?", "shop", llm)
    assert state["status"] == "answered"
    assert state["calls_used"] == 2
    assert "invalid" in llm.requests[0][-1].content


def test_ask_limit_per_visitor(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(main, "get_llm", lambda: ScriptedLLM(*[call("give_up", reason="x") for _ in range(5)]))
    monkeypatch.setattr(main.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(main.settings, "asks_per_visitor_per_day", 2)
    main._counts.clear()
    with TestClient(main.app) as client:
        codes = [client.post("/api/ask", json={"db_id": "shop", "question": "Anything?"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_limits_count_down_per_visitor(monkeypatch):
    from fastapi.testclient import TestClient

    from app import main

    monkeypatch.setattr(main, "get_llm", lambda: ScriptedLLM(*[call("give_up", reason="x") for _ in range(5)]))
    monkeypatch.setattr(main.settings, "groq_api_key", "test-key")
    monkeypatch.setattr(main.settings, "asks_per_visitor_per_day", 2)
    main._counts.clear()
    with TestClient(main.app) as client:
        assert client.get("/api/limits").json() == {"asks_left": 2, "asks_per_day": 2}
        client.post("/api/ask", json={"db_id": "shop", "question": "Anything?"})
        assert client.get("/api/limits").json()["asks_left"] == 1
        client.post("/api/ask", json={"db_id": "shop", "question": "Anything?"})
        client.post("/api/ask", json={"db_id": "shop", "question": "Anything?"})
        assert client.get("/api/limits").json()["asks_left"] == 0


def test_visitor_address_cannot_be_faked(monkeypatch):
    from starlette.requests import Request

    from app import main

    def visitor(forwarded: str | None) -> str:
        headers = [(b"x-forwarded-for", forwarded.encode())] if forwarded is not None else []
        return main._visitor(Request({"type": "http", "headers": headers, "client": ("10.0.0.9", 5000)}))

    # The host's proxy adds the real address last; whatever the visitor wrote comes before it
    assert visitor("203.0.113.7") == "203.0.113.7"
    assert visitor("1.2.3.4, 203.0.113.7") == "203.0.113.7"
    assert visitor(None) == "10.0.0.9"
    monkeypatch.setattr(main.settings, "trusted_proxy_hops", 0)
    assert visitor("1.2.3.4") == "10.0.0.9"
