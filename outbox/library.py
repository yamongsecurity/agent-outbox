"""The files a run starts from: a bundled example, or the user's own `my-files` folder."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path
from typing import Any

MAX_FILES = 40
MAX_FILE_BYTES = 500_000
MY_FILES = "my-files"


def read_folder(root: Path) -> tuple[dict[str, bytes], list[str]]:
    """(files, skipped). Symbolic links are never followed: they could lead out of the folder."""
    files: dict[str, bytes] = {}
    skipped: list[str] = []
    if not root.is_dir():
        return files, skipped
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.is_symlink() or not path.is_file() or rel.name in (".gitkeep", ".DS_Store") or rel.parts[0] == ".git":
            continue
        # macOS hands out decomposed Hangul; the model would write the composed form and miss the file.
        name = unicodedata.normalize("NFC", rel.as_posix())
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


def _show(files: dict[str, bytes]) -> list[dict[str, Any]]:
    rows = []
    for path, raw in files.items():
        try:
            text = None if b"\0" in raw else raw.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        rows.append({"path": path, "chars": len(text or ""), "text": text[:20_000] if text is not None else None})
    return rows
