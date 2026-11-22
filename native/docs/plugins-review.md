<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Przegląd jakości pluginów narzędzi natywnych

Dokument zapisuje wynik przeglądu katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins` wykonanego po uzupełnieniu treści wszystkich narzędzi: opisów krótkich czytanych jako jeden wykaz startowy sesji, skilli porównanych z kodem oraz poprawek kodu wynikających z uwag autorów skilli. Wszystkie polecenia uruchamia się w katalogu `native/`.

## 1. Stan katalogu

| Pozycja | Wynik |
|---|---|
| Pluginy | 19 |
| Narzędzia z kompletem (opis krótki, `schema.json`, `SKILL.md`, pole `related`) | 130 z 130 |
| Pluginy z tabelą doboru narzędzia (`selection`) | 15: wszystkie o co najmniej dwóch narzędziach |
| Opis krótki | od 240 do 350 znaków, średnio 329; 63 opisy mają co najmniej 340 znaków, 3 dokładnie 350; cel 350 (stała `SHORT_TARGET`, przekroczenie jest błędem kontroli), limit twardy wykazu 500 (`SHORT_LIMIT`) |
| Wykaz startowy | 45 746 znaków |
| Pełne definicje (nazwa, opis z kodu, schemat) | 368 551 znaków |
| Skille | 1 316 388 znaków |
| Wykaz startowy wobec pełnych definicji ze skillami | 2,71% |
| Wykaz startowy wobec samych definicji przekazywanych modelowi | 12,41% |
| `bun core/scripts/check.ts all` | kod 0, kontrola pluginów w trybie ścisłym |

Liczby pochodzą z `bun core/scripts/plugins.ts measure`.

## 2. Zmiany standardu i kontroli

| Zmiana | Miejsce |
|---|---|
| Kontrola pluginów w `bun core/scripts/check.ts` działa zawsze w trybie ścisłym: brak treści kończy kontrolę kodem 1. Flaga `--strict` jest przyjmowana i niczego nie zmienia. | `native/core/scripts/check.ts` |
| `plugin.source.json` przyjmuje pola `selection` (tabela doboru narzędzia) i `rules` (zasady wspólne); generator przenosi je do sekcji „Dobór narzędzia” i „Zasady wspólne” pliku `README.md` pluginu. Tabela doboru jest wymagana w pluginie o co najmniej dwóch narzędziach, a nazwy narzędzi w niej muszą istnieć w rejestrze. | `native/core/plugins.ts` |
| Wykaz zmiennych pluginu powstaje także z tabel `PROGRAM.md` programu. Plugin `git` podaje dzięki temu 11 zmiennych `DANACO_TOOLS_GIT_*`, a pluginy `test`, `evidence` i `code` zmienne `DANACO_TOOLS_VERIFY_*` z nowej tabeli w `native/verify/README.md`. | `native/core/plugins.ts`, `native/verify/README.md` |
| Zapis `power-shell` (pole `name` skilla narzędzia `PowerShell`) nie jest zgłaszany jako słowo zakazane. Usuwa to jedyne naruszenie kontroli ścisłej, którego nie dało się naprawić treścią skilla. | `native/core/plugins.ts` |

## 3. Przegląd opisów krótkich jako wykazu startowego

Wykaz (`bun core/scripts/plugins.ts catalog`) został przeczytany w całości, plugin po pluginie.

| Ustalenie | Działanie |
|---|---|
| Każdy opis podaje, co narzędzie zwraca, kiedy go użyć i które narzędzie pokrewne wybrać w innym przypadku. Pary łatwe do pomylenia wskazują się wzajemnie: `Read` i `Stat`, `SearchFile`, `SearchContent` i `SearchCode`, `Undo`, `GitCheckpoint` i `SessionCheckpoint`, `Status` i `Report`, `Work` i `Monitor`, `TestRun` i `TestGate`, `AgentStart` i `AgentWorkflow`, `Bash`, `PowerShell` i `VmWindowsExec`. | bez zmian |
| 16 narzędzi kategorii programów powtarzało zdanie „Zwraca podkategorie albo programy z opisem w jednym wierszu.” (w dwóch wariantach). Zdanie nie rozróżniało narzędzi i zajmowało 897 znaków wykazu. | zdanie usunięte z 16 opisów; postać wyniku opisuje skill |
| `GitCommit` twierdził, że narzędzie „nie przepisuje historii”, a kod ma parametr `amend` (poprawia ostatnią rewizję utworzoną w sesji, `native/git/commit.ts`). | opis krótki i sekcja „Do czego służy” skilla poprawione |
| Żaden opis nie powtarza się w wykazie; test zbiorczy sprawdza unikalność opisów. | test w `native/tests/catalog.test.ts` |
| Żaden opis nie przekracza celu 350 znaków. W przebiegu końcowym skrócono do celu opisy `VmCatalog`, `VmLinuxStart`, `VmWindowsStart`, `VmLinuxStop`, `VmWindowsStop`, `CodeAnalyze`, `EvidenceRecord`, `Lsp`, `MediaVoice`, `SubcorAssist` i `SubverAssist`, a opis `TestRun` poprawiono; 55 opisów dłuższych niż 350 znaków (najdłuższy 457) skróciła rewizja `2c60c1e` (wykaz startowy z 48 105 do 45 751 znaków), zachowując wskazanie narzędzia pokrewnego. | kontrola pluginów zgłasza opis dłuższy niż 350 znaków jako błąd części `limits` (`bun core/scripts/plugins.ts --check`, `bun core/scripts/check.ts all`) |

## 4. Przegląd skilli względem kodu

### 4.1 Kontrole maszynowe wszystkich 130 skilli

Kontrole porównują każdy `SKILL.md` z `schema.json` tego samego narzędzia i z kodem `native/`.

| Kontrola | Wynik |
|---|---|
| Każdy parametr schematu (poza wspólnym `max_chars`) jest opisany w sekcji „Polecenia i parametry” | 0 braków |
| Każdy kod błędu zapisany jako `ERR kod` występuje w kodzie `native/` | 0 kodów spoza kodu |
| Każde narzędzie wskazane w skillu istnieje w rejestrze | 0 nazw spoza rejestru |
| Wartość domyślna z opisu parametru w schemacie występuje w wierszu parametru w skillu | 33 różnice brzmienia przejrzane ręcznie: 32 to parafrazy tej samej wartości, 1 błąd opisu w kodzie (`EvidenceVerify`, parametr `name`) |
| Zakresy liczbowe w wierszu parametru zgadzają się z `minimum`, `maximum`, `maxLength`, `maxItems` schematu | 0 rozbieżności; 6 trafień przejrzanych ręcznie: 5 to długość elementu listy, 1 to data w opisie parametru |
| Każdy blok `json` w sekcji „Przykłady” jest poprawnym wywołaniem według schematu | kontrola pluginów, 0 naruszeń |

### 4.2 Skille sprawdzone ręcznie względem kodu

W 32 skillach sprawdzono wskazane twierdzenie z kodem albo z rzeczywistym wywołaniem narzędzia przez `createNative`. Kolumna „Wynik” podaje, czy skill został zmieniony.

| Nr | Skill | Sprawdzone twierdzenie | Wynik |
|---|---|---|---|
| 1 | `VmWindowsScreenshot` | wymiary zapamiętane po zrzucie z `region` albo `scale` | poprawiony po naprawie kodu |
| 2 | `VmAndroidScreenshot` | jak wyżej | poprawiony po naprawie kodu |
| 3 | `VmDesignStudioScreenshot` | jak wyżej | poprawiony po naprawie kodu |
| 4 | `VmWindowsInput` | pola akcji w schemacie, granica współrzędnych | poprawiony: schemat ma wyłącznie pola puli |
| 5 | `VmAndroidInput` | pola akcji w schemacie, granica współrzędnych | poprawiony |
| 6 | `VmDesignStudioInput` | pola akcji w schemacie, granica współrzędnych | poprawiony |
| 7 | `VmAndroidGet` | wynik pobrania bez trafień | poprawiony po naprawie kodu |
| 8 | `VmDesignStudioGet` | wynik pobrania bez trafień | poprawiony po naprawie kodu |
| 9 | `VmLinuxStop` | zużycie planu po błędzie pobrania | poprawiony po naprawie kodu |
| 10 | `VmWindowsStop` | jak wyżej | poprawiony po naprawie kodu |
| 11 | `VmAndroidStop` | jak wyżej | poprawiony po naprawie kodu |
| 12 | `VmDesignStudioStop` | jak wyżej | poprawiony po naprawie kodu |
| 13 | `VmDesignStudioStart` | pola wymagane `profile` i `project` | poprawiony: przykład i kod błędu |
| 14 | `VmDesignStudioSheet` | znaczenie `diff_since: "last"` | zgodny z kodem |
| 15 | `VmLinuxStart` | zakres `ttl_min` i limit Operatora | zgodny z kodem |
| 16 | `SessionAudit` | nagłówek alarmu przy niezgodnym `anchor_hash` | poprawiony po naprawie kodu |
| 17 | `MediaVoice` | kod błędu nieznanego głosu | poprawiony po naprawie kodu |
| 18 | `MediaRead` | kod błędu nieznanego języka | poprawiony po naprawie kodu |
| 19 | `CronList` | nieznana nazwa w `fields` | poprawiony po naprawie kodu |
| 20 | `Edit` | plan z `glob` bez plików | poprawiony po naprawie kodu |
| 21 | `GitShow` | `offset` poza plikiem | poprawiony po naprawie kodu |
| 22 | `GitLog` | nieznana rewizja w `range` | poprawiony po naprawie kodu |
| 23 | `GitCommit` | parametr `amend` a przepisywanie historii | poprawiony |
| 24 | `PowerShell` | parametr `stdin`, podpowiedź odrzucenia interaktywnego | poprawiony po naprawie kodu |
| 25 | `TaskDispatch` | typ elementów `tasks` | poprawiony po naprawie kodu |
| 26 | `SubcorAssist` | etykieta ostatniej oceny w `status` | poprawiony po naprawie kodu |
| 27 | `ProgramsMobile` | błąd podkategorii w kategorii bez podziału | poprawiony po naprawie kodu |
| 28 | `ProgramsOwn` | jak wyżej | poprawiony po naprawie kodu |
| 29 | `ProgramsCatalog` | `subcategory` bez `category` | poprawiony po naprawie kodu |
| 30 | `EvidenceVerify` | znaczenie parametru `name` | poprawiony razem z opisem w kodzie |
| 31 | `AgentMerge` | etykieta źródła dla katalogu `worktree` | poprawiony po naprawie kodu |
| 32 | `AgentDebug` | granice parametru `scope` | zgodny z kodem |

## 5. Poprawki kodu z uwag autorów skilli

Każda poprawka ma test; schematy zostały zregenerowane (`bun core/scripts/plugins.ts`).

| Program | Poprawka | Test |
|---|---|---|
| `vm` | Schemat akcji narzędzi `Input` zawiera wyłącznie pola używane w puli (dotyk: `x2`, `y2`, `direction`, `amount`; ekran VNC: `button`, `keys`, `seconds`). | `vm/tests/screen.test.ts` |
| `vm` | `VmDesignStudioStart` wymaga w schemacie pól `profile` i `project`. | `vm/tests/screen.test.ts`, `vm/tests/lifecycle.test.ts` |
| `vm` | Zrzut z `region` albo `scale` zachowuje rozdzielczość pełnego ekranu jako granicę współrzędnych i nie zastępuje obrazu odniesienia `diff_since: "last"`. | `vm/tests/screen.test.ts` |
| `vm` | Zatrzymanie z `get_paths`: plan jest zużywany dopiero po udanym pobraniu; brak `target_dir` i błąd pobrania zostawiają plan ważny. | `vm/tests/lifecycle.test.ts` |
| `vm` | Pobranie bez trafień zwraca wynik „pobrano 0 plików” zamiast błędu `internal`. | `vm/tests/transfer.test.ts` |
| `vm` | Opisy parametrów: `ttl_min` i `seconds` podają limit Operatora, `paths`, `get_paths` i `get_on_stop` w puli `android` mówią o ścieżkach urządzenia, `diff_since` o ostatnim zrzucie pełnym. | `ttl_min` i `paths`: `vm/tests/screen.test.ts`; pozostałe opisy bez osobnego testu |
| `programs` | `ProgramsCatalog` odrzuca `subcategory` bez `category`; kategoria bez podziału podaje to w podpowiedzi; opisy `subcategory`, `section`, `query`, `unchanged_since` podają zależności. | `tests/plugin-fixes.test.ts` |
| `agents` | Opisy `task` (granice długości), `run_id` (wymagany w `stop`), podpowiedź wskazania agenta (`all` w `AgentStop`), etykieta źródła scalenia dla katalogu `worktree`. | opisy parametrów: `tests/plugin-fixes.test.ts`; podpowiedź i etykieta bez osobnego testu |
| `core` | `formatDuration` nie zwraca już „9 min 60 s” ani „60.0 s”. | `core/tests/foundation.test.ts` |
| `git` | `GitLog` z nieznaną rewizją, `GitShow` z `offset` poza plikiem i `GitBranch delete` bez `name` zwracają `invalid_argument` z nazwą pola; podpowiedź `GitStage` podaje postać `plik#numer:odcisk`. | `tests/plugin-fixes.test.ts` |
| `session` | `SessionAudit`: nagłówek „niezgodny ze skrótem zewnętrznym”, gdy kotwica sesji jest zgodna; `Report`: opis `statuses` podaje `unchanged`. | `session/operator/tests/audit.test.ts`, `tests/plugin-fixes.test.ts` |
| `files` | `Edit action=plan` z `glob` bez plików zwraca `no_match` z nazwą wzorca. | `tests/plugin-fixes.test.ts` |
| `terminal` | Opis `stdin` narzędzia `PowerShell`, podpowiedź odrzucenia interaktywnego i podpowiedź zmiennej środowiska ze składnią obu powłok. | `tests/plugin-fixes.test.ts` |
| `tasks` | `TaskDispatch` przyjmuje numery zadań jako liczby albo napisy, także z prefiksem `#`. | `tests/plugin-fixes.test.ts` |
| `cron` | Nieznana nazwa w `fields` jest odrzucana z wykazem dostępnych pól; opis parametru podaje przykłady pól. | `tests/plugin-fixes.test.ts` |
| `media` | Nieznany głos i nieznany język rozpoznawania zwracają `invalid_argument`. | `tests/plugin-fixes.test.ts` (głos); język bez osobnego testu narzędzia, test modułu `media/tests/backends.test.ts` |
| `sub-assist` | `status` podaje ocenę słowem (`zgodne`), opis `agreement_id` rozróżnia polecenia, opis polecenia `assess` jest poprawnym zdaniem. | `sub-assist/tests/guard.test.ts`, `tests/plugin-fixes.test.ts` |
| `web` | `Fetch` odrzuca `section` dla odpowiedzi JSON i wskazuje `json_path`. | `web/tests/fetch.test.ts` |
| `lsp` | Opis `timeout_s` podaje limit Operatora. | `tests/plugin-fixes.test.ts` |
| `verify` | `EvidenceVerify`: parametr `name` opisany jako filtr. | `tests/plugin-fixes.test.ts` |

## 6. Uwagi autorów pozostawione bez zmiany w kodzie

Pozycje z powodem zaczynającym się od „ZAMKNIĘTE” zostały naprawione po przeglądzie; wiersz podaje miejsce poprawki i test.

| Uwaga | Powód |
|---|---|
| `GitCommit` nie tworzy rewizji z samego indeksu; scalenia z konfliktem nie da się dokończyć narzędziami. | ZAMKNIĘTE: `staged=true` zatwierdza dokładnie indeks (bez `git add` i bez `--only`) z samokontrolą różnicy indeksu, a w trakcie scalenia bez niescalonych wpisów dokańcza je w dwóch krokach z planem wiązanym z HEAD, MERGE_HEAD i drzewem indeksu (`native/git/commit.ts`, testy `git/tests/write.test.ts`) |
| `VmExec` z `output_filter` albo `output=errors` zapisuje do pliku pełnego wyniku wyjście przefiltrowane. | ZAMKNIĘTE (decyzja NT-21 A): gdy `output`, `output_filter` albo `quiet_on_success` pomija część wyjścia, całe wyjście bez filtra trafia do `$DANACO_SESSION/native/vm/output/work-N-<k>.txt`, a wynik podaje ścieżkę i pole `output_files` (`native/vm/exec.ts`); test `vm/tests/exec.test.ts` |
| Zrzut ekranu z własnym `path` nadpisuje istniejący plik bez alarmu. | ZAMKNIĘTE (decyzja NT-22 A): istniejący plik pod `path` daje alarm `!!! ALARM` bez zapisu i bez operacji maszyny; potwierdzenie w `intended` zapisuje zrzut transakcją `native/safety` z migawką (`op-N`, cofnięcie `Undo`) (`native/vm/screen.ts`); test `vm/tests/screen.test.ts` |
| Ponowny `Start` działającej sesji bez `ttl_min` wyłącza samoczynne zatrzymanie; plan zatrzymania uznaje plik za pobrany po rozmiarze. | ZAMKNIĘTE: ponowny `Start` bez `ttl_min` zachowuje limit bezczynności z `get_on_stop` i `target_dir`; plan porównuje rozmiar i skrót treści SHA-256 policzony w maszynie, a czas modyfikacji wchodzi do kontroli aktualności planu (`native/vm/operations.ts`, test `vm/tests/lifecycle.test.ts`) |
| `NotebookEdit clear_outputs`: fałszywy alarm dla komórki zapisanej w jednym wierszu JSON. | ZAMKNIĘTE: zmieniana komórka zachowuje tekst pól nieobjętych zmianą (`native/files/write/notebook-model.ts`); test `files/write/tests/defects.test.ts` |
| `Edit` z `target {symbol}` bez `old_string` nie zachowuje wcięcia pierwszego wiersza; alarm przy `insert_before` przed funkcją z komentarzem. | ZAMKNIĘTE: zamiennik dostaje wcięcie elementu i jednostkę wcięcia pliku, a wiersz wstawiony na początku elementu ma ten element za cel (`native/files/write/steps.ts`, `native/safety/match.ts`); test `files/write/tests/defects.test.ts` |
| Kody odmowy zgody: `permission` w narzędziach zapisu, `permission_denied` w `Delete` i `Undo`. | ZAMKNIĘTE: `Edit`, `Write` i `NotebookEdit` zwracają `permission_denied`; wiersz wyniku nadal zaczyna się od `ERR permission` (`native/files/write/PROGRAM.md`); test `files/write/tests/defects.test.ts` |
| `NotebookEdit insert` i `copy` w pliku o komórkach jednowierszowych zapisywały nową komórkę w układzie wielowierszowym, a wartości zmieniane w takiej komórce — bez separatorów pliku (przegląd trybów `Edit`, `Write`, `NotebookEdit`, `Delete` pod kątem wcięć, końców wierszy, BOM, kodowania i alarmów). | ZAMKNIĘTE: nowa komórka zajmuje jeden wiersz z separatorami pliku, kopia powtarza zapis oryginału (`native/files/write/notebook-model.ts`); test `files/write/tests/defects.test.ts`; pozostałe tryby bez usterek, potwierdzone testami `files/write/tests/defects.test.ts` i `files/delete/tests/delete.test.ts` (przywrócenie z kosza bajt w bajt z prawami pliku) |
| `PowerShell`: reguły edycji w miejscu nie obejmują programów zewnętrznych, pętla z samym napisem jest odrzucana jako czekająca, treść błędu ujawnia nazwę zmiennej wewnętrznej. | ZAMKNIĘTE: reguły programów zewnętrznych obowiązują w obu powłokach, dodana reguła `tee-object` (`native/safety/commands.ts`); reguła pustej treści pętli sprawdza treść w źródle polecenia (`native/core/waitrules.ts`); błąd składni i `Write-Error` są podawane bez wiersza kodu prowadzącego (`native/terminal/session.ts`, `native/terminal/persistent.ts`); test `terminal/tests/defects.test.ts` |
| `TaskUpdate` podaje w wyniku pole `assignee`, a parametr nosi nazwę `owner`. | zmiana nazwy parametru wymaga decyzji |
| `SessionPolicy` nie ocenia trybu korzeni przestrzeni roboczej; `SessionWorkspace checkpoint` zawodzi dla korzenia z `write_scope`. | ZAMKNIĘTE: warstwa `przestrzeń robocza` w prognozie oraz w `paths` i `rules`; punkt kontrolny korzenia z zakresem zapisu; test `session/tests/defects.test.ts` |
| Granice schematu wyższe od limitów Operatora w `Status`, `Report` i `ttl_min`. | ZAMKNIĘTE dla `Status` i `Report`: wartość ponad limit Operatora jest obniżana do limitu z notą w wyniku (`session/tests/status.test.ts`, `session/tests/report.test.ts`); ZAMKNIĘTE dla `ttl_min` (decyzja NT-03 A): wartość ponad `DANACO_TOOLS_VM_MAX_TTL_MIN` jest obniżana do limitu z uwagą w wyniku `Start`, schemat nie ma górnej granicy, a limit 0 wyłącza samoczynne zatrzymanie (`ttl_min` i `get_on_stop` pomijane z uwagą) (`native/vm/operations.ts`); test `vm/tests/lifecycle.test.ts` |
| `SessionCost budget` ma w schemacie filtry wspólne, których nie stosuje; parametry wspólne bez działania w części poleceń `TestRun`, `TestGate`, `CodeAnalyze`, `Lsp`. | ZAMKNIĘTE: parametry bez działania usunięte ze schematów poleceń; `Report` przyjmuje `scope` i `since` tylko w poleceniach czytających dane zakresu; `GitCommit` stosuje `verbosity` (`git/tests/fixes.test.ts`) |
| `AgentHandback expect` nie sprawdza istnienia agenta; `AgentSend` i `AgentStop` sumują wskazania `number`, `numbers`, `work_id`. | ZAMKNIĘTE: `expect` odrzuca nieznany numer kodem `agent_not_found`; sumowanie wskazań w `AgentSend` i `AgentStop` jest spójne i opisane w obu skillach, podpowiedź braku wskazania wymienia wyłącznie parametry wywołanego narzędzia; testy `agents/review/tests/handback.test.ts`, `agents/tests/control.test.ts`, etykieta źródła scalenia w `agents/review/tests/merge.test.ts` |
| Klucz kategorii programów własnych i opisy programów w rejestrze katalogu zawierają słowa zakazane w skillach. | dane spoza `native/` |
| Wiersze README programu `agents` grupujące kilka zmiennych dają ten sam opis każdej zmiennej w README pluginu. | ZAMKNIĘTE: każda zmienna ma własny wiersz w `native/agents/README.md` (także w `native/session/README.md`) |
| Opis strażnicy nadpisań w `native/terminal/README.md` (`cp` na istniejący plik) różni się od zachowania zgłoszonego przez autora skilla. | ZAMKNIĘTE: odtworzone poza katalogiem sesji — `cp` na istniejący plik daje alarm do potwierdzenia w `intended`, zgodnie ze skillem; poprawiony opis w `native/terminal/README.md`, test `terminal/tests/defects.test.ts` |

## 7. Wynik pełnego audytu skilli względem kodu

Audyt objął wszystkie 130 skilli w 19 pluginach: każdy `SKILL.md` porównano z `tool.json`, `schema.json`, kodem i testami, a przykłady uruchomiono na rejestrze `native/index.ts` (maszyny wirtualne i agenci na zaślepkach klienta z testów). Tabela podaje liczbę skilli poprawionych w audycie (rewizje gałęzi `danacotools-skills-*`) oraz skilli, w których przebieg końcowy po naprawie usterek kodu zastąpił opis zachowania faktycznego opisem zachowania docelowego. Skill liczy się raz, choćby miał kilka rozbieżności.

| Plugin | Skille | Poprawione w audycie | Uaktualnione po naprawie kodu |
|---|---|---|---|
| `agent` | 11 | 8 | 2 (`AgentWorkflow`, `AgentReview`) |
| `code` | 3 | 3 | 0 |
| `cron` | 3 | 3 | 1 (`CronCreate`) |
| `evidence` | 2 | 2 | 0 |
| `files` | 6 | 6 | 0 |
| `git` | 9 | 9 | 2 (`GitDiff`, `GitShow`) |
| `lsp` | 1 | 1 | 0 |
| `media` | 2 | 2 | 1 (`MediaVoice`) |
| `programs` | 19 | 7 | 0 |
| `prompt-query` | 1 | 1 | 0 |
| `safety` | 1 | 1 | 0 |
| `search` | 5 | 5 | 1 (`SearchContent`) |
| `session` | 9 | 9 | 2 (`SessionCost`, `SessionPolicy`) |
| `sub-assist` | 3 | 3 | 0 |
| `task` | 5 | 5 | 3 (`TaskCreate`, `TaskList`, `TaskDispatch`) |
| `terminal` | 4 | 3 | 0 |
| `test` | 2 | 2 | 2 (`TestRun`, `TestGate`) |
| `vm` | 43 | 34 | 15 |
| `web` | 1 | 1 | 0 |
| razem | 130 | 105 | 29 |

Uwagi audytorów do plików wspólnych wprowadzono w przebiegu końcowym: zasady pluginów `terminal` (kod `interactive_command`, opis do 350 znaków) i `search` (`cursor` w pierwszym wierszu wyniku), warstwa przestrzeni roboczej w opisie `SessionPolicy` oraz opisy krótkie wymienione w sekcji 3. Pliki `plugin.json`, `README.md` i `schema.json` odświeżył generator (`bun core/scripts/plugins.ts`); `bun core/scripts/plugins.ts --check` nie zgłasza rozjazdu.

## 8. Usterki kodu wykryte przy audycie skilli

Każda naprawa ma test odtwarzający usterkę; skille opisują zachowanie po naprawie.

| Nr | Miejsce | Usterka | Naprawa | Test |
|---|---|---|---|---|
| 1, 8 | `vm/files.ts` (`gitignorePatterns`) | `gitignore: true` bez pliku `.gitignore` wysyłał katalog `.git` | wzorce `.git/**` i `**/.git/**` zawsze przy `gitignore` | `vm/tests/transfer.test.ts` |
| 2 | `vm/files.ts` (`walkFiles`), `vm/transfer.ts` (`planUpload`) | limit `UPLOAD_MAX_FILES` liczył pliki przed `include`, `exclude` i `gitignore` | limit liczy pliki przyjęte przez wybór podczas przeglądu katalogu | `vm/tests/transfer.test.ts` |
| 3 | `vm/operations.ts` (`toolStart`) | brak `upload_dir` wykrywany po starcie maszyny, wynik bez wiersza gotowości | katalog sprawdzany przed startem; błąd wysyłki po starcie jest wierszem obok wiersza `gotowa` | `vm/tests/lifecycle.test.ts` |
| 4 | `vm/operations.ts` (`applyStop`), `safety/plans.ts` | ważność planu sprawdzana po pobraniu `get_paths`; nieudane zatrzymanie zużywało plan i gubiło wiersz pobrania | `inspect` sprawdza plan przed pobraniem, plan zużywa `consume` dopiero po zatrzymaniu; wynik błędu zachowuje wiersz pobrania | `vm/tests/lifecycle.test.ts` |
| 5 | `vm/screen.ts` (`vncTokens`) | `click` z samą `x` albo samą `y` klikał w miejscu poprzedniego ruchu | jedna współrzędna jest błędem `invalid_argument` | `vm/tests/screen.test.ts` |
| 6 | `vm/exec.ts` (`wrapWindows`) | `stdin` trafiał do `$input` bloku skryptu, a nie na standardowe wejście programu | polecenie w procesie potomnym PowerShell z wejściem z pliku tymczasowego (treść w Base64); zachowania w maszynie Windows nie sprawdzono | `vm/tests/exec.test.ts`, `tests/round3.test.ts` |
| 7 | `vm/factory.ts`, `core/contract.ts` | schemat `seconds` akcji `pause` przyjmował 0, które kod odrzucał | `exclusiveMinimum: 0` w schemacie i walidatorze | `vm/tests/screen.test.ts` |
| 9 | `vm/state.ts`, `vm/operations.ts`, `vm/idle.ts`, `vm/studio.ts` | stan narzędzi studia wspólny dla wszystkich profili jednej `vm_session` | klucz stanu i zadania zegara z profilem sandboxa; zmiana profilu przenosi stan | `vm/tests/lifecycle.test.ts` |
| 10 | `vm/android.ts` (`toolUi`) | wyrażenie `find` kompilowane po odpytaniu urządzenia | kompilacja przed wywołaniem klienta | `vm/tests/pools.test.ts` |
| 11 | `cron/create.ts`, `cron/render.ts` | nieznane `fields` zgłaszane po zapisaniu zadania | `checkFields` przed `nextId` i `register` | `cron/tests/create.test.ts` |
| 12 | `agents/orchestration/runner.ts` (`#grant`) | udział budżetu liczony z węzłami, którym przydział już przyznano | dzielnik bez węzłów z przydziałem | `agents/orchestration/tests/workflow.test.ts` |
| 13 | `git/patch.ts` (`parseNumstat`), `git/history.ts` (`numstatLines`) | `stat` oznaczał literą `M` pliki dodane i usunięte | stan z wierszy `--raw` (A, D, M, R) w `GitDiff` i `GitShow` | `git/tests/read.test.ts` |
| 14 | `agents/review/material.ts` | pierwsza rewizja repozytorium dawała `nothing_to_review` | rewizja bez rodzica porównywana z pustym drzewem | `agents/review/tests/review.test.ts` |
| 15 | `files/rg.ts` (`requireRun`) | nieistniejąca ścieżka i każdy kod ripgrep > 1 jako `invalid_pattern` | brak ścieżki: `not_found` przed uruchomieniem; błąd wzorca: `invalid_pattern`; inne: `search_failed` | `files/tests/searchcontent.test.ts` |
| 16 | `tasks/mutations.ts` (`assignIds`) | `dedupe` podawał status z wywołania | bieżący status istniejącego zadania | `tasks/tests/tools.test.ts` |
| 17 | `session/operator/cost.ts` | filtr dawał `budżet nieustawiony` przy ustawionym budżecie | pierwszy wiersz i pole `budget` podają budżet całej sesji | `session/operator/tests/cost.test.ts` |
| 18 | `tasks/dispatch/dispatch.ts` | `DANACO_TOOLS_TASKS_DISPATCH_MAX_AGENTS=0` dawał 1 agenta na falę | 0 oznacza brak limitu | `tasks/dispatch/tests/dispatch.test.ts` |
| 19 | `tasks/render.ts` | zadania zamknięte z minionym terminem w grupie `po terminie` | grupa `zamknięte` widoku `timeline` | `tasks/tests/tools.test.ts` |
| 20 | `verify/testgate.ts` | `framework: "custom"` uruchamiał `true` i dawał `testy 0 ok, 0 fail` | parametr `command`; `custom` bez niego jest błędem jak w `TestRun` | `verify/tests/core.test.ts` |
| 21 | `media/voice.ts`, `media/voice-store.ts`, `media/ports.ts` | sesja zakończona błędem zapisana jako `stopped` | stan `failed` z kodem błędu; `stopped` wyłącznie przy przerwaniu | `media/tests/voice.test.ts` |
| 22 | `verify/testrun.ts` (`lastFailed`) | `failed` bez `run_id` ponawiał przebieg już naprawiony ponowieniem | przebieg ponowiony jest pomijany | `verify/tests/testrun.test.ts` |
| 23 | `verify/metrics.ts`, `verify/analysis.ts` | etykieta narzędzia kontroli wbudowanych zawierała słowo zakazane | etykieta `builtin` | `verify/tests/analyze.test.ts`, `verify/tests/units.test.ts` |

Usterki otwarte: brak. Naprawa 6 wymaga potwierdzenia w maszynie Windows (proces potomny `powershell` i przekierowanie `cmd`), a nowy stan `failed` sesji głosowej (naprawa 21) musi obsłużyć klient okienkowy.

## 9. Ograniczenia przykładów

Przykłady w skillach pochodzą z uruchomień narzędzi w środowisku próbnym autorów. Wyniki narzędzi maszyn wirtualnych pochodzą z klienta zastępczego testów, odpowiedzi asystentów bocznych z modelu podstawionego w próbie, a przykłady `Fetch` z lokalnego serwera próbnego. Skille zaznaczają te miejsca.
