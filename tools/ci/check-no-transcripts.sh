#!/usr/bin/env bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/ci/check-no-transcripts.sh
# Responsibility:   Rejects files with session transcripts (conversation records) in the index or in the tracked files.
# Dependencies:     git
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl

# Użycie: tools/ci/check-no-transcripts.sh [--staged | --tracked] [--root KATALOG]
# Tryb --staged (domyślny) sprawdza pliki dodane lub zmienione w indeksie, tryb --tracked wszystkie pliki śledzone.
# Kod wyjścia: 0 brak zapisów rozmów, 1 znaleziono, 2 błąd wywołania.
set -euo pipefail

mode="staged"
root=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --staged) mode="staged" ;;
    --tracked) mode="tracked" ;;
    --root) root="${2:?brak katalogu po --root}"; shift ;;
    *) echo "check-no-transcripts: nieznany argument: $1" >&2; exit 2 ;;
  esac
  shift
done
if [ -n "$root" ]; then
  cd "$root"
fi

# Ścieżki zapisów rozmów: katalog konta agenta, zapisy projektów (`projects/**/*.jsonl`), katalogi sesji, historii plików i wyników narzędzi.
pattern='^danaco-official/|(^|/)projects/.*\.jsonl$|(^|/)sessions/|(^|/)file-history/|(^|/)tool-results/|(^|/)\.claude/'

if [ "$mode" = "staged" ]; then
  files=$(git diff --cached --name-only --diff-filter=ACMR)
else
  files=$(git ls-files)
fi

found=$(printf '%s\n' "$files" | grep -E "$pattern" || true)
if [ -n "$found" ]; then
  echo "check-no-transcripts: pliki z zapisem rozmów nie wchodzą do repozytorium:" >&2
  printf '%s\n' "$found" | sed 's/^/  /' >&2
  exit 1
fi

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
