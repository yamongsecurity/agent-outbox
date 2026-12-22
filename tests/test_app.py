"""The two servers against a fake provider, without Docker: the agent container is played by `agent()`."""

import base64
import json

import httpx
import pytest

from outbox import config
from outbox.app import build

BASE = dict(provider="anthropic", api_key="the-real-key", base_url="http://provider/v1", model="m", allowed_hosts=("localhost",))
pytestmark = pytest.mark.asyncio
SSE = (b'data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}\n\n'
       b'data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"hi"}}\n\n'
       b'data: {"type":"message_delta","delta":{"stop_reason":"end_turn"}}\n\n')


class World:
    """Routes the app's outgoing calls: to the provider, or to the agent container, which calls the gateway back."""

    def __init__(self, tmp_path, requests=(), status=200, **settings):
        self.seen, self.requests, self.status, self.statuses = [], list(requests), status, []
        (tmp_path / "note.md").write_text("call me@corp.example", "utf-8")
        self.settings = config.Settings(**{**BASE, "my_files_dir": tmp_path, "static_dir": tmp_path / "none", **settings})
        self.page, self.gateway = build(self.settings, httpx.AsyncClient(transport=httpx.MockTransport(self.route)))

    async def route(self, request):
        if request.url.host == "agent":
            return httpx.Response(200, content=self.agent(json.loads(request.content)))
        self.seen.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {"message": "nope"}})
        return httpx.Response(200, content=SSE, headers={"content-type": "text/event-stream"})

    async def agent(self, job):
        self.job = job
        async with httpx.AsyncClient(transport=httpx.ASGITransport(self.gateway), base_url="http://web:8081") as c:
            for raw in self.requests:
                r = await c.post(job["gateway"].removeprefix("http://web:8081") + "/messages", content=raw, headers={"x-api-key": job["token"]})
                self.statuses.append(r.status_code)
                yield b'{"type":"ping"}\n'
        yield json.dumps({"type": "exit", "code": 0, "reason": "done", "log": "", "files": {
            **job["files"], "new.md": base64.b64encode(b"made").decode()}}).encode() + b"\n"

    def browser(self, **headers):
        return httpx.AsyncClient(transport=httpx.ASGITransport(self.page), base_url="http://localhost", headers=headers)

    async def run(self, mode="agent", task="hello"):
        async with self.browser() as c:
            r = await c.post("/api/run", json={"source": "my-files", "task": task, "mode": mode})
            return [json.loads(line) for line in r.text.splitlines()]


async def test_requests_pass_through_byte_for_byte(tmp_path):
    raw = '{ "messages" : [ {"role":"user", "content":"hello"} ],\n "stream":true}'.encode()
    w = World(tmp_path, [raw])
    events = await w.run()
    assert w.seen[0].content == raw
    assert w.seen[0].headers["x-api-key"] == "the-real-key"
    run_id = events[0]["id"]
    async with w.browser() as c:
        assert (await c.get(f"/api/run/{run_id}/request/1")).content == raw
        assert (await c.get(f"/api/run/{run_id}/request/2")).status_code == 404
    assert events[-1]["answer"] == "hi" and events[-1]["error"] is None
    assert [e["files"] for e in events if e["type"] == "changes"] == [[{"path": "new.md", "status": "created", "text": "made"}]]


async def test_the_agent_never_gets_the_key(tmp_path):
    w = World(tmp_path, [b'{"messages":[]}'])
    events = await w.run()
    assert "the-real-key" not in json.dumps(w.job) and "the-real-key" not in json.dumps(events)


async def test_the_model_alone_gets_only_the_question(tmp_path):
    w = World(tmp_path)
    events = await w.run("chat")
    assert json.loads(w.seen[0].content)["messages"] == [{"role": "user", "content": "hello"}]
    assert events[-1]["ledger"]["total_chars"] == len("hello") and events[-1]["answer"] == "hi"


async def test_a_finished_run_can_send_nothing_more(tmp_path):
    w = World(tmp_path, [b'{"messages":[]}'])
    await w.run()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(w.gateway), base_url="http://web:8081") as c:
        path = w.job["gateway"].removeprefix("http://web:8081") + "/messages"
        assert (await c.post(path, content=b"{}", headers={"x-api-key": w.job["token"]})).status_code == 401
    assert len(w.seen) == 1


async def test_request_limit(tmp_path):
    w = World(tmp_path, [b'{"messages":[]}'] * 3, max_requests=2)
    events = await w.run()
    assert len(w.seen) == 2 and events[-1]["error"]["code"] == "too_many_requests"


@pytest.mark.parametrize("status, code", [(401, "bad_key"), (404, "bad_model"), (400, "rejected")])
async def test_provider_errors_end_the_run(tmp_path, status, code):
    w = World(tmp_path, [b'{"messages":[]}'], status=status)
    assert (await w.run())[-1]["error"] == {"code": code, "detail": "nope"}


async def test_temporary_errors_are_left_to_the_agent_for_a_while(tmp_path):
    w = World(tmp_path, [b'{"messages":[]}'] * 5, status=529)
    assert (await w.run())[-1]["error"]["code"] == "rejected"
    assert len(w.seen) == 3


async def test_other_sites_cannot_reach_the_page_api(tmp_path):
    w = World(tmp_path)
    async with w.browser(host="evil.example") as c:
        assert (await c.get("/api/examples")).status_code == 403
    async with w.browser() as c:
        r = await c.post("/api/run", content='{"source":"my-files","task":"x"}', headers={"content-type": "text/plain"})
        assert r.status_code == 415
    assert not w.seen


async def test_a_missing_key_is_reported_before_anything_runs(tmp_path):
    w = World(tmp_path, api_key="")
    async with w.browser() as c:
        assert (await c.get("/api/config")).json()["missing"] == "api_key"
        assert (await c.post("/api/run", json={"source": "my-files", "task": "x"})).status_code == 409


async def test_links_out_of_my_files_are_not_followed(tmp_path):
    folder = tmp_path / "mine"
    folder.mkdir()
    (tmp_path / "outside.txt").write_text("private")
    (folder / "link.txt").symlink_to(tmp_path / "outside.txt")
    (folder / "ok.txt").write_text("fine")
    w = World(tmp_path, my_files_dir=folder)
    async with w.browser() as c:
        rows = (await c.get("/api/examples")).json()
    assert [f["path"] for f in rows[-1]["files"]] == ["ok.txt"]


async def test_files_can_be_uploaded_replaced_and_deleted(tmp_path):
    w = World(tmp_path)
    async with w.browser() as c:
        assert (await c.put("/api/files/%ED%95%9C%EA%B8%80%20%EB%A9%94%EB%AA%A8.txt", content="하나".encode())).status_code == 204
        assert (tmp_path / "한글 메모.txt").read_text("utf-8") == "하나"
        r = await c.put("/api/files/한글 메모.txt", content=b"two")
        assert (r.status_code, r.json()["detail"]) == (409, "exists") and (tmp_path / "한글 메모.txt").read_text("utf-8") == "하나"
        assert (await c.put("/api/files/한글 메모.txt?replace=true", content=b"two")).status_code == 204
        assert (tmp_path / "한글 메모.txt").read_bytes() == b"two"
        mine = (await c.get("/api/examples")).json()[-1]
        assert {f["path"] for f in mine["files"]} == {"note.md", "한글 메모.txt"}
        assert (await c.delete("/api/files/한글 메모.txt")).status_code == 204
        assert (await c.delete("/api/files/한글 메모.txt")).status_code == 404
    assert [p.name for p in tmp_path.iterdir()] == ["note.md"]


@pytest.mark.parametrize("name", ["%2E%2E%2Fout.txt", "sub%2Fa.txt", "a%5Cb.txt", "%2E%2E", "a%00b", "a%0Ab", ".gitkeep", "x" * 201])
async def test_uploads_stay_in_the_folder(tmp_path, name):
    folder = tmp_path / "mine"
    folder.mkdir()
    w = World(tmp_path, my_files_dir=folder)
    async with w.browser() as c:
        assert (await c.put(f"/api/files/{name}", content=b"x")).status_code in (400, 404, 405)
    assert not list(folder.iterdir()) and [p.name for p in tmp_path.iterdir() if p.is_file()] == ["note.md"]


async def test_uploads_never_write_or_delete_through_a_link(tmp_path):
    folder, outside = tmp_path / "mine", tmp_path / "outside.txt"
    folder.mkdir()
    outside.write_text("mine")
    (folder / "link.txt").symlink_to(outside)
    w = World(tmp_path, my_files_dir=folder)
    async with w.browser() as c:
        assert (await c.put("/api/files/link.txt?replace=true", content=b"x")).status_code == 400
        assert (await c.delete("/api/files/link.txt")).status_code == 404
    assert outside.read_text() == "mine"


async def test_upload_limits(tmp_path):
    from outbox.library import MAX_FILE_BYTES, MAX_FILES
    w = World(tmp_path)
    async with w.browser() as c:
        assert (await c.put("/api/files/big.txt", content=b"x" * (MAX_FILE_BYTES + 1))).status_code == 413
        for i in range(MAX_FILES - 1):
            (tmp_path / f"{i}.txt").write_text("x")
        assert (await c.put("/api/files/one-more.txt", content=b"x")).json()["detail"] == "too_many"
    async with w.browser(host="evil.example") as c:
        assert (await c.put("/api/files/a.txt", content=b"x")).status_code == 403


async def test_only_the_offered_models_can_be_used(tmp_path):
    w = World(tmp_path, choices=("a", "b"))
    async with w.browser() as c:
        assert (await c.get("/api/config")).json()["models"] == ["m", "a", "b"]
        ask = {"source": "my-files", "task": "x", "mode": "chat"}
        await c.post("/api/run", json=ask)
        await c.post("/api/run", json={**ask, "model": "b"})
        assert (await c.post("/api/run", json={**ask, "model": "other"})).json()["detail"] == "unknown_model"
        await c.post("/api/run", json={**ask, "mode": "agent", "model": "a"})
    assert [json.loads(r.content)["model"] for r in w.seen] == ["m", "b"] and w.job["model"] == "a"


async def test_the_default_model_comes_from_the_list(monkeypatch):
    for name in ("OUTBOX_MODEL", "OUTBOX_MODELS", "OUTBOX_PROVIDER", "LLM_BASE_URL", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    s = config.load()
    assert s.model == "claude-sonnet-5-6" and s.model in s.models
    monkeypatch.setenv("OUTBOX_MODELS", "x, y")
    assert (config.load().model, config.load().models) == ("x", ("x", "y"))
    monkeypatch.setenv("OUTBOX_MODEL", "z")
    assert config.load().models == ("z", "x", "y")
