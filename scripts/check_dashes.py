"""Fail if any tracked or staged text file contains an em dash or en dash."""

import subprocess
import sys

BANNED = {"\u2013": "en dash", "\u2014": "em dash"}


def tracked_files() -> list[str]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], check=True, capture_output=True
    ).stdout
    return [p for p in out.decode().split("\0") if p]


def main() -> int:
    failures = []
    for path in tracked_files():
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        for number, line in enumerate(text.splitlines(), start=1):
            for char, name in BANNED.items():
                if char in line:
                    failures.append(f"{path}:{number}: {name}")
    for failure in failures:
        print(failure)
    if failures:
        print(f"{len(failures)} dash violation(s)")
        return 1
    print("check_dashes: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
