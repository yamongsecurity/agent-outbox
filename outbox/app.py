"""Two servers in one process.

  :8080  the page and its API, for the person at the browser
  :8081  the gateway, for the agent container. It is the agent's only way out: that container sits on an
         internal Docker network without a route to the internet.
"""

from __future__ import annotations

import asyncio
import json
import os
import socket
import time
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlparse

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints

from . import config
from .library import MAX_FILE_BYTES, Library, Refused
from .runs import PATHS, Run, Runs

MAX_BODY = 40 * 1024 * 1024
REFUSED = {"exists": 409, "too_many": 409, "too_large": 413, "not_found": 404, "not_writable": 500}


class RunIn(BaseModel):
    source: str
    lang: Literal["ko", "en"] = "ko"
    mode: Literal["agent", "chat"] = "agent"
    model: str | None = None  # one of Settings.models; the default when left out
    task: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=8000)]


class AgentAddresses:
    """The agent container's own addresses, looked up again every few seconds."""

    def __init__(self, agent_url: str) -> None:
        self.host, self._found, self._until = urlparse(agent_url).hostname or "", frozenset(), 0.0

    async def __call__(self) -> frozenset[str]:
        if time.monotonic() > self._until:
            try:
                info = await asyncio.get_running_loop().getaddrinfo(self.host, None, type=socket.SOCK_STREAM)
                self._found = frozenset(i[4][0] for i in info)
            except OSError:
                self._found = frozenset()
            self._until = time.monotonic() + 5
        return self._found


def build(settings: config.Settings, client: httpx.AsyncClient | None = None) -> tuple[FastAPI, FastAPI]:
    runs = Runs()
    library = Library(settings.samples_dir, settings.my_files_dir)
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(30, read=300))
    agent_addresses = AgentAddresses(settings.agent_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        yield
        await client.aclose()

    page = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    gateway = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @page.middleware("http")
    async def guard(request: Request, call_next):
        # Another website open in the same browser must not reach this API under a name of its own.
        host = request.headers.get("host", "").rsplit(":", 1)[0] if not request.headers.get("host", "").endswith("]") \
            else request.headers["host"]
        if "*" not in settings.allowed_hosts and host.lower() not in settings.allowed_hosts:
            return JSONResponse({"detail": "host_not_allowed", "host": host}, 403)
        # A JSON content type cannot be sent across origins without a preflight, which is never granted here.
        # The same goes for PUT and DELETE, whatever they carry.
        if request.method == "POST" and not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "json_only"}, 415)
        # The agent shares a network with this server. It gets the gateway, not the page.
        if request.client and request.client.host in await agent_addresses():
            return JSONResponse({"detail": "not_for_the_agent"}, 403)
        response = await call_next(request)
        response.headers["content-security-policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; "
            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        response.headers["x-content-type-options"] = "nosniff"
        response.headers["referrer-policy"] = "no-referrer"
        return response

    @page.get("/api/health")
    async def health():
        return {"ok": True}

    @page.get("/api/config")
    async def get_config():
        return {"provider": settings.provider, "model": settings.model, "models": settings.models, "missing": settings.missing,
                "destination": urlparse(settings.base_url).netloc, "max_requests": settings.max_requests}

    @page.get("/api/examples")
    async def examples(lang: Literal["ko", "en"] = "ko"):
        return library.listing(lang)

    @page.put("/api/files/{name:path}", status_code=204)
    async def upload(name: str, request: Request, replace: bool = False):
        """Save the request body as a file in `my-files`."""
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > MAX_FILE_BYTES:
                raise HTTPException(413, "too_large")
        try:
            library.save(name, bytes(data), replace)
        except Refused as e:
            raise HTTPException(REFUSED.get(str(e), 400), str(e)) from None

    @page.delete("/api/files/{name:path}", status_code=204)
    async def remove(name: str):
        try:
            library.delete(name)
        except Refused as e:
            raise HTTPException(REFUSED.get(str(e), 400), str(e)) from None

    @page.post("/api/run")
    async def start(body: RunIn):
        if settings.missing:
            raise HTTPException(409, f"missing_{settings.missing}")
        model = body.model or settings.model
        if model not in settings.models:
            raise HTTPException(400, "unknown_model")
        for _ in range(30):  # a run that was just stopped needs a moment to clean up
            if not runs.busy.locked():
                break
            await asyncio.sleep(0.1)
        else:
            raise HTTPException(409, "busy")
        try:
            files, watch = library.open(body.source, body.lang)
        except KeyError:
            raise HTTPException(404, "unknown_source") from None
        run = Run(task=body.task, mode=body.mode, files=files, watch=watch, settings=replace(settings, model=model))
        runs.add(run)

        async def lines():
            async with runs.busy:
                async for event in run.stream(client):
                    yield json.dumps(event, ensure_ascii=False) + "\n"

        return StreamingResponse(lines(), media_type="application/x-ndjson",
                                 headers={"cache-control": "no-store", "x-accel-buffering": "no"})

    @page.get("/api/run/{run_id}/request/{n}")
    async def raw_request(run_id: str, n: int):
        """The body of request `n`, byte for byte as it was forwarded."""
        run = runs.get(run_id)
        if run is None or not 1 <= n <= len(run.bodies):
            raise HTTPException(404, "not_found")
        return Response(run.bodies[n - 1], media_type="application/json",
                        headers={"content-disposition": f'attachment; filename="request-{n}.json"', "cache-control": "no-store"})

    if settings.static_dir.is_dir():
        page.mount("/", StaticFiles(directory=settings.static_dir, html=True))

    @gateway.post("/{run_id}/v1/{path:path}")
    async def forward(run_id: str, path: str, request: Request):
        token = request.headers.get("x-api-key") or request.headers.get("authorization", "").removeprefix("Bearer ")
        run = runs.authorised(run_id, token)
        if run is None:
            raise HTTPException(401, "unknown run")
        if path != PATHS[settings.provider]:
            raise HTTPException(404, "not forwarded")
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise HTTPException(413, "too large")
        try:
            json.loads(raw)
        except ValueError:
            raise HTTPException(400, "not JSON") from None  # it could not be shown, so it is not sent
        status, headers, chunks = await run.forward(client, raw, dict(request.headers))
        return StreamingResponse(chunks, status, headers)

    return page, gateway


def become_owner_of(folder: Path) -> None:
    """Started as root, go on as whoever owns `folder`: uploads can be written and belong to that person."""
    if os.getuid() == 0 and folder.is_dir() and (owner := folder.stat()).st_uid:
        os.setgroups([])
        os.setgid(owner.st_gid)
        os.setuid(owner.st_uid)


async def serve() -> None:
    settings = config.load()
    become_owner_of(settings.my_files_dir)
    page, gateway = build(settings)
    servers = [uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=port, log_level="warning", access_log=False,
                                             timeout_graceful_shutdown=2, server_header=False))
               for app, port in ((page, 8080), (gateway, 8081))]
    print("Agent Outbox is ready", flush=True)
    await asyncio.gather(*(s.serve() for s in servers))


if __name__ == "__main__":
    asyncio.run(serve())
