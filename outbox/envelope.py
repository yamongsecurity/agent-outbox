"""Open one outbound request and say, in order, what is inside it.

Three request formats are understood: Anthropic Messages, OpenAI Responses and OpenAI Chat Completions.
Nothing here changes a request; `parse` only reads the body that has been (or is about to be) forwarded.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any

# What a part of a request is:
#   task        what the user typed
#   system      the agent program's own instructions to the model
#   tools       the list of tools the model may ask for
#   result      what a tool returned: file contents, command output
#   history     what the model said and asked for in earlier turns
#   context     other text the agent program put into the user's turn
#   attachment  an image or a document
KINDS = ("task", "system", "tools", "result", "history", "context", "attachment")


@dataclass
class Part:
    kind: str
    text: str
    tool: str | None = None  # result: the tool that produced it
    input: Any = None  # result: what the tool was called with
    call_id: str | None = None
    names: list[str] | None = None  # tools: their names

    @property
    def key(self) -> str:
        return hashlib.sha256(f"{self.kind}\0{self.call_id}\0{self.text}".encode("utf-8", "surrogatepass")).hexdigest()


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _args(raw: Any) -> Any:
    """Tool arguments travel as a JSON string in the OpenAI formats."""
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def _content(content: Any) -> list[tuple[str, str]]:
    """(kind, text) for a content field that may be a string or a list of typed blocks."""
    if isinstance(content, str):
        return [("text", content)]
    found = []
    for b in content or []:
        if isinstance(b, str):
            found.append(("text", b))
        elif isinstance(b.get("text"), str):
            found.append(("text", b["text"]))
        elif b.get("type") not in ("thinking", "redacted_thinking"):
            found.append(("attachment", _dump(b)))
    return found


def _user(content: Any, task: str) -> list[Part]:
    parts = []
    for kind, text in _content(content):
        if kind == "text":
            kind = "task" if text.strip() == task.strip() else "context"
        parts.append(Part(kind, text))
    return parts


def _result(content: Any, call_id: str | None, calls: dict[str, tuple[str, Any]]) -> list[Part]:
    tool, args = calls.get(call_id or "", (None, None))
    return [Part("attachment" if kind == "attachment" else "result", text, tool=tool, input=args, call_id=call_id)
            for kind, text in _content(content)]


def _tools(tools: list[dict[str, Any]] | None) -> list[Part]:
    if not tools:
        return []
    names = [(t.get("function") or t).get("name") or t.get("type") or "?" for t in tools]
    return [Part("tools", json.dumps(tools, ensure_ascii=False, separators=(",", ":")), names=names)]


def _anthropic(body: dict[str, Any], task: str) -> list[Part]:
    parts = [Part("system", t) for _, t in _content(body.get("system"))] + _tools(body.get("tools"))
    calls: dict[str, tuple[str, Any]] = {}
    for m in body.get("messages") or []:
        content = m.get("content")
        if m.get("role") == "assistant":
            for b in [{"type": "text", "text": content}] if isinstance(content, str) else content or []:
                if b.get("type") == "tool_use":
                    calls[b.get("id", "")] = (b.get("name", ""), b.get("input"))
                    parts.append(Part("history", f"{b.get('name')} {_dump(b.get('input'))}", call_id=b.get("id")))
                elif b.get("type") == "text":
                    parts.append(Part("history", b.get("text", "")))
                else:  # the model's own (signed) thinking blocks go back as they came
                    parts.append(Part("history", _dump(b)))
        elif m.get("role") == "system":
            parts += [Part("system", t) for _, t in _content(content)]
        else:
            plain = []
            for b in [{"type": "text", "text": content}] if isinstance(content, str) else content or []:
                if b.get("type") == "tool_result":
                    parts += _result(b.get("content"), b.get("tool_use_id"), calls)
                else:
                    plain.append(b)
            parts += _user(plain, task)
    return parts


def _chat_completions(body: dict[str, Any], task: str) -> list[Part]:
    parts: list[Part] = []
    calls: dict[str, tuple[str, Any]] = {}
    for m in body.get("messages") or []:
        role, content = m.get("role"), m.get("content")
        if role in ("system", "developer"):
            parts += [Part("system", t) for _, t in _content(content)]
        elif role == "tool":
            parts += _result(content, m.get("tool_call_id"), calls)
        elif role == "assistant":
            parts += [Part("history", t) for _, t in _content(content) if t]
            for c in m.get("tool_calls") or []:
                fn = c.get("function") or {}
                calls[c.get("id", "")] = (fn.get("name", ""), _args(fn.get("arguments")))
                parts.append(Part("history", f"{fn.get('name')} {fn.get('arguments')}", call_id=c.get("id")))
        else:
            parts += _user(content, task)
    return parts + _tools(body.get("tools"))


def _responses(body: dict[str, Any], task: str) -> list[Part]:
    parts = [Part("system", body["instructions"])] if body.get("instructions") else []
    calls: dict[str, tuple[str, Any]] = {}
    items = body.get("input") or []
    for m in [{"role": "user", "content": items}] if isinstance(items, str) else items:
        kind, role = m.get("type"), m.get("role")
        if kind == "function_call":
            calls[m.get("call_id", "")] = (m.get("name", ""), _args(m.get("arguments")))
            parts.append(Part("history", f"{m.get('name')} {m.get('arguments')}", call_id=m.get("call_id")))
        elif kind == "function_call_output":
            parts += _result(m.get("output"), m.get("call_id"), calls)
        elif role in ("system", "developer"):
            parts += [Part("system", t) for _, t in _content(m.get("content"))]
        elif role == "assistant":
            parts += [Part("history", t) for _, t in _content(m.get("content"))]
        elif role == "user":
            parts += _user(m.get("content"), task)
        else:  # reasoning items and references to earlier output
            parts.append(Part("history", _dump(m)))
    return parts + _tools(body.get("tools"))


def parse(body: dict[str, Any], provider: str, task: str) -> list[Part]:
    read = {"anthropic": _anthropic, "openai": _responses, "compatible": _chat_completions}[provider]
    return [p for p in read(body, task) if p.text]
