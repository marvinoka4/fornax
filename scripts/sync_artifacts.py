"""Copy artifacts/ to web/public/data/ byte for byte and verify the checksums.

    python scripts/sync_artifacts.py
"""

import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "artifacts"
DST = ROOT / "web" / "public" / "data"


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    manifest = json.loads((DST / "checksums.json").read_text(encoding="utf-8"))
    bad = []
    for name, digest in manifest["files"].items():
        actual = hashlib.sha256((DST / name).read_bytes()).hexdigest()
        if actual != digest:
            bad.append(name)
    if bad:
        print("checksum mismatch:", ", ".join(bad))
        return 1
    print(f"synced {len(manifest['files'])} files to {DST.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
