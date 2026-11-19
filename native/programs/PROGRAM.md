<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Program Programs

| | |
|---|---|
| **Klucz programu** | `programs` |
| **Katalog** | `native/programs` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/programs/LICENSE` |
| **Rola** | katalog programów Danaco: wyszukiwanie, przegląd kategorii, karta programu ze skillem, uruchamianie programów w tle z plikami wejścia i wyjścia |
| **Program MCP** | `programs` (`programs/danaco_programs/server.py`, `run.py`) |
| **Obszar sesji** | `$DANACO_SESSION/native/programs/` (`cards.json`, `run/<uruchomienie>/`, w trybie zdalnym `catalog/`) |
| **Opis** | `native/programs/README.md` |

## Narzędzia

Narzędzia nie mają poleceń wewnętrznych (jedno narzędzie to jedna operacja), więc nie mają parametru `action`.

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `SearchPrograms` | `SearchPrograms` (`danaco_programs_search`) | — | `LICENSE` | zbudowane |
| `ProgramsCatalog` | `ProgramsCatalog` (`danaco_programs_catalog`) | — | `LICENSE` | zbudowane |
| `ProgramsDescribe` | `ProgramsDescribe` (`danaco_programs_describe`) | — | `LICENSE` | zbudowane |
| `ProgramsRun` | `ProgramsRun` (`danaco_programs_run`) | — | `LICENSE` | zbudowane |
| `Programs3d` | `Programs3d` (grupa `Danaco3d`) | — | `LICENSE` | zbudowane |
| `ProgramsAi` | `ProgramsAi` (grupa `DanacoAi`) | — | `LICENSE` | zbudowane |
| `ProgramsAudio` | `ProgramsAudio` (grupa `DanacoAudio`) | — | `LICENSE` | zbudowane |
| `ProgramsCode` | `ProgramsCode` (grupa `DanacoCode`) | — | `LICENSE` | zbudowane |
| `ProgramsOwn` | `ProgramsOwn` (grupa `DanacoOwn`, kategoria `danaco`) | — | `LICENSE` | zbudowane |
| `ProgramsData` | `ProgramsData` (grupa `DanacoData`) | — | `LICENSE` | zbudowane |
| `ProgramsDevops` | `ProgramsDevops` (grupa `DanacoDevops`) | — | `LICENSE` | zbudowane |
| `ProgramsDiagnostics` | `ProgramsDiagnostics` (grupa `DanacoDiagnostics`) | — | `LICENSE` | zbudowane |
| `ProgramsDocuments` | `ProgramsDocuments` (grupa `DanacoDocuments`) | — | `LICENSE` | zbudowane |
| `ProgramsGraphics` | `ProgramsGraphics` (grupa `DanacoGraphics`) | — | `LICENSE` | zbudowane |
| `ProgramsImages` | `ProgramsImages` (grupa `DanacoImages`) | — | `LICENSE` | zbudowane |
| `ProgramsMobile` | `ProgramsMobile` (grupa `DanacoMobile`) | — | `LICENSE` | zbudowane |
| `ProgramsSecurity` | `ProgramsSecurity` (grupa `DanacoSecurity`) | — | `LICENSE` | zbudowane |
| `ProgramsTests` | `ProgramsTests` (grupa `DanacoTests`) | — | `LICENSE` | zbudowane |
| `ProgramsVideo` | `ProgramsVideo` (grupa `DanacoVideo`) | — | `LICENSE` | zbudowane |
| `ProgramsWeb` | `ProgramsWeb` (grupa `DanacoWebsites`) | — | `LICENSE` | zbudowane |

## Zmiany nazw względem MCP

| MCP | Natywnie | Powód |
|---|---|---|
| parametr `keep_job` (`ProgramsRun`) | `keep_work` | zakaz członu `job` |
| identyfikator `job-N`, katalog „job” | `work-N`, katalog roboczy uruchomienia | pojęcie „work” |
| nazwa podkategorii `Danaco<Kategoria><Podkategoria>` | klucz podkategorii (np. `video-kodowanie`); nazwa MCP jest nadal przyjmowana | zakaz słowa `Danaco` w nazwach |

## Wymagania Operatora

| Wymaganie | Realizacja |
|---|---|
| zawsze w tle, bez oczekiwania | wyłącznie `Executor.submit`; brak parametru oczekiwania; polecenia czekające odrzuca `rejectWaitingCommand` |
| samoczynne doręczenie, timer | zdarzenia rdzenia; postęp `ProgramsRun` przez `context.emit` |
| tani wynik | jeden wiersz na pozycję, karta skrócona na początku wyniku, limit 1000 znaków rdzenia, pełny wynik w `$DANACO_SESSION/native/results/` |
| zmiana i usuwanie treści | `ProgramsRun`: alarm przed uruchomieniem dla celów poza `$OUTPUT_DIR` z potwierdzeniem `intended`, migawka potwierdzonych celów (Undo), poprzednia zawartość `results_dir` do kosza sesji |
| nagłówek i licencja | każdy plik `.ts` z nagłówkiem; `LICENSE` wymienia wszystkie narzędzia |

## Moduły

| Moduł | Rola |
|---|---|
| `settings.ts` | ustawienia programu ze środowiska |
| `assignment.ts` | przydział programów profilu |
| `catalog.ts` | indeks katalogu w pamięci procesu, wyszukiwanie i ranking |
| `access.ts` | dostęp do katalogu w wywołaniu, kopia katalogu w trybie zdalnym |
| `cards.ts` | karta skrócona, sekcje skilla, stan odczytu kart w sesji |
| `listing.ts` | wiersze wykazów kategorii, podkategorii i programów |
| `search.ts`, `browse.ts`, `describe.ts`, `run.ts` | definicje narzędzi |
| `precheck.ts` | kontrole przed uruchomieniem: przydział, pliki, karty, alarm |
| `stage.ts` | katalog roboczy, wykonanie, przeniesienie wyników |
| `queue.ts` | kolejka zadań ciężkich |
| `api.ts` | usługa `programs` dla innych programów |
| `data/categories.json` | tabela nazw narzędzi kategorii (`danaco` → `ProgramsOwn`) |
| `data/subcategories.json` | podkategorie katalogu |

## Testy

`cd native && bun test programs` (katalog sesji i katalog próbny w `$TMPDIR`), pokrycie: `bun test programs --coverage`.
