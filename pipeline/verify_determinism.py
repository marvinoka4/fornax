"""Run the pipeline twice in separate processes and compare every byte.

    python -m pipeline.verify_determinism
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path


def tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def compare(a: Path, b: Path) -> list[str]:
    ta, tb = tree(a), tree(b)
    problems = []
    for name in sorted(set(ta) | set(tb)):
        if name not in ta or name not in tb:
            problems.append(f"missing in one run: {name}")
        elif ta[name] != tb[name]:
            problems.append(f"differs: {name}")
    return problems


def main() -> int:
    with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
        for d in (d1, d2):
            subprocess.run([sys.executable, "-m", "pipeline.run", "--out", d], check=True,
                           stdout=subprocess.DEVNULL)
        problems = compare(Path(d1), Path(d2))
        count = len(tree(Path(d1)))
    if problems:
        print("\n".join(problems))
        print("NOT byte-identical")
        return 1
    print(f"byte-identical: {count} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
