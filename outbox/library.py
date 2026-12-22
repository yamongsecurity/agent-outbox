"""The files a run starts from: a bundled example, or the user's own `my-files` folder."""

from __future__ import annotations

import json
import os
import tempfile
import unicodedata
from collections.abc import Iterator
from pathlib import Path
from typing import Any

MAX_FILES = 40
MAX_FILE_BYTES = 500_000
MY_FILES = "my-files"
IGNORED = (".gitkeep", ".DS_Store")


class Refused(Exception):
    """A change to `my-files` that was not made; the message is a code the page has words for."""


def _walk(root: Path) -> Iterator[tuple[str, Path]]:
    """(name, path) of every file. Symbolic links are never followed: they could lead out of the folder."""
    for path in sorted(root.rglob("*")) if root.is_dir() else ():
        rel = path.relative_to(root)
        if path.is_symlink() or not path.is_file() or rel.name in IGNORED or rel.parts[0] == ".git":
            continue
        # macOS hands out decomposed Hangul; the model would write the composed form and miss the file.
        yield unicodedata.normalize("NFC", rel.as_posix()), path


def read_folder(root: Path) -> tuple[dict[str, bytes], list[str]]:
    """(files, skipped)."""
    files: dict[str, bytes] = {}
    skipped: list[str] = []
    for name, path in _walk(root):
        try:
            if len(files) >= MAX_FILES or path.stat().st_size > MAX_FILE_BYTES:
                skipped.append(name)
            else:
                files[name] = path.read_bytes()
        except OSError:
            skipped.append(name)
    return files, skipped


class Library:
    def __init__(self, samples: Path, my_files: Path) -> None:
        self.samples, self.my_files = samples, my_files

    def _dirs(self) -> list[Path]:
        return sorted(p.parent for p in self.samples.glob("*/sample.json"))

    def listing(self, lang: str) -> list[dict[str, Any]]:
        rows = []
        for folder in self._dirs():
            meta = json.loads((folder / "sample.json").read_text("utf-8"))[lang]
            rows.append({"id": folder.name, "title": meta["title"], "task": meta["task"], "look": meta["look"],
                         "files": _show(read_folder(folder / lang)[0])})
        files, skipped = read_folder(self.my_files)
        rows.append({"id": MY_FILES, "title": None, "task": "", "look": None, "files": _show(files), "skipped": skipped})
        return rows

    def open(self, source: str, lang: str) -> tuple[dict[str, bytes], list[dict[str, str]]]:
        """(files, values to point out)."""
        if source == MY_FILES:
            return read_folder(self.my_files)[0], []
        folder = next((d for d in self._dirs() if d.name == source), None)
        if folder is None:
            raise KeyError(source)
        meta = json.loads((folder / "sample.json").read_text("utf-8"))[lang]
        return read_folder(folder / lang)[0], meta.get("watch", [])

    def save(self, name: str, data: bytes, replace: bool = False) -> None:
        """Put a file in `my-files`. An existing file is somebody's original, so it is only replaced when told to."""
        name = unicodedata.normalize("NFC", name)
        if (not name.strip() or name in (".", "..", ".git", *IGNORED) or len(name.encode()) > 200
                or any(c in '/\\' or not c.isprintable() for c in name)):
            raise Refused("bad_name")
        if len(data) > MAX_FILE_BYTES:
            raise Refused("too_large")
        there = dict(_walk(self.my_files))
        target = there.get(name, self.my_files / name)
        if os.path.lexists(target):
            if not target.is_file() or target.is_symlink():
                raise Refused("bad_name")
            if not replace:
                raise Refused("exists")
        elif len(there) >= MAX_FILES:
            raise Refused("too_many")
        try:
            # Written next to the target and moved into place, so a run never starts from half a file.
            fd, part = tempfile.mkstemp(prefix=".upload-", dir=self.my_files)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                os.chmod(part, 0o644)
                os.replace(part, target)
            except BaseException:
                os.unlink(part)
                raise
        except OSError:
            raise Refused("not_writable") from None

    def delete(self, name: str) -> None:
        path = dict(_walk(self.my_files)).get(unicodedata.normalize("NFC", name))
        if path is None:
            raise Refused("not_found")
        try:
            path.unlink()
        except OSError:
            raise Refused("not_writable") from None


def _show(files: dict[str, bytes]) -> list[dict[str, Any]]:
    rows = []
    for path, raw in files.items():
        try:
            text = None if b"\0" in raw else raw.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        rows.append({"path": path, "chars": len(text or ""), "text": text[:20_000] if text is not None else None})
    return rows
