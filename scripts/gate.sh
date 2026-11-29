#!/usr/bin/env bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
# Bramka monorepo danaco-code-mcp: testy rdzenia i każdego programu w osobnym procesie pytest (programy mają stan globalny procesu:
# rejestr zasobów, serwery), kontrola nazw narzędzi (taksonomia nazw, sekcja „Gwarancja globalnej unikalności”) i start serwera Danaco z odpowiedzią tools/list.
# Użycie: scripts/gate.sh [program ...]; kod wyjścia 0 = bramka zielona.
set -u
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root" || exit 2
export PYTHONDONTWRITEBYTECODE=1
targets=("$@")
if [ ${#targets[@]} -eq 0 ]; then
  targets=(core)
  for dir in shell files web tasks session agents programs vm cron lsp git remote; do
    if compgen -G "$dir/tests/test_*.py" > /dev/null; then targets+=("$dir"); fi
  done
fi
failed=0
# Testy programów równolegle (pytest-xdist): każdy plik testów w jednym procesie roboczym, bo testy w pliku dzielą stan.
parallel=()
if python3 -c "import xdist" 2>/dev/null; then parallel=(-n auto --dist loadfile); fi
for target in "${targets[@]}"; do
  summary="$(python3 -m pytest -q -p no:cacheprovider "${parallel[@]}" "$target/tests" 2>&1 | tail -n 1)"
  printf '%-10s %s\n' "$target" "$summary"
  case "$summary" in *failed*|*error*|*"no tests ran"*) failed=1 ;; esac
done
if ! python3 build/naming_check.py > /dev/null; then
  echo "naming    NIEPOWODZENIE (python3 build/naming_check.py)"
  failed=1
else
  echo "naming    $(python3 build/naming_check.py 2>&1 | tail -1)"
fi
listing="$(printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | timeout 60 python3 build/danaco_mcp.py 2>&1)"
count="$(printf '%s\n' "$listing" | python3 -c '
import json, sys
for line in sys.stdin:
    try:
        message = json.loads(line)
    except ValueError:
        continue
    if message.get("id") == 2:
        print(len(message["result"]["tools"]))
')"
if [ -n "$count" ] && [ "$count" -gt 0 ]; then
  echo "server    tools/list: $count narzędzi"
else
  echo "server    NIEPOWODZENIE startu serwera Danaco"
  printf '%s\n' "$listing" | tail -5
  failed=1
fi
exit "$failed"
