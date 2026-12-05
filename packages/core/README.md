<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           packages/core/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# core — wspólny rdzeń narzędzi MCP Danaco (core v0)

Pakiet `danaco_core` (katalog `core/danaco_core`) zawiera moduły wspólne dla wszystkich programów monorepo. Port z zacommitowanego `HEAD`
repozytorium `danaco-programs` (`agents/danaco-mcp`); zmieniono wyłącznie importy (`from danaco_core import <moduł>`), układ pakietu
oraz obsługę zmiennych środowiska i sesji podagentów (moduł `mcp_environment`). Funkcjonalność pozostałych modułów jest bez zmian.

Kontrakt „core v0” jest zamrożony: wykaz publicznych nazw to `danaco_core.API_V0`, pilnowany testem `core/tests/test_api_v0.py`.
Zmiana wykazu wymaga podniesienia `CORE_VERSION` i aktualizacji tego pliku. Programy importują wyłącznie nazwy z `API_V0`.

## Moduły

| Moduł | Rola |
|---|---|
| `mcp_core` | protokół JSON-RPC/MCP, `Server`, `ToolSpec`, wynik, przelew, ustawienia |
| `mcp_guard` | polityka ścieżek i maskowanie poświadczeń, dziennik bezpieczeństwa |
| `mcp_environment` | lista dozwolona zmiennych, formy zmiennych, resolver `DANACO_SESSION` |
| `mcp_resources` | zasoby MCP (`resources/*`, subskrypcje) |
| `mcp_notify` | powiadomienia postępu i dziennika (`notifications/progress`, `notifications/message`) |
| `activity` | dziennik aktywności sesji (`activity.jsonl`, `activity.md`) |
| `results_output` | zapis wyniku do pliku (`save_to`) |
| `cache` | `ContentCache`, `SnapshotStore` (kursory), etag |
| `session_summary` | pulpit `session.json` (czyta stan programów leniwie, patrz „Zależności”) |

## API core v0

### Rejestracja narzędzi (`mcp_core`)

- `Server(name, version, tools, instructions, **options)` — serwer stdio; `tools` to funkcja zwracająca słownik `nazwa -> ToolSpec`.
  `Server.serve()` uruchamia pętlę stdio (filtr środowiska, odtworzenie `DANACO_SESSION`).
- `ToolSpec(name, handler, title, description, properties, required, annotations, result_properties, ...)` — definicja narzędzia;
  `handler(arguments, context) -> ToolResult | dane`.
- `Context` — kontekst wywołania (sesja, `request_id`, pola wspólne: `verbosity`, `fmt`, `fields`, `budget_tokens`, `unchanged_since`,
  `cursor`, `save_to`).
- `ToolResult(data, text, confirm, markdown, summary, digest, etag, next_cursor, ...)` — wynik; `ToolError`, `ArgumentError` — błędy zwarte.
- Budowa schematów i argumentów: `schema`, `text_argument`, `number_argument`, `integer_argument`, `boolean_argument`, `choice_argument`,
  `check_against_schema`, `select_fields`.
- Ustawienia: `setting(area, param, call_value, default, kind, choices)` — pole wywołania > zmienna obszaru > zmienna `CORE` > domyślna;
  `area_enabled`, `allowed_tools`, `mask_results_enabled`, `result_limit`.
- Render: `render_pairs`, `render_rows`, `render_json`, `render_text`, `lint_text`, `strip_mark`, `stamp_text`, `finalize_text`.

### Bloki wyniku i `resource_link` (`mcp_core`)

- `link_item(path_or_uri, description, mime, name)` — pozycja `resource_link`; `add_call_link(...)` dopisuje ją do bieżącego wywołania,
  `note_link`/`begin_links`/`take_links` zarządzają listą wywołania, `result_link_blocks(core_links, tool_links, failed)` składa bloki
  `content`, `append_result_links` dopisuje je do odpowiedzi.
- Przelew długiego wyniku do pliku: `deliver(text, label, limit, directory_name)`, `store_overflow`.

### Guard (`mcp_guard`)

- `check_path(op, path, cwd=None, tool="") -> str` — ścieżka kanoniczna albo `PolicyDenied`; `op` to na przykład `read`, `write`.
- `filter_paths`, `partition_paths`, `is_protected`, `canonical`, `exclusion_globs`, `protected_entries`.
- `mask(text)`, `mask_result(text) -> (tekst, lista)` — maskowanie poświadczeń; `audit(event)` — dziennik bezpieczeństwa; `status()` — źródło
  polityki (`secrets_guard` z repozytorium konfiguracji albo `fallback`).

### Środowisko (`mcp_environment`)

- Formy zmiennych ustawień, w kolejności pierwszeństwa (wygrywa pierwsza ustawiona, także pusta):
  1. `DANACO_CODE_CLI_<GRUPA>_<PODGRUPA>_<NAZWA>`
  2. `DANACO_<GRUPA>_<PODGRUPA>_<NAZWA>`
  3. alias `DANACO_<NAZWA>` (gdy nazwa ma co najmniej trzy człony; `<NAZWA>` to człony po grupie i podgrupie)
  4. `DCC_<GRUPA>_<PODGRUPA>_<NAZWA>` — forma historyczna, **przejściowa**, wyłącznie zgodność wewnątrz monorepo; do usunięcia na
     etapie zmiennych (usunięcie: stała `LEGACY_PREFIX` i `"DCC_"` w `NAME_PREFIXES`, `SERVER_PREFIXES`, `FAMILY_PREFIXES`).
- `env_names(nazwa)`, `env_get(nazwa, default)`, `env_int(nazwa, default)` przyjmują nazwę w dowolnej formie. Nazwa bez znanego prefiksu
  (na przykład `MAX_MCP_OUTPUT_TOKENS`) jest czytana bez zmian. Wszystkie moduły rdzenia czytają ustawienia wyłącznie przez `env_get`.
- Filtr procesu: `server_environment`, `command_environment`, `restart_with_allowed_environment`, `is_credential_name`
  (człony `TOKEN`, `SECRET`, `PASSWORD`, `AUTH` i tak dalej są blokowane; w rodzinie `*_TOOLS_` liczy się cały człon).
- Sesja: `resolve_session_dir()` i `ensure_session_env()` — gdy `DANACO_SESSION` nie wskazuje istniejącego katalogu, odtwarzają go po
  `id8` (8 znaków `CLAUDE_CODE_SESSION_ID`); `ensure_session_directory()` robi to samo z UUID z `DANACO_CODE_CLI_SESSION_ID`.
  Wspólny wyszukiwacz `find_session_dirs(id8)` przeszukuje katalogi `sessions` (obok `CLAUDE_CONFIG_DIR`, w `HOME`,
  `/<serwer>/danaco-users/sessions/<konto>`) w układach sesji głównych (do trzech poziomów) oraz podagentów: `subagents/*-<id8>`
  na zerowym do trzeciego poziomie i `*/*/subagents/*/subagents/*-<id8>` (podagent podagenta). Przy wielu trafieniach wygrywa najnowszy
  katalog (`mtime`).
- Pozostałe: `server_name`, `config_root` (`DANACO_CODE_MCP_CONFIG_ROOT` albo `/<serwer>/danaco-config`), `temp_dir`, `session_id`,
  `code_cli_session_id`, `core_enabled`.

### Zasoby (`mcp_resources`)

- `Provider(uri, name, description, mime, list_fn, read_fn, subscribable, greedy)`, `register(provider)`, `providers`,
  `list_resources`, `list_templates`, `read`, `subscribe`/`unsubscribe`, `notify_updated(uri)`, `notify_list_changed`,
  `register_core` (zasoby sesji: `session.json`, aktywność, przelewy), `is_session_uri`; błąd: `ResourceError`.

### Powiadomienia postępu (`mcp_notify`)

- `progress(current, total=None, message="")` — `notifications/progress` dla bieżącego wywołania (tylko gdy klient podał `progressToken`;
  odstęp minimalny `MIN_INTERVAL_MS`); `ticker(message_fn, total, step_s)` — menedżer kontekstu cyklicznych powiadomień.
- `log(level, logger, text, detail)` — `notifications/message`; `set_level`, `effective_level`, `channel_enabled`.
- `open_call`/`close_call`/`current`/`attach`/`detach`, `CallContext` — wiązanie powiadomień z wywołaniem (używa `Server`).

### Dziennik aktywności (`activity`)

- `make_event(session, tool, kind, status, target, digest, **options)` i `record(event, force, notify)` — zapis do `activity.jsonl`
  i `activity.md` (`O_APPEND`, numer kolejny, retencja `prune_once`); `record_structured` — `structured.jsonl`.
- `format_row`, `digest_for`, `iter_events`, `activity_level`, `view_enabled`, `should_record`.

### Cache (`cache`)

- `ContentCache(memory_bytes, directory, disk_bytes)` — cache treści (pamięć + dysk, LRU); `SnapshotStore(ttl_s, max_snapshots, directory)` —
  migawki dla kursorów (`CursorExpired`); `etag(content, length)`, `is_unchanged`, `file_validator`, `etag_length`, `cache_dir`.

### Zapis `save_to` (`results_output`)

- `save_text(text, save_to, session, tool="", preview_lines=None, full_preview=False) -> dict` — zapis wyniku do pliku z podglądem;
  `resolve_save_target(save_to, session, tool)`; `save_roots` (dozwolone korzenie, `…_SAVE_TO_ROOTS`), `results_dir`, `session_dir`;
  błąd: `SaveError`. Nadpisanie wymaga `…_SAVE_TO_OVERWRITE=1`.

## Zależności i granice

- Moduły rdzenia importują się wyłącznie przez pakiet (`from danaco_core import ...`); cykle (`mcp_core` oraz `activity`, `mcp_notify` oraz `mcp_core`,
  `mcp_resources`) są rozwiązane importami w funkcjach, jak w źródle.
- Rdzeń nie importuje modułów programów. Dwa miejsca ładują je leniwie po nazwie i znoszą ich brak:
  `session_summary.READER_MODULES` (`danaco_tasks.store`, `danaco_shell.jobs`, `danaco_agents.agent_registry` — funkcje `read_state`, nadpisywane przez `ProgramInfo.readers`) i `mcp_resources` (`danaco_session.status.render_markdown`
  dla widoku Markdown sesji). Układ nazw tych modułów w monorepo zostanie ustalony przy portach programów.
- `mcp_guard` ładuje opcjonalnie `secrets_guard` z repozytorium konfiguracji (`config_root()`); bez niego działa polityka `fallback`.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider core/tests`

Testy wewnętrzne rdzenia: `test_activity`, `test_cache`, `test_mcp_core`, `test_mcp_core_branches`, `test_mcp_guard`, `test_mcp_guard_policy`,
`test_results_output`, `test_environment` (nowy), `test_api_v0` (nowy). Pominięte automatycznie przy braku `secrets_guard`
(zależność od repozytorium konfiguracji): `RemovedPermissionRulesTests` i `test_secrets_guard_paths_denied`.
Testy rdzenia, które uruchamiają serwery programów (`test_logging_notify`, `test_progress_notifications`, `test_resources`,
`test_result_links`, `test_session_summary`, `test_output_masking`, `test_guard_mask_independent`, `test_clean_output`, `test_server`,
`test_tool_contract`, `test_markings`) wracają razem z portami odpowiednich programów.

## core v1 (2026-11-08)

`CORE_VERSION = "1"`, wykaz `API_V1` = `API_V0` + moduły:

| Moduł | Rola |
|---|---|
| `naming` | reguły nazw (taksonomia nazw, sekcja „Reguły nazewnictwa”): `build_name`, `family`, `check`/`require` (kolizje, rodziny, lista bare), `legacy_short` dla macierzy pól wspólnych |
| `registry` | `ProgramInfo`, rejestr programów, `AggregateServer` (jeden serwer `Danaco`, routing `tools/call` do serwera programu) |
| `preview` | kanał podglądu operatora (taksonomia nazw, sekcja „Kryterium nadzoru w oknie klienta”): `emit`, `store_diff`, `latest`, zasób `danaco://session/preview` |
| `assignment` | przydział programów profilu (wspólny dla `programs` i `vm`) |
| `groups` | pozycje startowe serwera: grupy narzędzi ładowane na żądanie (trzy poziomy), opisy pozycji do 450 znaków |

Kontrakt programu: `/danaco-nexus/danaco-projects/danaco-code-cli/danaco-code-mcp/repository/docs/architecture/program-contract-v1.md`.

## Pozycje startowe (moduł `groups`, 2026-11-10)

| Poziom | Chwila | Zawartość |
|---|---|---|
| 1 | `tools/list` po `initialize` | 9 grup narzędzi (`DanacoShell`, `DanacoFiles`, `DanacoGit`, `DanacoLsp`, `DanacoWeb`, `DanacoTasks`, `DanacoSession`, `DanacoCron`, `DanacoAgents`), kategorie `Programs<Kategoria>` (opis skrócony do 450 znaków), 4 maszyny (`DanacoVmWindows`, `DanacoVmAndroid`, `DanacoVmLinux`, `DanacoVmDesignStudio`); instrukcje serwera: `groups.INSTRUCTIONS` |
| 2 | `tools/call` pozycji `Danaco*` bez argumentów | wynik: narzędzia grupy z opisami do 450 znaków i instrukcje programu, bez udostępniania schematów; wywołanie z polem `tool` udostępnia tylko to narzędzie (`notifications/tools/list_changed`, pełny schemat jednego narzędzia) |
| 3 | definicja narzędzia albo `ProgramsDescribe` | pełny schemat parametrów; karta programu z informacją o obowiązkowym skillu |

Lista płaska (wszystkie narzędzia razem z pozycjami grup): `DANACO_CODE_MCP_CORE_GROUPS=0`, klient `clientInfo.name == "render"` albo
`initialize` bez `clientInfo` (kontrola nazw, program wdrożenia). Narzędzie ukryte pozostaje wywoływalne (serwer nie odrzuca wywołania).
Narzędzia programów spoza grup są widoczne od startu. Testy: `core/tests/test_groups.py`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
