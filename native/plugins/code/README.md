# Plugin code — Analiza i przekształcenia kodu

Analiza i przekształcenia kodu całego projektu: analiza statyczna z werdyktem i formatowaniem, profil projektu oraz zmiana nazwy symbolu wraz z odwołaniami. CodeProfile opisuje nieznany projekt, CodeAnalyze ocenia jakość kodu, CodeRename zmienia nazwę w wielu plikach naraz.

| | |
|---|---|
| **Nazwa** | `code` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Code` |
| **Programy** | `lsp`, `verify` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `CodeAnalyze` | `verify` | `check`, `show`, `format`, `tools` | Analizuje projekt jego własnym linterem, kontrolą typów i narzędziem formatującym oraz wbudowanymi kontrolami złożoności i duplikacji, po czym zwraca werdykt i ustalenia posortowane według wagi; potrafi też sformatować pliki z podglądem i możliwością cofnięcia. Użyj do oceny jakości kodu całego projektu; błędy pojedynczego pliku szybciej pokaże Lsp, a testy uruchamia TestRun. |
| `CodeProfile` | `lsp` | `show`, `refresh` | Zwraca profil projektu: języki, moduły, punkty wejścia, polecenia budowania, testów i kontroli z plikiem pochodzenia, pliki instrukcji oraz pliki zmieniane najczęściej. Użyj na początku pracy w nieznanym repozytorium, zanim zaczniesz szukać plików i symboli; narzędzie niczego nie uruchamia i nie ocenia jakości kodu, co robi CodeAnalyze. |
| `CodeRename` | `lsp` | `plan`, `apply` | Zmienia nazwę funkcji, klasy, metody albo zmiennej wraz ze wszystkimi odwołaniami w projekcie: najpierw podgląd zmian z wykazem pozostałych wystąpień starej nazwy, potem zapis wszystkich plików naraz z samoczynnym wycofaniem przy nowym błędzie. Użyj zamiast ręcznej zamiany tekstu w wielu plikach; sam zasięg zmiany bez zapisu pokaże Lsp. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_LSP_FILE_BYTES_MAX` | 1048576 | limit rozmiaru pliku | `lsp/README.md` |
| `DANACO_TOOLS_LSP_IDLE_S` | 600 | wygaszenie serwera po bezczynności | `lsp/README.md` |
| `DANACO_TOOLS_LSP_INDEX_MAX_FILES` | 20000 | limit plików indeksu | `lsp/README.md` |
| `DANACO_TOOLS_LSP_MAX_SERVERS` | 4 | limit serwerów w puli | `lsp/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_HOTSPOT_DAYS` | 90 | domyślny okres historii zmian | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_MAX_FILES` | 50000 | najwyższa liczba plików wykazu | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_PROFILE_TTL_S` | 600 | czas ważności pamięci podręcznej w sekundach | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_MAX_FILES` | 500 | najwyższa liczba plików jednej zmiany | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_TEXT` | włączona | `0` wyłącza analizę tekstową (pozostaje wyłącznie serwer języka) | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RENAME_TIMEOUT_S` | 20 | domyślny limit pracy serwera języka | `lsp/code/README.md` |
| `DANACO_TOOLS_LSP_RETRY_S` | 300 | czas bez ponownych prób po nieudanym uruchomieniu serwera | `lsp/README.md` |
| `DANACO_TOOLS_LSP_SERVERS` | all | `off` albo lista dozwolonych serwerów lub języków | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_MAX_S` | 120 | górna granica `timeout_s` | `lsp/README.md` |
| `DANACO_TOOLS_LSP_TIMEOUT_S` | 20 | domyślny limit pracy serwera | `lsp/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
