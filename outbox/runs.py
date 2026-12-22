"""One run: the gateway that forwards and records model requests, and the agent that makes them."""

from __future__ import annotations

import asyncio
import base64
import contextlib
import hmac
import json
import secrets
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import httpx

from .config import Settings
from .envelope import Part, parse
from .ledger import Ledger
from .reply import ReplyReader

PREVIEW = 20_000  # characters of one part shown on the page; the untouched body can always be downloaded
KEEP_RUNS = 5
PATHS = {"anthropic": "messages", "openai": "responses", "compatible": "chat/completions"}
PASS_REQUEST_HEADERS = ("content-type", "accept", "anthropic-version", "anthropic-beta", "openai-beta")
PASS_RESPONSE_HEADERS = ("content-type", "retry-after", "request-id", "x-request-id")
RETRY_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}
MAX_FAILURES = 3


class RunError(Exception):
    """Ends a run. `code` picks the explanation on the page, `detail` is shown under it as it came."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


@dataclass
class Run:
    task: str
    mode: str  # "agent", or "chat": the same question put to the model alone
    files: dict[str, bytes]
    watch: list[dict[str, str]]
    settings: Settings
    id: str = field(default_factory=lambda: secrets.token_hex(8))
    token: str = field(default_factory=lambda: secrets.token_urlsafe(24))
    bodies: list[bytes] = field(default_factory=list)  # every forwarded request body, byte for byte
    events: asyncio.Queue = field(default_factory=asyncio.Queue)
    failure: RunError | None = None
    failures: int = 0
    final_text: str = ""
    usage: dict[str, int] = field(default_factory=lambda: {"input": 0, "output": 0, "cached": 0})
    open: bool = True

    def __post_init__(self) -> None:
        self.texts = {p: _text(b) for p, b in self.files.items()}
        self.ledger = Ledger(self.task, {p: t or "" for p, t in self.texts.items()}, self.watch)

    def emit(self, kind: str, **data: Any) -> None:
        self.events.put_nowait({"type": kind, **data})

    def fail(self, code: str, detail: str = "") -> None:
        if self.failure is None:
            self.failure = RunError(code, detail)
            self.emit("wake")

    # -------------------------------------------------------------- outbound
    def record(self, raw: bytes) -> int:
        """Log a request at the moment it is forwarded. Returns its number, counted from 1."""
        self.bodies.append(raw)
        n = len(self.bodies)
        body = json.loads(raw)
        parts = parse(body, self.settings.provider, self.task)
        new = self.ledger.add(parts, len(raw))
        self.emit("request", n=n, model=body.get("model"), bytes=len(raw),
                  parts=[_show(p, fresh) for p, fresh in zip(parts, new)], ledger=self.ledger.snapshot())
        return n

    async def forward(self, client: httpx.AsyncClient, raw: bytes, headers: dict[str, str]
                      ) -> tuple[int, dict[str, str], AsyncIterator[bytes]]:
        """Send `raw` on unchanged and return the answer, reading along as it streams back."""
        s = self.settings
        if len(self.bodies) >= s.max_requests:
            self.fail("too_many_requests", str(s.max_requests))
        if self.failure or not self.open:  # over: nothing may leave that the page would no longer show
            return 400, {"content-type": "application/json"}, _once(b'{"error":{"message":"Agent Outbox: this run is over"}}')
        out = {k: v for k, v in headers.items() if k in PASS_REQUEST_HEADERS}
        if s.provider == "anthropic":
            out |= {"x-api-key": s.api_key, "anthropic-version": out.get("anthropic-version", "2023-06-01")}
        elif s.api_key:
            out["authorization"] = f"Bearer {s.api_key}"
        n = self.record(raw)
        started = time.perf_counter()
        try:
            request = client.build_request("POST", f"{s.base_url}/{PATHS[s.provider]}", content=raw, headers=out)
            response = await client.send(request, stream=True)
        except httpx.HTTPError as exc:
            self.emit("reply", n=n, text="", calls=[], error=exc.__class__.__name__, seconds=_since(started))
            self.fail("unreachable", f"{s.base_url} ({exc.__class__.__name__})")
            return 502, {"content-type": "application/json"}, _once(b'{"error":{"message":"upstream unreachable"}}')
        back = {k: response.headers[k] for k in PASS_RESPONSE_HEADERS if k in response.headers}
        if response.status_code >= 400:
            content = await response.aread()
            await response.aclose()
            message = _error_message(content)
            self.emit("reply", n=n, text="", calls=[], error=f"{response.status_code} {message}", seconds=_since(started))
            self.failures += 1
            if response.status_code not in RETRY_STATUS or self.failures >= MAX_FAILURES:
                code = {401: "bad_key", 403: "bad_key", 404: "bad_model", 429: "rate_limited"}.get(response.status_code, "rejected")
                self.fail(code, message)
            return response.status_code, back, _once(content)
        self.failures = 0
        return response.status_code, back, self._read_along(response, n, started)

    async def _read_along(self, response: httpx.Response, n: int, started: float) -> AsyncIterator[bytes]:
        reader = ReplyReader(self.settings.provider)
        try:
            async for chunk in response.aiter_bytes():
                if fresh := reader.feed(chunk):
                    self.emit("delta", n=n, text=fresh)
                yield chunk
        except httpx.HTTPError as exc:
            reader.error = exc.__class__.__name__
        finally:
            await response.aclose()
            for k, v in reader.usage.items():
                self.usage[k] += v
            if not reader.calls and reader.text:
                self.final_text = reader.text
            self.emit("reply", n=n, text=reader.text, calls=reader.calls, stop=reader.stop, error=reader.error,
                      usage=reader.usage, seconds=_since(started))
            if reader.stop == "refusal":
                self.fail("refused")

    # -------------------------------------------------------------- inside
    async def _chat(self, client: httpx.AsyncClient) -> None:
        """The model on its own: the question goes out as typed, with nothing added, and one answer comes back."""
        s = self.settings
        if s.provider == "anthropic":
            body = {"model": s.model, "max_tokens": 8000, "stream": True, "messages": [{"role": "user", "content": self.task}]}
        elif s.provider == "openai":
            body = {"model": s.model, "stream": True, "store": False, "input": [{"role": "user", "content": self.task}]}
        else:
            body = {"model": s.model, "stream": True, "messages": [{"role": "user", "content": self.task}]}
        raw = json.dumps(body, ensure_ascii=False).encode()
        _, _, chunks = await self.forward(client, raw, {"content-type": "application/json"})
        async for _ in chunks:
            pass

    async def _agent(self, client: httpx.AsyncClient) -> None:
        """Have the agent container run opencode, and pass on what it does there."""
        s = self.settings
        job = {"task": self.task, "timeout": s.timeout, "provider": s.provider, "model": s.model,
               "gateway": f"{s.gateway_url}/{self.id}/v1", "token": self.token,
               "files": {p: base64.b64encode(b).decode() for p, b in self.files.items()}}
        try:
            async with client.stream("POST", f"{s.agent_url}/run", json=job, timeout=httpx.Timeout(30, read=60)) as r:
                if r.status_code != 200:
                    raise RunError("agent_failed", (await r.aread()).decode("utf-8", "replace")[:500])
                async for line in r.aiter_lines():
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event["type"] == "tool":
                        self.emit("tool", **{k: event.get(k) for k in ("id", "tool", "status", "input", "output", "error")})
                    elif event["type"] == "exit":
                        after = {p: _text(base64.b64decode(b)) for p, b in event["files"].items()}
                        self.emit("changes", files=_changes(self.texts, after))
                        if event["reason"] == "timeout":
                            raise RunError("timeout", f"{s.timeout:.0f}")
                        if event["code"] != 0:
                            raise RunError("agent_failed", event.get("log", ""))
        except httpx.HTTPError as exc:
            raise RunError("agent_unreachable", exc.__class__.__name__) from exc

    async def stream(self, client: httpx.AsyncClient) -> AsyncIterator[dict[str, Any]]:
        started = time.perf_counter()
        yield {"type": "started", "id": self.id, "mode": self.mode, "model": self.settings.model,
               "files": [{"path": p, "chars": len(t or ""), "text": t is not None} for p, t in self.texts.items()],
               "ledger": self.ledger.snapshot()}
        work = asyncio.create_task(self._chat(client) if self.mode == "chat" else self._agent(client))
        try:
            while True:
                getter = asyncio.create_task(self.events.get())
                done, _ = await asyncio.wait({getter, work}, timeout=5, return_when=asyncio.FIRST_COMPLETED)
                if getter in done:
                    event = getter.result()
                    if event["type"] != "wake":
                        yield event
                else:
                    getter.cancel()
                    if not done:
                        yield {"type": "ping"}  # keeps proxies from closing a quiet stream
                if self.failure or (work.done() and self.events.empty()):
                    break
            if work.done() and not self.failure and (exc := work.exception()):
                self.failure = exc if isinstance(exc, RunError) else RunError("internal", exc.__class__.__name__)
            while not self.events.empty():
                event = self.events.get_nowait()
                if event["type"] != "wake":
                    yield event
        finally:
            self.open = False
            work.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await work
        error = {"code": self.failure.code, "detail": self.failure.detail} if self.failure else None
        yield {"type": "done", "error": error, "answer": self.final_text, "usage": self.usage,
               "seconds": _since(started), "ledger": self.ledger.snapshot()}


class Runs:
    """The current run and the last few finished ones, in memory only."""

    def __init__(self) -> None:
        self._runs: OrderedDict[str, Run] = OrderedDict()
        self.busy = asyncio.Lock()  # one agent container, one run at a time

    def add(self, run: Run) -> None:
        self._runs[run.id] = run
        while len(self._runs) > KEEP_RUNS:
            self._runs.popitem(last=False)

    def get(self, run_id: str) -> Run | None:
        return self._runs.get(run_id)

    def authorised(self, run_id: str, token: str) -> Run | None:
        run = self._runs.get(run_id)
        return run if run and run.open and hmac.compare_digest(run.token.encode(), token.encode()) else None


def _since(started: float) -> float:
    return round(time.perf_counter() - started, 1)


async def _once(content: bytes) -> AsyncIterator[bytes]:
    yield content


def _text(raw: bytes) -> str | None:
    """The file as text, or None for anything binary."""
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _error_message(content: bytes) -> str:
    try:
        err = json.loads(content).get("error")
        return str(err.get("message") if isinstance(err, dict) else err)[:500]
    except (ValueError, AttributeError):
        return content.decode("utf-8", "replace")[:300]


def _show(p: Part, new: bool) -> dict[str, Any]:
    return {"kind": p.kind, "chars": len(p.text), "new": new, "text": p.text[:PREVIEW], "tool": p.tool,
            "input": p.input, "call_id": p.call_id, "names": p.names}


def _changes(before: dict[str, str | None], after: dict[str, str | None]) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(before.keys() | after.keys()):
        if path not in after:
            rows.append({"path": path, "status": "deleted"})
        elif path not in before or before[path] != after[path]:
            rows.append({"path": path, "status": "modified" if path in before else "created",
                         "text": after[path][:PREVIEW] if after[path] is not None else None})
    return rows
