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


def dumps_json(obj: Any) -> str:
    return json.dumps(normalise(obj), indent=2, sort_keys=True, ensure_ascii=True) + "\n"


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(dumps_json(obj))


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not text.endswith("\n"):
        text += "\n"
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
