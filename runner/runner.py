"""Runs opencode inside the agent container. Standard library only.

This container holds no API key, has no route to the internet and mounts nothing from the host. It gets a job
(task, copies of the files, address of the gateway), works in a temporary folder and reports each tool call.

    POST /run   ->  one JSON object per line: tool | ping | exit
"""

from __future__ import annotations

import base64
import json
import os
import queue
import shutil
import signal
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

WORK = Path(os.environ.get("OUTBOX_WORK_DIR", "/work"))
MAX_OUTPUT = 20_000
MAX_FILES, MAX_FILE_BYTES = 80, 500_000

NPM = {"anthropic": "@ai-sdk/anthropic", "openai": "@ai-sdk/openai", "compatible": "@ai-sdk/openai-compatible"}
# Everything the agent does is allowed, commands included: the container is the fence. Off are the tools that
# need the internet, a person to answer, or a second agent, none of which exist in here.
PERMISSIONS = {"*": "allow", "webfetch": "deny", "websearch": "deny", "codesearch": "deny", "question": "deny",
               "task": "deny", "skill": "deny", "lsp": "deny"}
FLAGS = {f"OPENCODE_{name}": "1" for name in (
    "PURE", "DISABLE_DEFAULT_PLUGINS", "DISABLE_MODELS_FETCH", "DISABLE_AUTOUPDATE", "DISABLE_CLAUDE_CODE",
    "DISABLE_EXTERNAL_SKILLS", "DISABLE_PROJECT_CONFIG", "DISABLE_LSP_DOWNLOAD", "DISABLE_AUTOCOMPACT")}


def opencode_config(job: dict[str, Any]) -> dict[str, Any]:
    model = {"name": job["model"], "tool_call": True, "temperature": False, "limit": {"context": 200_000, "output": 16_000}}
    return {
        "$schema": "https://opencode.ai/config.json", "share": "disabled", "autoupdate": False, "lsp": False, "formatter": False,
        "model": f"outbox/{job['model']}", "small_model": f"outbox/{job['model']}", "permission": PERMISSIONS,
        "provider": {"outbox": {"npm": NPM[job["provider"]], "name": "Agent Outbox", "models": {job["model"]: model},
                                # Not a key: a one-run pass for the gateway, which adds the real key outside.
                                "options": {"baseURL": job["gateway"], "apiKey": job["token"]}}},
    }


def write_files(root: Path, files: dict[str, str]) -> None:
    for name, data in files.items():
        target = (root / name).resolve()
        if root.resolve() not in target.parents:
            raise ValueError(f"path leaves the workspace: {name}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(base64.b64decode(data))


def read_files(root: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        if len(files) >= MAX_FILES:
            break
        if path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_FILE_BYTES:
            files[path.relative_to(root).as_posix()] = base64.b64encode(path.read_bytes()).decode()
    return files


def relative(value: Any, root: str) -> Any:
    """Paths as the user knows them, without the temporary folder in front."""
    if isinstance(value, str):
        return value.replace(root + "/", "").replace(root, ".")
    if isinstance(value, list):
        return [relative(v, root) for v in value]
    if isinstance(value, dict):
        return {k: relative(v, root) for k, v in value.items()}
    return value


def tool_event(part: dict[str, Any], root: str) -> dict[str, Any]:
    state = part.get("state") or {}
    output = state.get("output")
    return {"type": "tool", "id": part.get("callID"), "tool": part.get("tool"), "status": state.get("status"),
            "input": relative(state.get("input"), root), "error": relative(state.get("error"), root),
            "output": relative(output[:MAX_OUTPUT] if isinstance(output, str) else output, root)}


def run(job: dict[str, Any], send) -> None:
    base = WORK / f"run-{os.urandom(6).hex()}"
    folder, home = base / "files", base / "home"
    log: list[str] = []
    lines: queue.Queue = queue.Queue()
    proc = None
    try:
        folder.mkdir(parents=True)
        write_files(folder, job["files"])
        dirs = {f"XDG_{n.upper()}_HOME": home / n for n in ("config", "data", "cache", "state")}
        for d in dirs.values():
            d.mkdir(parents=True)
        env = {"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8", "TERM": "dumb", "NO_COLOR": "1",
               "TMPDIR": str(base), **{k: str(v) for k, v in dirs.items()}, **FLAGS,
               "OPENCODE_CONFIG_CONTENT": json.dumps(opencode_config(job))}
        proc = subprocess.Popen(["opencode", "run", "--format", "json", "--title", "Agent Outbox"], cwd=folder, env=env,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)

        def pump(stream, kind: str) -> None:
            for raw in stream:
                lines.put((kind, raw))
            lines.put(("end", b""))

        for stream, kind in ((proc.stdout, "out"), (proc.stderr, "err")):
            threading.Thread(target=pump, args=(stream, kind), daemon=True).start()
        # On stdin the task arrives as typed; as an argument opencode would wrap it in quotes.
        proc.stdin.write(job["task"].encode())
        proc.stdin.close()

        deadline, ended, reason = time.monotonic() + float(job["timeout"]), 0, "done"
        while ended < 2:
            if time.monotonic() > deadline:
                reason = "timeout"
                break
            try:
                kind, raw = lines.get(timeout=1)
            except queue.Empty:
                send({"type": "ping"})  # fails once the other side has hung up, which ends the run
                continue
            if kind == "end":
                ended += 1
            elif kind == "err":
                log = [*log, raw.decode("utf-8", "replace").strip()][-12:]
            else:
                try:
                    event = json.loads(raw)
                except ValueError:
                    continue
                if event.get("type") == "tool_use":
                    send(tool_event(event.get("part") or {}, str(folder)))
                elif event.get("type") == "error":
                    log.append(json.dumps(event.get("error"), ensure_ascii=False)[:500])
        code = proc.wait(timeout=10) if reason == "done" else None
        send({"type": "exit", "code": code, "reason": reason, "log": "\n".join(filter(None, log))[-1500:],
              "files": read_files(folder)})
    finally:
        if proc is not None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
        shutil.rmtree(base, ignore_errors=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_: Any) -> None:
        pass

    def do_GET(self) -> None:
        self.send_response(200 if self.path == "/health" else 404)
        self.end_headers()

    def do_POST(self) -> None:
        if self.path != "/run":
            self.send_error(404)
            return
        job = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.send_response(200)
        self.send_header("content-type", "application/x-ndjson")
        self.end_headers()

        def send(event: dict[str, Any]) -> None:
            self.wfile.write(json.dumps(event, ensure_ascii=False).encode() + b"\n")
            self.wfile.flush()

        try:
            run(job, send)
        except (BrokenPipeError, ConnectionResetError):
            pass  # the run was stopped from the page
        except Exception as exc:
            send({"type": "exit", "code": 1, "reason": "error", "log": f"{exc.__class__.__name__}: {exc}", "files": {}})
        self.close_connection = True


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8090), Handler).serve_forever()
