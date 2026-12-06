<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           CHANGELOG.md -->
<!-- Responsibility:   Records notable changes of Danaco Code MCP. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          0.1.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->

# Historia zmian

Format według [Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/), wersjonowanie według
[Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html). Wpisy w sekcjach `Added`, `Changed`,
`Deprecated`, `Removed`, `Fixed`, `Security`; wydanie otrzymuje sekcję `## [wersja] - RRRR-MM-DD`.

## [Unreleased]

### Added

- Dokumenty repozytorium według standardu projektów Danaco (profil `usluga`): `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`, `NOTICE`,
  zasady pracy w `docs/conventions/`, szablony zgłoszeń i pull requestów.
- Kontrola standardu projektu (`tools/standard`, wersja 1.1.1), weryfikacja lokalna (`tools/verify`), haki `pre-commit` i `pre-push` oraz test układu repozytorium.
- Wtyczka `tests/support/isolated_environment.py`: stan domyślny serwera w testach leży w prywatnym katalogu testu.
- Ochrona przed zapisami rozmów: wzorce w `.gitignore`, kontrola `tools/ci/check-no-transcripts.sh` w haku `pre-commit` i test `tests/repository/test-no-transcripts.sh`.
- Hak `pre-push` skanuje gitleaksem nową gałąź od `origin/main` (nie całą historię) i uruchamia pełną kontrolę standardu; testy programów uruchamia `tools/gate.sh` przed zgłoszeniem zmiany do scalenia.
- Kopia dowiązania instalacji w kopii wdrożenia: `--rollback` przywraca także wydanie, na które wskazywało dowiązanie.
- Program Agents: cała logika agentów w tle w pakiecie `services/agents/src/danaco_agents` (uruchomienie, wiadomości, zatrzymanie, zdarzenia
  dla agenta głównego, proces w tle, rejestr, obserwator, widoki), polecenia `services/agents/bin/danaco-agents` i `danaco-agents-registry`
  oraz moduł zgodności hooka `deploy/compat/agents/background_agents.py`. Testy cyklu życia agenta, procesu w tle, widoków i ustawień.

### Changed

- Program Agents nie ładuje już serwera `danaco-agents-mcp.py` z katalogu programów serwera; zmienne konta agentów mają nazwy
  `DANACO_CODE_MCP_AGENTS_<PARAMETR>` (91 zmiennych w rejestrze i w `.env.example`, tabela nazw dawnych i nowych w `services/agents/README.md`),
  bez okresu przejściowego. Filtr narzędzi agenta głównego korzysta z przełączników obszaru `DANACO_CODE_MCP_AGENTS_TOOLS_FILTER_ENABLED`
  i `DANACO_CODE_MCP_AGENTS_TOOLS_ALLOWED`. Sekcja `agents` pulpitu sesji czyta `danaco_agents.registry`.
- Narzędzia `Write`, `Edit` i `NotebookEdit` zapisują dokładnie podaną treść: nie wstawiają nagłówka producenta, nie zastępują dawnego
  oznaczenia agenta ani pary `Copyright` + `SPDX-License-Identifier: Apache-2.0` z projektu Danaco Nurt. Nagłówek obsługuje program kontroli
  repozytorium: brak zgłasza kontrola standardu projektu (`headers.required`), a wstawia na żądanie `tools/standard/add-headers.py --write`
  albo `tools/danaco-header --apply`.
- Polecenie `tools/danaco-header` korzysta z samodzielnego modułu `tools/header/producer_header.py` (biblioteka standardowa) zamiast kodu
  programu Files; testy polecenia leżą w `tests/header/` i wchodzą do `tools/gate.sh`.

- Standard projektu 1.3.0 (`tools/standard` w repozytorium i we wzorcu `services/git`): wykaz `polish-members.txt` jest oznaczony jako wykaz zakazanych członów, a docstring `git_environment` nie używa zakazanego określenia. Wartości profili (`aplikacja`, `usluga`, `wieloskladnikowy`, `biblioteka`, `konfiguracja`, `archiwum`) są nazwami ustalonymi przez Danaco Official jako dane i zostają bez zmian; ostrzeżenie `interface-name-polish` jest rozwiązane znacznikiem `nazwy-ok`.

- Zmienne środowiska serwera mają jedną nazwę `DANACO_CODE_MCP_<OBSZAR>_<PARAMETR>` (dawniej `DANACO_TOOLS_*`, `DANACO_CODE_CLI_*`, `DANACO_MAIN_AGENT_*`, `DANACO_REMOTE_*`, `DCC_*` i nazwy pojedyncze); dawne przedrostki i aliasy nie są rozpoznawane. Zmiana wymaga zmian na serwerze: patrz opis PR.
- Moduł `danaco_core.config` jest jedynym czytelnikiem środowiska procesu i trzyma rejestr zmiennych (rodzaj, wartość domyślna, wartości dopuszczalne, opis) wraz z walidacją; `.env.example` jest generowany z rejestru.

- Układ repozytorium: programy w `services/<program>/` (kod w `src/danaco_<program>/`, testy w `tests/`), rdzeń w `packages/core/`,
  punkt wejścia serwera w `services/server/src/mcp_server.py`, dokumentacja w `docs/architecture/` i `docs/runbooks/`,
  pliki usługi zdalnej w `deploy/remote/`, bramka w `tools/gate.sh`. Wydanie instalowane na hoście ma układ repozytorium;
  wrapper `danaco-code-mcp.py` wskazuje nowy punkt wejścia.
- Manifest każdego programu ma nazwę `program.md` (dawniej `PROGRAM.md`); ścieżki starego położenia katalogu projektu zastąpione ścieżkami z `repository/`.
- Testy: `test_log_refs_rendered` i test odczytu wskazówki narzędzia nie zależą od konfiguracji środowiska uruchamiającego; test gniazda UNIX używa krótkiej ścieżki.

### Removed

- Katalogi `build/` i `scripts/` (pliki przeniesione do `services/server/src/` i `tools/`).

### Fixed

- Filtr środowiska serwera MCP przepuszcza zmienne platformy potrzebne programowi Agents (`DANACO_SUBAGENT`, `DANACO_SUBAGENT_DEPTH`,
  `DANACO_MODEL_ACCOUNT`, `DANACO_WORK_STATE`, `CLAUDE_PLUGIN_DATA`, `DANACO_ACCOUNTS_CONFIG`); dotąd filtr usuwał też wszystkie zmienne konta
  agentów `DANACO_CODE_CLI_*`, więc uruchamianie agentów było wyłączone niezależnie od pliku konta.
- Powiadomienia i wybudzenia agenta głównego odsyłają do narzędzi `AgentResult` i `AgentSend` zamiast dawnych nazw `danaco_agent_*`.
- Test `tests/integration/test_environment_access.py` przechodzi na `main`: korpus przypadków weryfikacji (`corpus/`) nie jest parsowany jako kod serwera,
  a 23 zmienne `DANACO_CODE_MCP_VERIFY_*` są opisane w wykazie biblioteki weryfikacji (`danaco_verify.settings.DESCRIPTION`, także w `--list-areas`).
- Biblioteka weryfikacji czyta środowisko wyłącznie w `danaco_verify/settings.py` (`read`, `child_environment`, `override`); rejestr serwera uznaje
  przedrostek `DANACO_CODE_MCP_VERIFY_` za należący do biblioteki, tak jak `DANACO_CODE_MCP_REMOTE_`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
