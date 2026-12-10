#!/usr/bin/env bash
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           tools/gate.sh
# Responsibility:   Runs the test gate of the monorepo: tests, tool name check, generated file check and server start.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
# Bramka monorepo danaco-code-mcp: testy rdzenia i każdego programu w osobnym procesie pytest (programy mają stan globalny procesu:
# rejestr zasobów, serwery), kontrola nazw narzędzi (taksonomia nazw, sekcja „Gwarancja globalnej unikalności”), zgodność plików
# generowanych (.env.example, indeks programów w README.md) i start serwera Danaco z odpowiedzią tools/list.
# Użycie: tools/gate.sh [katalog ...]; kod wyjścia 0 = bramka zielona. Wynik każdego etapu pochodzi z kodu wyjścia programu, a nie z tekstu raportu.
set -u
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root" || exit 2
export PYTHONDONTWRITEBYTECODE=1
# Wtyczka izolacji stanu (tests/support) i katalog pytest usuwany po przebiegu: bramka nie zostawia plików w katalogu tymczasowym.
export PYTHONPATH="$root/tests/support${PYTHONPATH:+:$PYTHONPATH}"
scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT
# Cel to katalog z podkatalogiem tests (packages/core, services/<program>) albo katalog testów przekrojowych (tests/header, tests/integration).
targets=("$@")
if [ ${#targets[@]} -eq 0 ]; then
  targets=(packages/core)
  for dir in services/*; do
    if compgen -G "$dir/tests/test_*.py" > /dev/null; then targets+=("$dir"); fi
  done
  targets+=(tests/header tests/integration)
fi
failed=0
# Testy programów równolegle (pytest-xdist): każdy plik testów w jednym procesie roboczym, bo testy w pliku dzielą stan.
parallel=()
if python3 -c "import xdist" 2>/dev/null; then parallel=(-n 6 --dist loadfile); fi
for target in "${targets[@]}"; do
  suite="$target/tests"
  if [ -d "$target" ] && compgen -G "$target/test_*.py" > /dev/null; then suite="$target"; fi
  # Wynik celu to kod wyjścia pytest (0 = zielony; 5 = brak testów też jest błędem), a nie tekst ostatniego wiersza raportu.
  report="$(python3 -m pytest -q -p no:cacheprovider -p isolated_environment --basetemp="$scratch/pytest" "${parallel[@]}" "$suite" 2>&1)"
  status=$?
  summary="$(printf '%s\n' "$report" | tail -n 1)"
  if [ "$status" -ne 0 ]; then
    failed=1
    summary="NIEPOWODZENIE (kod pytest $status): $summary"
  fi
  printf '%-22s %s\n' "$target" "$summary"
  printf '%s\n' "$report" | grep -E '^(FAILED|ERROR) ' | sed 's/^/  /'
done
if naming="$(python3 services/server/src/check_tool_names.py 2>&1)"; then
  echo "naming    $(printf '%s\n' "$naming" | tail -1)"
else
  echo "naming    NIEPOWODZENIE (python3 services/server/src/check_tool_names.py)"
  printf '%s\n' "$naming" | tail -5 | sed 's/^/  /'
  failed=1
fi
if generated="$(python3 tools/generate-files.py --check 2>&1)"; then
  echo "generated $(printf '%s\n' "$generated" | tail -1)"
else
  echo "generated NIEPOWODZENIE (python3 tools/generate-files.py --check)"
  printf '%s\n' "$generated" | tail -5 | sed 's/^/  /'
  failed=1
fi
listing="$(printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' \
  | timeout 60 python3 services/server/src/mcp_server.py 2>&1)"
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

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
