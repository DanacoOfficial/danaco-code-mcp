#!/usr/bin/env bash
# Copyright (c) @@YEAR@@ Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/ci/check-headers.sh
# Responsibility:   Checks the producer header of the tracked files.
# Dependencies:     git
# Author:           Danaco Official
# Version:          @@VERSION@@, @@DATE@@
# License:          see the LICENSE file or https://www.danaco-group.pl

# Kontrola nagłówków producenta: pierwsze wiersze każdego pliku tekstowego z komentarzem zawierają wiersz praw autorskich.
# Użycie: check-headers.sh [--staged]; bez opcji sprawdza wszystkie pliki śledzone przez git.
set -euo pipefail

marker='Copyright [(]c[)] [0-9]{4} Danaco Official [|] Danaco Holding Group Sp[.] z o[.]o[.] All rights reserved[.]'
skip_directories='(^|/)(node_modules|vendor|third_party|target|dist|build|testdata|fixtures|snapshots)/'
failures=0

if [ "${1:-}" = "--staged" ]; then
  files=$(git diff --cached --name-only --diff-filter=ACM)
else
  files=$(git ls-files)
fi

has_comment_syntax() {
  case "$1" in
    LICENSE|NOTICE|*.json|*.lock|pnpm-lock.yaml|*.png|*.jpg|*.svg|*.ico|*.pdf) return 1 ;;
    *.md|*.sh|*.bash|*.yml|*.yaml|*.toml|*.py|*.ini|*.cfg|*.conf|*.js|*.mjs|*.cjs|*.ts|*.tsx|*.jsx|*.go|*.rs|*.c|*.h|*.cpp|*.java|*.kt|*.php|*.sql|*.css|*.html) return 0 ;;
    .editorconfig|.gitattributes|.gitignore|.env.example|CODEOWNERS|*/CODEOWNERS|.githooks/*) return 0 ;;
    *) return 1 ;;
  esac
}

while IFS= read -r file; do
  [ -n "$file" ] || continue
  if printf '%s\n' "$file" | grep -Eq "$skip_directories"; then
    continue
  fi
  if has_comment_syntax "$file" && ! head -n 12 -- "$file" | grep -Eq "$marker"; then
    echo "brak nagłówka producenta: $file" >&2
    failures=$((failures + 1))
  fi
done <<< "$files"

if [ "$failures" -ne 0 ]; then
  echo "check-headers: $failures plików bez nagłówka" >&2
  exit 1
fi
echo "check-headers: nagłówki poprawne"
