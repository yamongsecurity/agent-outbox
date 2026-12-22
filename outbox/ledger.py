"""The running account of a run: which files, and which sensitive-looking values, have left the machine."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .envelope import Part

# Only what can be recognised by its shape. Names, addresses and business secrets can not, and the page says so.
_LEFT, _RIGHT = r"(?<![0-9A-Za-z])", r"(?![0-9A-Za-z])"
_NUMBER = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?!\d)"  # not the comma between two columns
PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("secret", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("secret", re.compile(_LEFT + r"(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}|" + _LEFT + r"(?:AKIA|ASIA)[0-9A-Z]{16}" + _RIGHT
                          + r"|" + _LEFT + r"gh[pousr]_[A-Za-z0-9]{20,}|" + _LEFT + r"xox[abprs]-[A-Za-z0-9-]{10,}")),
    ("secret", re.compile(r"(?i)(?:password|passwd|secret|token|api[_-]?key|비밀번호)[\"']?\s*[:=]\s*[\"']?([^\s\"',;]{6,})")),
    ("email", re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")),
    ("resident", re.compile(_LEFT + r"\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])-[1-8]\d{6}" + _RIGHT)),
    ("resident", re.compile(r"(?<![0-9A-Za-z-])\d{3}-\d{2}-\d{4}(?![0-9A-Za-z-])")),  # US Social Security number
    ("card", re.compile(_LEFT + r"\d{4}[- ]\d{4}[- ]\d{4}[- ]\d{4}" + _RIGHT)),
    ("phone", re.compile(_LEFT + r"(?:01[016789]|0(?:2|[3-6]\d|70))[- ]\d{3,4}[- ]\d{4}" + _RIGHT)),
    ("phone", re.compile(r"(?<!\d)(?:\+1 )?\(\d{3}\) \d{3}-\d{4}" + _RIGHT)),
    ("money", re.compile(r"[$€£₩]\s?\d[\d,]*(?:\.\d+)?|" + _LEFT + _NUMBER + r"(?:\s?(?:억|천만|백만|만|천))?"
                         r"(?:\s?" + _NUMBER + r"(?:\s?(?:천만|백만|만|천))?)?\s?원(?![가격칙장문본인료자])")),
]
MIN_LINE = 6  # shorter lines ("---", "}") turn up everywhere and prove nothing

# A value somebody already covered up: <redacted>, [MASKED], ****, ${DB_PASSWORD}
PLACEHOLDER = re.compile(r"[<\[({].*|\$\{?\w+\}?|[*xX•.]+|(?i:redacted|masked|hidden)")


def find_values(text: str, watch: list[dict[str, str]] = ()) -> list[tuple[str, str]]:
    """(type, value) for everything recognisable in `text`, without overlaps, in order of appearance."""
    hits: list[tuple[int, int, str, str]] = []

    def add(start: int, end: int, kind: str) -> None:
        if start < end and not any(s < end and start < e for s, e, _, _ in hits):
            hits.append((start, end, kind, text[start:end]))

    for w in watch:
        for m in re.finditer(re.escape(w["value"]), text):
            add(m.start(), m.end(), w["type"])
    for kind, pattern in PATTERNS:
        for m in pattern.finditer(text):
            start, end = m.span(1) if m.re.groups and m.group(1) else m.span()
            if kind != "secret" or not PLACEHOLDER.fullmatch(text[start:end]):
                add(start, end, kind)
    seen: dict[str, str] = {}
    for _, _, kind, value in sorted(hits):
        seen.setdefault(value.strip(), kind)
    return [(kind, value) for value, kind in seen.items()]


@dataclass
class Ledger:
    task: str
    files: dict[str, str]  # path -> text; binary files are listed with an empty text
    watch: list[dict[str, str]] = field(default_factory=list)  # values a bundled example wants pointed out
    sent: dict[str, Part] = field(default_factory=dict)  # every distinct part that has left, by key
    typed_chars: int = 0
    total_chars: int = 0
    total_bytes: int = 0
    requests: int = 0

    def __post_init__(self) -> None:
        self.typed_chars = len(self.task)
        owners: dict[str, int] = {}
        lines = {p: {ln.strip() for ln in t.splitlines() if len(ln.strip()) >= MIN_LINE} for p, t in self.files.items()}
        for found in lines.values():
            for ln in found:
                owners[ln] = owners.get(ln, 0) + 1
        # A line that several files share does not tell which of them was read.
        self._lines = {p: {ln for ln in found if owners[ln] == 1} or found for p, found in lines.items()}
        self._typed = {v for _, v in find_values(self.task, self.watch)}

    def add(self, parts: list[Part], size: int) -> list[bool]:
        """Record one request. Returns, per part, whether this is the first time it leaves."""
        new = [p.key not in self.sent for p in parts]
        for p in parts:
            self.sent.setdefault(p.key, p)
        self.requests += 1
        self.total_chars += sum(len(p.text) for p in parts)
        self.total_bytes += size
        return new

    def _pulled(self) -> list[Part]:
        return [p for p in self.sent.values() if p.kind in ("result", "context")]

    def exposure(self) -> list[dict[str, Any]]:
        """Per file: how much of its text has been in a request, 0 to 1."""
        out = "\n".join(p.text for p in self._pulled())
        rows = []
        for path, text in sorted(self.files.items()):
            lines = self._lines[path]
            total = sum(map(len, lines))
            share = sum(len(ln) for ln in lines if ln in out) / total if total else 0.0
            rows.append({"path": path, "chars": len(text), "share": round(share, 3), "named": path in out})
        return rows

    def values(self) -> list[dict[str, Any]]:
        """Sensitive-looking values that left, and whether the user typed them or the agent fetched them."""
        rows = [{"type": k, "value": v, "typed": True, "path": None} for k, v in find_values(self.task, self.watch)]
        known = set(self._typed)
        for p in self._pulled():
            for kind, value in find_values(p.text, self.watch):
                if value in known:
                    continue
                known.add(value)
                path = next((f for f, t in sorted(self.files.items()) if value in t), None)
                rows.append({"type": kind, "value": value, "typed": False, "path": path})
        return rows

    def snapshot(self) -> dict[str, Any]:
        return {"typed_chars": self.typed_chars, "total_chars": self.total_chars, "total_bytes": self.total_bytes,
                "requests": self.requests, "files": self.exposure(), "values": self.values()}
