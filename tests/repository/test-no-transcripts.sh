#!/usr/bin/env bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tests/repository/test-no-transcripts.sh
# Responsibility:   Checks that no transcript is tracked and that a commit with a transcript file is rejected.
# Dependencies:     tools/ci/check-no-transcripts.sh, .githooks/pre-commit
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl

# Test ochrony przed zapisami rozmów: repozytorium nie śledzi takich plików, a kontrola odrzuca plik transkryptu w indeksie
# (ścieżki katalogu konta, `projects/**/*.jsonl`, `sessions/`, `file-history/`) i wzorce `.gitignore` nie pozwalają go dodać bez `--force`.
set -euo pipefail

repository="$(cd "$(dirname "$0")/../.." && pwd)"
check="$repository/tools/ci/check-no-transcripts.sh"
failures=0

fail() {
  echo "test-no-transcripts: $1" >&2
  failures=$((failures + 1))
}

bash "$check" --tracked --root "$repository" || fail "repozytorium śledzi plik z zapisem rozmów"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
git -C "$work" init -q
git -C "$work" config user.name "Test"
git -C "$work" config user.email "test@example.invalid"
cp "$repository/.gitignore" "$work/.gitignore"

for path in "danaco-official/projects/subagent/a.jsonl" "danaco-official/memory/note.md" "x/projects/p/s.jsonl" "x/sessions/s.json" "x/file-history/h" "x/tool-results/r.txt"; do
  mkdir -p "$work/$(dirname "$path")"
  echo "{}" > "$work/$path"
  if git -C "$work" add -- "$path" 2>/dev/null; then
    fail ".gitignore nie blokuje dodania: $path"
  fi
  git -C "$work" add --force -- "$path"
  if bash "$check" --staged --root "$work" 2>/dev/null; then
    fail "kontrola nie odrzuciła pliku w indeksie: $path"
  fi
  git -C "$work" rm -q --cached -- "$path"
done

echo "dopuszczony" > "$work/ok.txt"
git -C "$work" add ok.txt
bash "$check" --staged --root "$work" || fail "kontrola odrzuciła zwykły plik"

if [ "$failures" -ne 0 ]; then
  exit 1
fi
echo "test-no-transcripts: zapisy rozmów są odrzucane"

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
