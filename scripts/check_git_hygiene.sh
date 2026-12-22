#!/usr/bin/env bash
# Verify that no locally excluded file is tracked, staged or named in .gitignore,
# and that no commit message carries a co-author trailer.
# Patterns are read from .git/info/exclude so none are written in tracked files.
set -euo pipefail

root="$(git rev-parse --show-toplevel)"
cd "$root"
exclude_file="$(git rev-parse --git-path info/exclude)"
status=0

patterns=()
while IFS= read -r line; do
  case "$line" in ''|'#'*) continue ;; esac
  patterns+=("$line")
done < "$exclude_file"

if [ "${#patterns[@]}" -eq 0 ]; then
  echo "hygiene: no patterns in $exclude_file"; exit 1
fi

for p in "${patterns[@]}"; do
  bare="${p%/}"
  if grep -qiF -- "$bare" .gitignore 2>/dev/null; then
    echo "hygiene: '$p' appears in .gitignore"; status=1
  fi
  if git ls-files | grep -qiF -- "$bare"; then
    echo "hygiene: tracked file matches '$p'"; status=1
  fi
  if git diff --cached --name-only | grep -qiF -- "$bare"; then
    echo "hygiene: staged file matches '$p'"; status=1
  fi
done

if git log --format=%B | grep -qi '^co-authored-by:'; then
  echo "hygiene: commit message has a co-author trailer"; status=1
fi

[ "$status" -eq 0 ] && echo "hygiene: ok"
exit "$status"
