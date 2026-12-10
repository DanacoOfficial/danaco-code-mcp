<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           packages/core/README.md -->
<!-- Responsibility:   Documents the shared core package danaco_core (core v1): modules, public API, dependencies and tests. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.1.0 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Rdzeń danaco_core (core v1)

Pakiet `danaco_core` w katalogu `packages/core/src/danaco_core` zawiera moduły wspólne dla wszystkich programów serwera MCP `Danaco`:
protokół MCP, kontrolę ścieżek i maskowanie poświadczeń, konfigurację, zasoby, powiadomienia, dziennik aktywności, pamięć podręczną,
rejestr programów i reguły nazw narzędzi. Rdzeń nie importuje modułów programów.

## Wersja i publiczne API

Stała `CORE_VERSION` ma wartość `"1"`. Publiczne nazwy rdzenia wymienia słownik `danaco_core.API_V1` (moduł i krotka nazw):

- `API_V0` — wykaz bazowy modułów `mcp_core`, `mcp_guard`, `mcp_environment`, `mcp_resources`, `mcp_notify`, `activity`, `cache`,
  `results_output` i `session_summary`;
- `API_V1_EXTRA` — nazwy dopisane do modułów wykazu bazowego bez zmiany ich zachowania;
- moduły `naming`, `registry`, `assignment`, `preview` i `mcp_detach`.

Programy importują wyłącznie nazwy z `API_V1`. Test `packages/core/tests/test_public_api.py` sprawdza, że każda nazwa istnieje, że import
rdzenia nie ładuje modułów programów i że moduły rdzenia importują się przez pakiet (`from danaco_core import <moduł>`). Dopisanie nazwy
rozszerza `API_V1_EXTRA`; usunięcie nazwy albo zmiana jej znaczenia wymaga nowej wartości `CORE_VERSION` i aktualizacji tego dokumentu.

## Moduły

| Moduł | Zakres |
|---|---|
| `config` | jedyny odczyt i zapis środowiska procesu; rejestr `VARIABLES` zmiennych `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` (rodzaj, wartość domyślna, wartości dopuszczalne, opis), zmienne platformy `EXTERNAL`, walidacja `validate` |
| `agent_variables` | wpisy rejestru dla obszaru `AGENTS`, dołączane do `config.VARIABLES` |
| `mcp_core` | protokół JSON-RPC i MCP na stdio: klasa `Server` (wątek na wywołanie, zamknięcie serwera); udostępnia nazwy modułów `mcp_settings`, `mcp_arguments`, `mcp_overflow`, `mcp_render`, `mcp_tool_types`, `mcp_call_state` i `mcp_tool_calls` |
| `mcp_settings` | stałe rdzenia, oznaczenia modelu, błędy `ToolError` i `ArgumentError`, hierarchia ustawień `setting`, przełączniki obszarów |
| `mcp_arguments` | schemat wejścia narzędzia (`schema`) i walidacja argumentów (`text_argument`, `number_argument`, `integer_argument`, `boolean_argument`, `choice_argument`) |
| `mcp_overflow` | przelew długiego wyniku do pliku (`deliver`, `store_overflow`, `finalize_text`) i bloki `resource_link` wyniku |
| `mcp_render` | czyszczenie tekstu (`scrub`, `sanitize`), render wyniku (`render_text`, `render_pairs`, `render_rows`, `render_json`) i kontrola formy (`lint_text`) |
| `mcp_tool_types` | `ToolResult`, `Context`, `ToolSpec`, macierz pól wspólnych, kontrola schematu wyniku, wybór pól `fields` |
| `mcp_call_state` | stan wywołania narzędzia, mapowanie wyjątków na błędy zwarte, maskowanie wyniku, tekst końcowy, zdarzenie dziennika i odpowiedź MCP |
| `mcp_tool_calls` | klasa bazowa `ToolCalls` klasy `Server`: wywołanie narzędzia krotkowego i `ToolSpec`, odpowiedź „bez zmian”, zapis `save_to`, pole `meta` |
| `mcp_guard` | polityka ścieżek (`check_path`, `PolicyDenied`), maskowanie poświadczeń w wynikach, dziennik bezpieczeństwa |
| `mcp_environment` | filtr środowiska procesu serwera i poleceń, układ katalogów platformy (`platform_directory`, `config_root`, `programs_root`), odtworzenie katalogu `DANACO_SESSION` |
| `mcp_resources` | zasoby MCP (`resources/list`, `resources/read`, subskrypcje i powiadomienia o zmianach) |
| `mcp_notify` | powiadomienia `notifications/progress` i `notifications/message`, anulowanie wywołań |
| `mcp_detach` | przeniesienie długiego wywołania narzędzia w tło i odbiór jego wyniku |
| `activity` | dziennik aktywności sesji (`activity.jsonl`, `activity.md`, `structured.jsonl`) |
| `activity_digest` | szablony opisów zdarzeń dziennika (`DIGESTS`, `digest_for`) i formatowanie liczebników, czasu oraz celów |
| `cache` | `ContentCache` (pamięć i dysk, LRU), `SnapshotStore` (migawki dla kursorów), etag |
| `results_output` | zapis wyniku narzędzia do pliku (`save_to`) z podglądem |
| `session_summary` | pulpit sesji `session.json`; stan programów czyta leniwie z modułów wskazanych w `ProgramInfo.readers` |
| `registry` | `ProgramInfo`, rejestr programów, `AggregateServer` (jeden serwer `Danaco`, kierowanie `tools/call` do serwera programu) |
| `naming` | reguły nazw narzędzi: rodziny pojęciowe, lista nazw pojedynczych `BARE`, kontrola kolizji (`check`, `require`) |
| `assignment` | przydział programów, kategorii i maszyn profilu, wspólny dla programów `programs` i `vm` |
| `preview` | kanał podglądu operatora: zdarzenia w `$DANACO_SESSION/preview`, diffy, zasób `danaco://session/preview` |
| `groups`, `group_entries` | pozycje startowe serwera: grupy narzędzi udostępniane na żądanie |

## Ustawienia

Funkcja `mcp_core.setting(area, param, call_value, default, kind, choices)` zwraca pierwszą ustaloną wartość w kolejności: pole wywołania
narzędzia, zmienna `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>`, zmienna `DANACO_CODE_MCP_CORE_<PARAMETR>`, wartość `default`. Zmienne czyta moduł
`config`; dawne przedrostki (`DANACO_TOOLS_`, `DANACO_CODE_CLI_`, `DCC_`) nie są rozpoznawane. Wykaz wszystkich zmiennych z rodzajem
i wartością domyślną zawiera plik `.env.example`, generowany poleceniem `python3 tools/generate-files.py`.

## Katalogi platformy

Funkcja `mcp_environment.platform_directory(*części, host=None)` zwraca ścieżkę `/<host>/<część>/...`, gdzie `<host>` to nazwa hosta
przed pierwszą kropką. Korzeń konfiguracji (`config_root`) wskazuje zmienna `DANACO_CODE_MCP_CONFIG_ROOT`, a bez niej
`/<host>/danaco-config`. Katalog instalacji programów (`programs_root`, podkatalogi `bin`, `catalog`, `agents`) wskazuje zmienna
`DANACO_CODE_MCP_PROGRAMS_ROOT`, a bez niej `/<host>/danaco-programs`.

## Katalog sesji

Funkcje `resolve_session_dir()` i `ensure_session_env()` zwracają katalog z `DANACO_SESSION`. Gdy zmienna nie wskazuje istniejącego
katalogu, funkcje szukają katalogu `*-<id8>`, gdzie `<id8>` to pierwsze 8 znaków `CLAUDE_CODE_SESSION_ID`, w katalogach `sessions`
z `session_bases()` (obok `CLAUDE_CONFIG_DIR`, w `HOME` i w `/<host>/danaco-users/sessions/<konto>`), także w podkatalogach `subagents`.
Przy kilku trafieniach wybierany jest katalog o najnowszym czasie modyfikacji.

## Pozycje startowe

| Poziom | Chwila | Zawartość |
|---|---|---|
| 1 | `tools/list` po `initialize` | grupy narzędzi programów (`DanacoShell`, `DanacoFiles`, `DanacoGit` i pozostałe), kategorie programów i maszyny wirtualne; opis pozycji ma najwyżej 450 znaków; instrukcje serwera: `groups.INSTRUCTIONS` |
| 2 | `tools/call` pozycji `Danaco*` bez argumentów | wykaz narzędzi grupy z opisami i instrukcje programu, bez schematów; wywołanie z polem `tool` udostępnia jedno narzędzie z pełnym schematem i wysyła `notifications/tools/list_changed` |
| 3 | definicja narzędzia albo `ProgramsDescribe` | pełny schemat parametrów albo karta programu |

Listę płaską, czyli wszystkie narzędzia razem z pozycjami grup, serwer zwraca przy `DANACO_CODE_MCP_CORE_GROUPS=0`, dla klienta
`clientInfo.name == "render"` i dla `initialize` bez `clientInfo`. Narzędzie ukryte pozostaje wywoływalne.

## Zależności

- Moduły rdzenia importują się przez pakiet; cykle importu (`mcp_core` z `activity`, `mcp_notify` i `mcp_resources`) rozwiązują importy
  wewnątrz funkcji.
- Rdzeń ładuje moduły programów wyłącznie leniwie po nazwie i znosi ich brak: `session_summary.READER_MODULES` (stan zadań, zadań
  w tle i agentów) oraz widok Markdown sesji w `mcp_resources`.
- `mcp_guard` ładuje opcjonalnie moduł `secrets_guard` z repozytorium konfiguracji (`config_root()`); bez niego działa polityka
  wbudowana (`status()` zwraca źródło `fallback`).

## Testy

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider packages/core/tests
```

Pliki testów: `test_activity.py`, `test_cache.py`, `test_core_v1.py`, `test_environment.py`, `test_groups.py`, `test_mcp_core.py`,
`test_mcp_core_branches.py`, `test_mcp_detach.py`, `test_mcp_guard.py`, `test_mcp_guard_policy.py`, `test_public_api.py`,
`test_results_output.py`. Testy zależne od modułu `secrets_guard` (`RemovedPermissionRulesTests` i kontrola ścieżek zabronionych
w `GuardTests`) są pomijane, gdy repozytorium konfiguracji jest niedostępne. Testy rdzenia z serwerami programów leżą w katalogach
`services/<program>/tests`; całość uruchamia `tools/gate.sh`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
