# Raport gotowości serwerów MCP Danaco

| | |
|---|---|
| **Data** | 2026-11-06 |
| **Wykonawca** | Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official |
| **Zlecenie** | sesja 6fc95fa1-8cb7-4cfa-ad5b-443d23f90686, wiadomość 1 |
| **Zakres** | 10 serwerów z `/danaco-nexus/danaco-programs/agents/danaco-mcp/servers.tsv`, 84 narzędzia |
| **Tryb** | wyłącznie odczyt repozytoriów; jedyny zapis: ten plik (oraz pliki pomocnicze w `$TMPDIR`) |
| **Stan kodu** | gałąź `feat/session-visibility`, HEAD `c6985fa7` (2026-11-06 16:22 UTC), zawarty także w `main` |

## 1. Werdykt ogólny

**Całość NIE jest dopięta.** Kod serwerów jest kompletny funkcjonalnie i przechodzi zestaw testów w części niezależnej od repozytorium konfiguracji. Nie jest jednak spełnione wymaganie wynikowe „stały live-podgląd w oknie klienta”, a tablica zadań i raport nie trafiają do katalogu sesji (`$DANACO_SESSION`). Dodatkowo widok tej sesji na repozytorium konfiguracji jest uszkodzony (brak plików śledzonych w git), co wyłącza część testów i warstwę ochrony `secrets_guard`.

## 2. Wyniki testów

Polecenie: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider tests` (z `--continue-on-collection-errors`, bo bez tej opcji uruchomienie przerywa się już na zbieraniu `tests/test_agents.py`).

**Wynik: 1876 passed, 9 failed, 2 skipped, 13 errors, 1339 subtests passed (209 s).**

Wszystkie czerwone przypadki mają jedną przyczynę: w katalogu `/danaco-nexus/danaco-config` brakuje plików, które `git` śledzi (1365 wpisów ` D`, 7 ` M`; m.in. cały `danaco-server-config/guards/` — katalog pusty, `danaco-code-cli-config/variables/code-cli-variables.json`, `danaco-users-config/danaco-official/*`). Symlink `hooks/work-mode/scripts/secrets_guard.py` wskazuje na nieistniejący `guards/secrets_guard.py`.

| Obszar | Przypadki | Przyczyna |
|---|---|---|
| `test_agents.py` (agenci w tle) | ERROR zbierania (cały plik, w tym `McpServerTests`) | `ModuleNotFoundError: secrets_guard` |
| `test_readme_contract.py` | 12 ERROR (`servers_listed`, `tool_names_match_tools_list`, `parameter_lists…`, `vm_server_regions…` i inne) | brak `code-cli-variables.json` |
| `test_markings.py` | 1 FAILED + 4 SUBFAILED (`config_guard.py`, `disk_guard.py`, `guard.py`, `secrets_guard.py`) | brak plików guardów |
| `test_mcp_guard.py` | `test_guard_source_is_secrets_guard` FAILED; 2 SUBFAILED w `test_every_removed_deny_rule_is_denied_by_mcp_guard` (`Read(//etc/danaco/secrets/**)`, `Read(**/.credentials.json)`: `PolicyDenied not raised`) | `mcp_guard` działa w trybie `fallback` |
| `test_status_tool.py` | `test_overdue_tasks_are_counted` FAILED | ostrzeżenie `guard_source=fallback` w pulpicie |

Wnioski:
- Testy serwerów programs, files, shell, web, tasks i vm (`test_files_*`, `test_shell_*`, `test_web_*`, `test_tasks_*`, `test_vm_server`, `test_programs_*`, `test_resources`, `test_progress_notifications`, `test_report*`) są zielone.
- Serwer agents jest niezweryfikowany testem w tym środowisku (plik nie został zebrany).
- Kontrakt README względem `tools/list` (sekcja „Weryfikacja i kryteria odbioru” README) nie został sprawdzony. Liczba 84 narzędzi potwierdzona niezależnie z `git show HEAD:danaco-users-config/danaco-official/tools.json`: 84 nazwy `mcp__…` (agents 5, files 7, programs 21, shell 2, tasks 6, web 1, vm-windows 9, vm-android 13, vm-linux 7, vm-design-studio 13) — zgodnie z README.
- Skutek bezpieczeństwa: przy `guard_source=fallback` dwie reguły ochrony ścieżek (sekrety `/etc/danaco/secrets/**` i `.credentials.json`) nie są egzekwowane przez `mcp_guard`.
- Brak testów rozwiązywania `DANACO_SESSION`: `ensure_session_directory`, `resolve_session_dir`, `ensure_session_env` mają 0 odwołań w `tests/`.

## 3. Wdrożenie i stan żywy

- **Rejestracja:** 10 serwerów w `servers.tsv` zgodnych z README; `tools.json` konta danaco-official (HEAD repozytorium konfiguracji, commit `4af4847b`) zawiera 84 narzędzia. Rejestracja zgodna.
- **Repozytorium `danaco-programs`:** `git status` dla `agents/danaco-mcp` jest czysty (0 zmian, w tym nieśledzonych). W repozytorium są niezwiązane modyfikacje katalogu `catalog/` (16 plików, skille i rejestry) — poza zakresem. Gałąź `feat/session-visibility` nie ma ustawionej gałęzi nadrzędnej (brak upstream).
- **Repozytorium konfiguracji:** rozjazd robocze drzewo ↔ git (opis w sekcji „Wyniki testów”). Nie ustalono, czy to stan trwały, czy chwilowy (katalog `guards/` ma znacznik czasu 2026-11-06 18:12); wymaga sprawdzenia przez Danaco Official. Bez `launch.json` w drzewie roboczym nie dało się potwierdzić, jakie zmienne (`DANACO_TOOLS_CORE_RESULTS_DIR`, `DANACO_SESSION`) launcher przekazuje serwerom.
- **Sesje żywe:** serwery działają w sesjach (dzienniki `activity.jsonl`, `structured.jsonl`, `session.json` powstają dla sesji zlecającej). Działające procesy nie mają jednak poprawki z `c6985fa7` (patrz sekcja „DANACO_SESSION i widoczność tablicy/raportu”), co wskazuje na konieczność restartu serwerów.
- **Wersje i zależności:** `/danaco-nexus/danaco-programs/bin/danaco-vm` (backend VM) istnieje; `catalog/vms.json` istnieje.
- **Znaczniki TODO/FIXME/placeholder w kodzie produkcyjnym:** brak (jedyne trafienia to fałszywe: komentarz w `mcp_core.py` i dane testowe `XXXX`).

## 4. Nadzór w oknie klienta (desktop winx64)

Stan istniejący (potwierdzony w kodzie i testach):
- zasoby MCP: `danaco://tasks`, `danaco://task/{id}`, `danaco://session/tasks`, `danaco://session/report(.md)`, `danaco://session/status`, `danaco://session/files/…`, `danaco://overflow/…`, `danaco://agents`, `danaco://agent/{n}/status|result`, `danaco://programs/catalog|skill/{nazwa}|vms`, zasoby zadań w tle powłoki (`job_uri`); subskrypcje i `notifications/resources/updated` (zadania, agenci, zadania w tle);
- powiadomienia postępu `notifications/progress` w `programs_run`, `agents`, `shell`, `files` (search/read), `web`; pasek `progress` zadań w `tasks.md`;
- `session.json` (pulpit) odświeżany po zmianach zadań, agentów i zadań w tle; `activity.md`/`activity.jsonl`; odnośniki `resource_link`; tryb verbose z nagłówkiem `@ narzędzie czas etag`;
- natywny mirror zadań Code CLI (`NativeMirror` w `tasks_store.py`) — działa tylko, gdy ustawione są `CLAUDE_CODE_SESSION_ID` i `CLAUDE_CONFIG_DIR`/`…NATIVE_DIR`.

**Braki względem „stałego live-podglądu” (traktowane jako niedokończenie):**

| Nazwa braku | Brak | Dowód |
|---|---|---|
| Podgląd zmian z diffem | **Brak podglądu zmian w stylu grep/git z diffem każdej zmiany.** `danaco_grep` i `danaco_glob` nie dają diffu; diff istnieje tylko jako opcja pola `diff` w `danaco_edit`/`danaco_write` (domyślnie `stat`, `unified` tylko jawnie lub w `dry_run`) i `diff_since` w `danaco_read`. Nie ma strumienia/zasobu „zmiany sesji” (lista zmienionych plików z diffem, wynik `git diff`/`git status` repozytorium roboczego) ani powiadomienia o zmianie. | `files_write_tools.py:703-707`, `files_read_tools.py:1199`; brak providera zasobów w `files_*` |
| Skreślanie punktów planu | **Plan/zadania nie pokazują wykonanych punktów skreślonych.** Tablica `tasks.md` oznacza wykonane polem wyboru `[x]` i sekcją „Zrobione”; nie ma skreślenia (`~~…~~`). | `tasks_views.py:496-497` |
| Powiązanie planu z procesami | **Plan nie łączy zadań z procesami.** Wiersze tablicy nie zawierają powiązanych zadań w tle powłoki ani agentów (stan procesów jest osobno w `session.json` i zasobach `job`/`agent`); brak automatycznego domykania punktu po zakończeniu procesu. | `tasks_views.py:496-` (brak odwołań do `shell_jobs`/`agent_registry`) |
| Postęp serwerów VM | **Serwery VM (42 narzędzia) nie mają postępu ani zasobów.** `danaco-vm-mcp.py`: 0 wywołań `progress`, 0 odwołań do `mcp_resources`; `start`, `exec`, `upload`, `get` długotrwałe bez żywego podglądu w kliencie (zrzut ekranu tylko jako wynik jednorazowy). | grep w `danaco-vm-mcp.py` |
| Powiadomienia postępu serwera zadań | **Serwer tasks nie wysyła powiadomień postępu** (`notifications/progress`) dla `danaco_report`; zmiany widoczne wyłącznie przez subskrypcję zasobów (zależną od obsługi subskrypcji po stronie klienta). | brak `mcp_notify` w `danaco-tasks-mcp.py` |
| Dowód działania w kliencie | **Brak dowodu działania w kliencie desktop winx64.** Testy sprawdzają protokół, nie to, co faktycznie wyświetla aplikacja; README wskazuje klienta jako czytelnika `session.json`, `preview.json` i katalogu wyników, lecz nie ma testu ani dowodu odczytu po stronie klienta. | testy: tylko JSON-RPC |

## 5. DANACO_SESSION i widoczność tablicy/raportu

Stan: poprawka `c6985fa7` („odtwarzanie DANACO_SESSION z identyfikatora sesji”) jest **niekompletna i niewystarczająca**.

1. **Tablica i raport nie trafiają do katalogu sesji.** `results_output.session_dir()` zależy wyłącznie od `DANACO_TOOLS_CORE_RESULTS_DIR` albo `$TMPDIR/danaco-tools/activity/<id sesji>` i nie używa `DANACO_SESSION`. Efekt potwierdzony na dysku: `tasks.md`, `activity.md`, `session.json`, `structured.jsonl` leżą w `/danaco-nexus/danaco-cache/accounts/danaco-official/tmp/danaco-tools/activity/<UUID>/` (5 plików `tasks.md`, 59 katalogów), a w żadnym katalogu `sessions/danaco-nexus-server/<data-id8>/` nie ma `tasks.md` ani raportu. Magazyn zadań także leży w `$TMPDIR/danaco-tools/tasks/<UUID>.json`, nie w `$DANACO_SESSION/tasks` (w `sessions/` brak jakiegokolwiek `tasks/*.json`). Zmienna `DANACO_SESSION` (jeśli ustawiona) wpływa tylko na `tasks_dir()`.
2. **Dwa równoległe resolvery.** `mcp_environment.resolve_session_dir()` (wywoływany z `restart_with_allowed_environment`) i `ensure_session_directory()` (z `Server.serve`) realizują to samo, różnią się źródłem identyfikatora (`CLAUDE_CODE_SESSION_ID` vs `code_cli_session_id`) i bazami katalogów; brak jednej implementacji i brak testów.
3. **Podagenci nie są rozpoznawani.** Katalog podagenta ma układ `sessions/<serwer>/<data>-<id8 sesji głównej>/subagents/<data>-<id8>` (4 poziomy), a glob sięga 3 poziomów. Próba na sesji tego agenta (`fabed947…`): oba resolvery zwracają `''`. Dla sesji głównej (`6fc95fa1…`) oba zwracają poprawny katalog `…/2026-11-06-6fc95fa1`.
4. **Procesy już uruchomione** nie mają poprawki (widać to po magazynie zadań w `$TMPDIR`); wymagany restart serwerów/sesji.
5. **Zaśmiecanie katalogów sesji testami:** w `sessions/…/.danaco-tools/activity/{sess-test,sess-files,test-session}/` (trzy sesje) leżą artefakty testów, co świadczy o uruchamianiu testów z `TMPDIR` ustawionym na katalog sesji.

## 6. Werdykty per program

| Serwer | Narzędzia | Werdykt | Braki |
|---|---|---|---|
| `danaco-programs-mcp` | 5 + 16 kategorii | **Gotowe produkcyjnie** (kod i testy zielone) z zastrzeżeniem środowiska | brak powiadomień/zasobów w VM-ach nie dotyczy; w tym serwerze: zależność od odtworzenia `DANACO_SESSION` (sekcja „DANACO_SESSION i widoczność tablicy/raportu”); test kontraktu README niewykonalny w tym środowisku |
| `danaco-agents-mcp` | 5 | **Braki** | `test_agents.py` nie daje się zebrać (brak `secrets_guard`) — serwer bez zielonego dowodu; podgląd agentów jest (zasoby, obserwator), ale bez dowodu po stronie klienta (brak: dowód działania w kliencie) |
| `danaco-files-mcp` | 7 | **Braki (podgląd)** | podgląd zmian z diffem: brak podglądu grep/git z diffem każdej zmiany i strumienia zmian; ochrona `mcp_guard` w trybie `fallback` (2 reguły niewykonywane) |
| `danaco-shell-mcp` | 2 | **Gotowe produkcyjnie** funkcjonalnie | powiązanie planu z procesami (brak powiązania z planem); `DANACO_SESSION` w poleceniach zależy od resolvera (sekcja „DANACO_SESSION i widoczność tablicy/raportu”, punkt o podagentach, dla podagentów) |
| `danaco-web-mcp` | 1 | **Gotowe produkcyjnie** | brak braków stwierdzonych w kodzie i testach |
| `danaco-tasks-mcp` | 6 | **Braki** | skreślanie punktów planu (brak skreślania), powiązanie planu z procesami (brak procesów w planie), powiadomienia postępu serwera zadań, sekcja „DANACO_SESSION i widoczność tablicy/raportu”, punkt o tablicy i raporcie (tablica/raport/magazyn poza katalogiem sesji), `test_status_tool` czerwony przez `fallback` |
| `danaco-vm-windows` | 9 | **Braki (podgląd)** | postęp serwerów VM: brak postępu i zasobów |
| `danaco-vm-android` | 13 | **Braki (podgląd)** | postęp serwerów VM |
| `danaco-vm-linux` | 7 | **Braki (podgląd)** | postęp serwerów VM |
| `danaco-vm-design-studio` | 13 | **Braki (podgląd)** | postęp serwerów VM |

Uwaga: werdykt „gotowe produkcyjnie” dla programs, shell i web dotyczy funkcji i testów; wymaganie wynikowe podglądu w kliencie jest wspólne i nie jest spełnione dla całości (sekcje „Nadzór w oknie klienta (desktop winx64)” i „DANACO_SESSION i widoczność tablicy/raportu”).

## 7. Zaległości z priorytetem

| Priorytet | Zaległość |
|---|---|
| **pierwszy** | Przywrócić repozytorium konfiguracji (`/danaco-nexus/danaco-config`): pliki guardów, `variables/code-cli-variables.json`, `danaco-users-config/*`, ustalić przyczynę 1365 brakujących plików; do tego czasu `mcp_guard` działa w `fallback`, a 22 przypadki testowe są czerwone |
| **pierwszy** | Skierować `tasks.md`, raport, magazyn zadań, `activity.*` i `session.json` do `$DANACO_SESSION` (np. `results_dir()` z `DANACO_SESSION` jako domyślnym), tak aby tablica i raport były widoczne w katalogu sesji |
| **pierwszy** | Naprawić resolver: obsługa układu podagentów (`…/subagents/…-id8`), jedna implementacja zamiast dwóch, testy jednostkowe; zrestartować działające serwery |
| **drugi** | Dodać podgląd zmian z diffem: zasób/strumień „zmiany sesji” (pliki zmienione przez `danaco_write`/`edit`/powłokę, `git diff` repozytorium roboczego) z `notifications/resources/updated`; diff domyślnie w wynikach grep/edycji tam, gdzie klient ma go pokazywać |
| **drugi** | Żywy plan: skreślanie wykonanych punktów w `tasks.md`/zasobie, powiązanie punktu z procesem (zadanie w tle, agent), automatyczne domykanie po zakończeniu procesu |
| **drugi** | Dowód działania w kliencie desktop winx64 (odczyt zasobów i subskrypcji, widoczność `tasks.md` i raportu) |
| **trzeci** | Postęp i zasoby dla serwerów VM (`start`, `exec`, `upload`, `get`, `screenshot`) |
| **trzeci** | Powiadomienia postępu dla `danaco_report`; ustawienie upstream gałęzi `feat/session-visibility`; sprzątanie artefaktów testów w katalogach sesji; ponowne uruchomienie pełnego zestawu testów po przywróceniu konfiguracji (oczekiwany wynik: 0 failed, 0 errors) |

## 8. Ścieżka i streszczenie

Ścieżka raportu: `/danaco-nexus/danaco-cache/accounts/danaco-official/mcp-weryfikacja/raport-gotowosci.md`

1. Werdykt ogólny: całość nie jest dopięta; kod 10 serwerów (84 narzędzia, zgodnie z `tools.json`) jest kompletny, bez TODO/FIXME, ale brakuje wymaganego live-podglądu.
2. Testy: 1876 passed, 9 failed, 2 skipped, 13 errors; wszystkie czerwone przypadki wynikają z braku 1365 plików w `/danaco-nexus/danaco-config` (puste `guards/`, brak `code-cli-variables.json`), przez co `mcp_guard` działa w trybie `fallback` i nie egzekwuje dwóch reguł ochrony sekretów.
3. Podgląd w kliencie: są zasoby `danaco://`, subskrypcje i postęp dla większości serwerów, ale brak diffu zmian w stylu grep/git, skreślania wykonanych punktów, powiązania planu z procesami oraz postępu/zasobów w serwerach VM.
4. `DANACO_SESSION`: poprawka `c6985fa7` rozpoznaje tylko sesję główną (nie podagentów), nie ma testów, a tablica `tasks.md`, raport i magazyn zadań lądują w `$TMPDIR/danaco-tools/…`, nie w katalogu sesji.
5. Priorytety: pierwszy — przywrócić repozytorium konfiguracji, przekierować tablicę/raport do katalogu sesji i naprawić resolver (z restartem serwerów); drugi — podgląd zmian z diffem i żywy plan z procesami; trzeci — VM, postęp raportu, porządki.
