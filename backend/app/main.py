import json
import threading
from datetime import date
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app import db
from app.agent.investigate import investigate_stream
from app.agent.llm import ChatLLM, DailyLimitReached
from app.config import settings

app = FastAPI(title="SEQUEL Sleuth API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    db_id: str
    question: str = Field(min_length=3, max_length=500)
    hint: str | None = Field(default=None, max_length=500)


EXAMPLES_FILE = Path(__file__).with_name("examples.json")

# Live questions per visitor per day, so a few visitors can't use up the free model budget
_asks: dict[str, tuple[date, int]] = {}
_asks_lock = threading.Lock()


def _take_ask(visitor: str) -> bool:
    with _asks_lock:
        day, count = _asks.get(visitor, (date.today(), 0))
        if day != date.today():
            day, count = date.today(), 0
        if count >= settings.asks_per_visitor_per_day:
            return False
        _asks[visitor] = (day, count + 1)
        return True


@lru_cache(maxsize=1)
def load_examples() -> list[dict]:
    return json.loads(EXAMPLES_FILE.read_text(encoding="utf-8")) if EXAMPLES_FILE.exists() else []


@lru_cache(maxsize=1)
def get_llm() -> ChatLLM:
    return ChatLLM()


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm_configured": bool(settings.groq_api_key),
        "databases_found": len(db.list_databases()),
    }


@app.get("/api/databases")
def databases() -> list[str]:
    return db.list_databases()


@app.get("/api/databases/{db_id}/schema")
def schema(db_id: str) -> list[dict]:
    try:
        return db.describe_schema(db_id)
    except FileNotFoundError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err


@app.get("/api/examples")
def examples() -> list[dict]:
    """Saved real investigations the interface can replay without calling the model."""
    return [{"id": e["id"], "db_id": e["db_id"], "question": e["question"],
             "status": e["events"][-1].get("status")} for e in load_examples()]


@app.get("/api/examples/{example_id}")
def example(example_id: int) -> dict:
    for e in load_examples():
        if e["id"] == example_id:
            return e
    raise HTTPException(status_code=404, detail="No such example.")


@app.post("/api/ask")
def ask(request: AskRequest, http: Request) -> StreamingResponse:
    """Stream the investigation as server-sent events: one per step, then 'done'."""
    if request.db_id not in db.list_databases():
        raise HTTPException(status_code=404, detail=f"Unknown database: {request.db_id}")
    if not settings.groq_api_key:
        raise HTTPException(status_code=503, detail="The language model is not configured.")
    visitor = http.headers.get("x-forwarded-for", http.client.host if http.client else "unknown").split(",")[0]
    if not _take_ask(visitor.strip()):
        raise HTTPException(status_code=429, detail="You've reached today's limit for new questions. "
                                                    "The example cases still work.")

    def events():
        try:
            for event in investigate_stream(request.question, request.db_id, get_llm(), hint=request.hint):
                yield f"data: {json.dumps(event, default=str)}\n\n"
        except DailyLimitReached:
            yield 'data: {"type": "error", "message": "Today\'s free model limit is used up. Try again tomorrow."}\n\n'
        except Exception:
            yield 'data: {"type": "error", "message": "Something went wrong during the investigation."}\n\n'

    return StreamingResponse(events(), media_type="text/event-stream")
