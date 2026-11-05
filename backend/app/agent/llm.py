"""The language model behind the agent, with a disk cache and rate-limit handling.

Every call is cached by (model, messages, tools). Re-running an evaluation therefore
costs no requests, and a run stopped by the daily limit carries on where it left off.

Only `_make_chat_model` knows which provider is used. Switching to another provider
that LangChain supports (Mistral, Gemini, OpenRouter and others) means adding a branch
there and its API key to the settings; the agent and the evaluation stay the same.
"""

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, messages_from_dict, messages_to_dict
from langchain_core.utils.function_calling import convert_to_openai_tool

from app.config import PROJECT_ROOT, settings

CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "llm_cache.sqlite"

# Waits longer than this mean the daily limit is used up, not the per-minute one
MAX_WAIT_S = 90


class DailyLimitReached(RuntimeError):
    """The provider asked us to wait too long; the run should stop and resume later."""

    def __init__(self, message: str, wait_s: float = 0):
        super().__init__(message)
        self.wait_s = wait_s


class ToolCallFailed(RuntimeError):
    """The model produced a malformed tool call (for example, a tool that doesn't exist)."""


class LLM(Protocol):
    model: str

    def complete(self, system: str, user: str) -> str: ...

    def chat(self, messages: list[BaseMessage], tools: list | None = None) -> AIMessage: ...


@dataclass
class Usage:
    calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class PromptCache:
    def __init__(self, path: Path = CACHE_FILE):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, response TEXT)")
        self._lock = threading.Lock()

    def get(self, key: str) -> str | None:
        with self._lock:
            row = self._conn.execute("SELECT response FROM cache WHERE key = ?", (key,)).fetchone()
        return row[0] if row else None

    def put(self, key: str, response: str) -> None:
        with self._lock:
            self._conn.execute("INSERT OR REPLACE INTO cache VALUES (?, ?)", (key, response))
            self._conn.commit()


def _key(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, default=str, sort_keys=True).encode()).hexdigest()


def _make_chat_model(model: str):
    from langchain_groq import ChatGroq

    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not set. Add it to the .env file at the project root.")
    extra = {"reasoning_effort": settings.reasoning_effort} if model.startswith("openai/gpt-oss") else {}
    # Retries are handled in ChatLLM so that a daily-limit wait can stop the run cleanly
    return ChatGroq(model=model, api_key=settings.groq_api_key, temperature=0, max_retries=0,
                    timeout=60, model_kwargs=extra)


def _provider_errors():
    import groq

    return (groq.RateLimitError, (groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError),
            groq.BadRequestError)


@dataclass
class ChatLLM:
    model: str = field(default_factory=lambda: settings.groq_model)
    use_cache: bool = True
    usage: Usage = field(default_factory=Usage)

    def __post_init__(self):
        self._chat = _make_chat_model(self.model)
        self._cache = PromptCache() if self.use_cache else None

    def complete(self, system: str, user: str) -> str:
        return str(self.chat([SystemMessage(system), HumanMessage(user)]).content)

    def chat(self, messages: list[BaseMessage], tools: list | None = None) -> AIMessage:
        tool_specs = [convert_to_openai_tool(t) for t in tools] if tools else []
        key = _key(self.model, settings.reasoning_effort, messages_to_dict(messages), tool_specs)
        if self._cache and (cached := self._cache.get(key)) is not None:
            self.usage.cache_hits += 1
            return messages_from_dict([json.loads(cached)])[0]

        runnable = self._chat.bind_tools(tool_specs) if tool_specs else self._chat
        message = self._call_with_backoff(runnable, messages)
        # Keep only what later turns and the cache need
        message = AIMessage(content=message.content, tool_calls=message.tool_calls,
                            usage_metadata=message.usage_metadata)
        if self._cache:
            self._cache.put(key, json.dumps(messages_to_dict([message])[0]))
        return message

    def _call_with_backoff(self, runnable, messages: list[BaseMessage]) -> AIMessage:
        rate_limited, transient, bad_request = _provider_errors()
        for attempt in range(6):
            try:
                message = runnable.invoke(messages)
            except rate_limited as err:
                wait = _retry_after(err) or 2 ** attempt * 5
                if wait > MAX_WAIT_S:
                    raise DailyLimitReached(f"rate limit: retry after about {wait:.0f}s", wait) from err
                time.sleep(wait)
                continue
            except transient:
                time.sleep(2 ** attempt * 2)
                continue
            except bad_request as err:
                # GPT-OSS sometimes calls a tool that doesn't exist; let the agent correct it
                if "tool_use_failed" in str(err) or "output_parse_failed" in str(err):
                    raise ToolCallFailed(str(err)[:300]) from err
                raise
            self.usage.calls += 1
            if meta := message.usage_metadata:
                self.usage.input_tokens += meta.get("input_tokens", 0)
                self.usage.output_tokens += meta.get("output_tokens", 0)
            return message
        raise RuntimeError("The model request failed after 6 attempts.")


# Kept so existing imports keep working
GroqLLM = ChatLLM


def _retry_after(err) -> float | None:
    try:
        return float(err.response.headers.get("retry-after"))
    except (AttributeError, TypeError, ValueError):
        return None
