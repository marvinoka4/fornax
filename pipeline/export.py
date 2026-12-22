"""Deterministic writers. Floats are rounded to 12 significant digits."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

SIGNIFICANT_DIGITS = 12


def fmt_float(x: float) -> float:
    if x != x or math.isinf(x):
        raise ValueError("non-finite value cannot be exported")
    if x == 0.0:
        return 0.0
    return float(f"{x:.{SIGNIFICANT_DIGITS}g}")


def normalise(obj: Any) -> Any:
    """Round floats and convert tuples so output is stable."""
    if isinstance(obj, float):
        return fmt_float(obj)
    if isinstance(obj, dict):
        return {str(k): normalise(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [normalise(v) for v in obj]
    return obj


def dumps_json(obj: Any, compact: bool = False) -> str:
    if compact:
        return json.dumps(normalise(obj), separators=(",", ":"), sort_keys=True, ensure_ascii=True) + "\n"
    return json.dumps(normalise(obj), indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def write_json(path: Path, obj: Any, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(dumps_json(obj, compact))


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


# --- CSV and checksums ------------------------------------------------------

import csv  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402


def _csv_cell(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return repr(fmt_float(v))
    return str(v)


def dumps_csv(rows: list[dict], columns: tuple[str, ...]) -> str:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(columns)
    for row in rows:
        writer.writerow([_csv_cell(row.get(c)) for c in columns])
    return buf.getvalue()


def write_csv(path: Path, rows: list[dict], columns: tuple[str, ...]) -> None:
    write_text(path, dumps_csv(rows, columns))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksums(root: Path) -> dict:
    """SHA-256 of every file under root except checksums.json, sorted by path."""
    files = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.name != "checksums.json":
            files[p.relative_to(root).as_posix()] = sha256_file(p)
    data = {"algorithm": "sha256", "files": files}
    write_json(root / "checksums.json", data)
    return data
