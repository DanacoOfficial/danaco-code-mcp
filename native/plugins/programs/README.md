# Plugin programs — Katalog programów

Wykaz, karty i uruchamianie programów katalogu według dziedzin.

| | |
|---|---|
| **Nazwa** | `programs` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Programs` |
| **Programy** | `programs` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Programs3d` | `programs` | — | — |
| `ProgramsAi` | `programs` | — | — |
| `ProgramsAudio` | `programs` | — | — |
| `ProgramsCatalog` | `programs` | — | — |
| `ProgramsCode` | `programs` | — | — |
| `ProgramsData` | `programs` | — | — |
| `ProgramsDescribe` | `programs` | — | — |
| `ProgramsDevops` | `programs` | — | — |
| `ProgramsDiagnostics` | `programs` | — | — |
| `ProgramsDocuments` | `programs` | — | — |
| `ProgramsGraphics` | `programs` | — | — |
| `ProgramsImages` | `programs` | — | — |
| `ProgramsMobile` | `programs` | — | — |
| `ProgramsOwn` | `programs` | — | — |
| `ProgramsRun` | `programs` | — | — |
| `ProgramsSecurity` | `programs` | — | — |
| `ProgramsTests` | `programs` | — | — |
| `ProgramsVideo` | `programs` | — | — |
| `ProgramsWeb` | `programs` | — | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_ASSIGNMENT` | cały katalog | plik przydziału programów profilu | `programs/README.md` |
| `DANACO_CATALOG` | /danaco-nexus/danaco-programs/catalog; zdalnie $DANACO_SESSION/native/programs/catalog | katalog programów | `programs/README.md` |
| `DANACO_EXCHANGE_DIR` | /danaco-nexus/danaco-cache/system/programs-jobs | katalog wymiany zadań zdalnych (ścieżka serwera wspólna z MCP, uzasadnienie w `PROGRAM.md`) | `programs/README.md` |
| `DANACO_NEXUS_HOST` | danaco-nexus | serwer programów | `programs/README.md` |
| `DANACO_PROGRAMS_MODE` | według nazwy hosta | `local` albo `remote` | `programs/README.md` |
| `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_PROGRAMS` | 16 (WORK_POOL_LIMIT) | limit rdzenia dla puli `programs` (uruchomienia działające i czekające w kolejce) | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_CARD_GATE` | block | kontrola kart: `block`, `warn`, `off` | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_LINE_CHARS` | 90 | długość opisu w wierszu wykazu | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_NEXUS_CATALOG` | /danaco-nexus/danaco-programs/catalog | katalog źródłowy kopii zdalnej | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_LOGIN` | 1 | `0` wyłącza powłokę logowania (`bash -c`) | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_MAX_CPU_S` | 0 | limit Operatora pamięci wirtualnej (MB) i czasu CPU procesu (s) jednego uruchomienia; 0 oznacza brak limitu | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_MAX_MEM_MB` | 0 | limit Operatora pamięci wirtualnej (MB) i czasu CPU procesu (s) jednego uruchomienia; 0 oznacza brak limitu | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_NICE` | 0 | najmniejsze obniżenie priorytetu uruchomień (0–19) | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_RUN_PARALLEL` | 1 | liczba równoległych uruchomień | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_SUBCATEGORIES_FILE` | data/subcategories.json | plik podkategorii | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_SYNC_INTERVAL_S` | 600 | odstęp odświeżeń kopii i ponowienia po błędzie | `programs/README.md` |
| `DANACO_TOOLS_PROGRAMS_SYNC_RETRY_S` | 180 | odstęp odświeżeń kopii i ponowienia po błędzie | `programs/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
