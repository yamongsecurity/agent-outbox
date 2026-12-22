"""Read the model's streamed answer while it passes through, in the same three formats."""

from __future__ import annotations

import json
from typing import Any


class ReplyReader:
    """Feed it the raw bytes of the response; it returns new text and collects tool calls and usage."""

    def __init__(self, provider: str) -> None:
        self.provider = provider
        self.text = ""
        self.stop: str | None = None
        self.error: str | None = None
        self.usage = {"input": 0, "output": 0, "cached": 0}
        self._calls: dict[Any, dict[str, Any]] = {}
        self._buffer = b""

    @property
    def calls(self) -> list[dict[str, Any]]:
        out = []
        for c in self._calls.values():
            try:
                args = json.loads(c["args"]) if c["args"] else {}
            except ValueError:
                args = c["args"]
            out.append({"id": c["id"], "name": c["name"], "input": args})
        return out

    def feed(self, chunk: bytes) -> str:
        self._buffer += chunk.replace(b"\r\n", b"\n")
        fresh = ""
        while b"\n\n" in self._buffer:
            frame, self._buffer = self._buffer.split(b"\n\n", 1)
            data = b"\n".join(line[5:].strip() for line in frame.split(b"\n") if line.startswith(b"data:"))
            if not data or data == b"[DONE]":
                continue
            try:
                event = json.loads(data)
            except ValueError:
                continue
            fresh += {"anthropic": self._anthropic, "openai": self._responses,
                      "compatible": self._chat_completions}[self.provider](event) or ""
        self.text += fresh
        return fresh

    def _anthropic(self, e: dict[str, Any]) -> str | None:
        kind = e.get("type")
        if kind == "message_start":
            self._count_anthropic((e.get("message") or {}).get("usage"))
        elif kind == "content_block_start":
            b = e.get("content_block") or {}
            if b.get("type") == "tool_use":
                self._calls[e.get("index")] = {"id": b.get("id"), "name": b.get("name"), "args": ""}
            elif b.get("type") == "text":
                return ("\n\n" if self.text else "") + b.get("text", "")
        elif kind == "content_block_delta":
            d = e.get("delta") or {}
            if d.get("type") == "text_delta":
                return d.get("text")
            if d.get("type") == "input_json_delta" and e.get("index") in self._calls:
                self._calls[e["index"]]["args"] += d.get("partial_json", "")
        elif kind == "message_delta":
            self.stop = (e.get("delta") or {}).get("stop_reason") or self.stop
            self._count_anthropic(e.get("usage"))
        elif kind == "error":
            self.error = (e.get("error") or {}).get("message") or "error"
        return None

    def _count_anthropic(self, u: dict[str, Any] | None) -> None:
        if not u:
            return
        cached = u.get("cache_read_input_tokens") or 0
        total = (u.get("input_tokens") or 0) + cached + (u.get("cache_creation_input_tokens") or 0)
        self.usage["input"] = max(self.usage["input"], total)
        self.usage["cached"] = max(self.usage["cached"], cached)
        self.usage["output"] = max(self.usage["output"], u.get("output_tokens") or 0)

    def _chat_completions(self, e: dict[str, Any]) -> str | None:
        if e.get("error"):
            err = e["error"]
            self.error = err.get("message") if isinstance(err, dict) else str(err)
        if u := e.get("usage"):
            self.usage = {"input": u.get("prompt_tokens") or 0, "output": u.get("completion_tokens") or 0,
                          "cached": (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0}
        fresh = ""
        for choice in (e.get("choices") or [])[:1]:
            self.stop = choice.get("finish_reason") or self.stop
            delta = choice.get("delta") or {}
            fresh += delta.get("content") or ""
            for c in delta.get("tool_calls") or []:
                # Some servers leave out the index and send each call whole.
                slot = self._calls.setdefault(c.get("index", c.get("id")), {"id": None, "name": None, "args": ""})
                fn = c.get("function") or {}
                slot["id"] = c.get("id") or slot["id"]
                slot["name"] = fn.get("name") or slot["name"]
                slot["args"] += fn.get("arguments") or ""
        return fresh

    def _responses(self, e: dict[str, Any]) -> str | None:
        kind = e.get("type")
        if kind == "response.output_text.delta":
            return e.get("delta")
        if kind == "response.output_item.done" and (e.get("item") or {}).get("type") == "function_call":
            item = e["item"]
            self._calls[e.get("output_index")] = {"id": item.get("call_id"), "name": item.get("name"),
                                                  "args": item.get("arguments") or ""}
        elif kind in ("response.completed", "response.incomplete", "response.failed"):
            r = e.get("response") or {}
            u = r.get("usage") or {}
            self.stop = r.get("status")
            self.error = (r.get("error") or {}).get("message") or self.error
            self.usage = {"input": u.get("input_tokens") or 0, "output": u.get("output_tokens") or 0,
                          "cached": (u.get("input_tokens_details") or {}).get("cached_tokens") or 0}
        elif kind == "error":
            self.error = e.get("message") or "error"
        return None
