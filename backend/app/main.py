import json
import sqlite3
import threading
from datetime import date
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app import db, uploads
from app.agent.investigate import investigate_stream
from app.agent.llm import ChatLLM, DailyLimitReached
from app.config import settings

app = FastAPI(title="SEQUEL Sleuth API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    # Browsers must not guess file types, and other sites are not told which page linked to them
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return response


class AskRequest(BaseModel):
    db_id: str
    question: str = Field(min_length=3, max_length=500)
    hint: str | None = Field(default=None, max_length=500)


EXAMPLES_FILE = Path(__file__).with_name("examples.json")

# Daily allowances per visitor, so a few visitors can't use up the free model budget or the disk
_counts: dict[tuple[str, str], tuple[date, int]] = {}
_counts_lock = threading.Lock()


def _used(kind: str, visitor: str) -> int:
    """How many of today's allowance this visitor has used. Call with the lock held."""
    day, count = _counts.get((kind, visitor), (date.today(), 0))
    return count if day == date.today() else 0


def _take(kind: str, visitor: str, limit: int) -> bool:
    with _counts_lock:
        count = _used(kind, visitor)
        if count >= limit:
            return False
        _counts[(kind, visitor)] = (date.today(), count + 1)
        return True


def _asks_left(visitor: str) -> int:
    with _counts_lock:
        return max(0, settings.asks_per_visitor_per_day - _used("ask", visitor))


def _take_ask(visitor: str) -> bool:
    return _take("ask", visitor, settings.asks_per_visitor_per_day)


def _visitor(http: Request) -> str:
    """The visitor's address, used to count their daily allowance.

    Behind the host's proxy, each proxy adds the address it saw to the end of
    X-Forwarded-For. Anything earlier in the list was sent by the visitor, who can write
    whatever they like there, so the address is read that many places from the end.
    """
    direct = http.client.host if http.client else "unknown"
    hops = settings.trusted_proxy_hops
    forwarded = [part.strip() for part in http.headers.get("x-forwarded-for", "").split(",") if part.strip()]
    if hops <= 0 or not forwarded:
        return direct
    return forwarded[-min(hops, len(forwarded))]


def _known_database(db_id: str) -> bool:
    """A built-in database, or a visitor's upload that hasn't expired."""
    return uploads.get(db_id) is not None if uploads.is_upload_id(db_id) else db_id in db.list_databases()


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
    if not _known_database(db_id):
        raise HTTPException(status_code=404, detail=f"Unknown database: {db_id}")
    try:
        return db.describe_schema(db_id)
    except FileNotFoundError as err:
        raise HTTPException(status_code=404, detail=str(err)) from err


@app.get("/api/databases/{db_id}/tables/{table}/rows")
def table_rows(db_id: str, table: str, offset: int = 0, limit: int = 50) -> dict:
    """A page of a table's rows, for checking answers against the data itself."""
    if not _known_database(db_id):
        raise HTTPException(status_code=404, detail=f"Unknown database: {db_id}")
    try:
        return db.table_rows(db_id, table, offset, limit)
    except KeyError as err:
        raise HTTPException(status_code=404, detail=str(err.args[0])) from err
    except sqlite3.OperationalError as err:
        raise HTTPException(status_code=504, detail="This table took too long to read.") from err


async def _read_files(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    """Read uploaded files, stopping as soon as they pass the size limit."""
    limit = settings.max_upload_mb * 1024 * 1024
    received: list[tuple[str, bytes]] = []
    total = 0
    for file in files:
        data = await file.read(limit + 1 - total)
        total += len(data)
        if total > limit:
            raise HTTPException(status_code=413, detail=f"The files add up to more than {settings.max_upload_mb} MB.")
        received.append((file.filename or "upload", data))
    return received


@app.post("/api/uploads")
async def upload(http: Request, files: list[UploadFile] = File(...)) -> dict:
    """Turn a visitor's SQLite, CSV or Excel files into a private database for an hour."""
    received = await _read_files(files)
    if not _take("upload", _visitor(http), settings.uploads_per_visitor_per_day):
        raise HTTPException(status_code=429, detail="You've reached today's limit for uploads.")
    try:
        return uploads.create(received)
    except uploads.UploadError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.post("/api/uploads/{upload_id}/tables")
async def add_tables(upload_id: str, http: Request, files: list[UploadFile] = File(...)) -> dict:
    """Add CSV and Excel tables to one of the visitor's databases."""
    if uploads.get(upload_id) is None:
        raise HTTPException(status_code=404, detail="This database has expired or been deleted.")
    received = await _read_files(files)
    if not _take("upload", _visitor(http), settings.uploads_per_visitor_per_day):
        raise HTTPException(status_code=429, detail="You've reached today's limit for uploads.")
    try:
        return uploads.add_tables(upload_id, received)
    except LookupError as err:
        raise HTTPException(status_code=404, detail="This database has expired or been deleted.") from err
    except uploads.UploadError as err:
        raise HTTPException(status_code=400, detail=str(err)) from err


@app.get("/api/uploads/{upload_id}")
def upload_details(upload_id: str) -> dict:
    meta = uploads.get(upload_id)
    if meta is None:
        raise HTTPException(status_code=404, detail="This upload has expired or doesn't exist.")
    return meta


@app.delete("/api/uploads/{upload_id}")
def delete_upload(upload_id: str) -> dict:
    if not uploads.is_upload_id(upload_id):
        raise HTTPException(status_code=404, detail="This upload has expired or doesn't exist.")
    uploads.delete(upload_id)
    return {"deleted": True}


@app.get("/api/examples")
def examples() -> list[dict]:
    """Saved real investigations the interface can replay without calling the model."""
    return [{"id": e["id"], "db_id": e["db_id"], "question": e["question"],
             "status": e["events"][-1].get("status")} for e in load_examples()]


@app.get("/api/_whoami")  # temporary: shows the caller only their own address headers
def whoami(http: Request) -> dict:
    h = http.headers
    return {"xff": h.get("x-forwarded-for"), "cf": h.get("cf-connecting-ip"), "true_client": h.get("true-client-ip"),
            "x_real_ip": h.get("x-real-ip"), "direct": http.client.host if http.client else None, "visitor": _visitor(http)}


@app.get("/api/limits")
def limits(http: Request) -> dict:
    """How many new questions this visitor has left today."""
    return {"asks_left": _asks_left(_visitor(http)), "asks_per_day": settings.asks_per_visitor_per_day}


@app.get("/api/examples/{example_id}")
def example(example_id: int) -> dict:
    for e in load_examples():
        if e["id"] == example_id:
            return e
    raise HTTPException(status_code=404, detail="No such example.")


@app.post("/api/ask")
def ask(request: AskRequest, http: Request) -> StreamingResponse:
    """Stream the investigation as server-sent events: one per step, then 'done'."""
    if not _known_database(request.db_id):
        raise HTTPException(status_code=404, detail=f"Unknown database: {request.db_id}")
    if not settings.groq_api_key:
        raise HTTPException(status_code=503, detail="The language model is not configured.")
    if not _take_ask(_visitor(http)):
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


# In production the built interface is served from the same address as the API.
# This comes last so that it never hides an /api route.
if settings.frontend_dist.is_dir():
    app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="frontend")
