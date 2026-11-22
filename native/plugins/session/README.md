<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin session — Sesja

Stan, raport i nadzór nad sesją: pulpit i raport z pracy, koszt i budżet, kontrola dziennika, ocena planowanego wywołania, załączniki Operatora, przestrzeń robocza wielu repozytoriów, punkty kontrolne plików i ponowne wykonanie tury. Status i Report pokazują stan i podsumowanie; SessionCost, SessionAudit i SessionPolicy odpowiadają na pytania o koszt, odmowy i dopuszczalność wywołania; SessionAttach, SessionWorkspace, SessionCheckpoint i SessionRewind zmieniają stan sesji w dwóch krokach z możliwością cofnięcia, przy czym przyjmowanie załączników, skład przestrzeni roboczej i cofanie tur należą wyłącznie do Operatora.

| | |
|---|---|
| **Nazwa** | `session` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Session` |
| **Programy** | `session` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| pulpit chwili bieżącej: co trwa i co wymaga reakcji | Status |
| raport z wykonanej pracy, wpisy decyzji i problemów, dziennik zdarzeń | Report |
| pliki załączone przez Operatora w oknie rozmowy | SessionAttach |
| punkt kontrolny plików przestrzeni roboczej i powrót do niego | SessionCheckpoint |
| cofnięcie tury rozmowy z przywróceniem plików (wyłącznie Operator) | SessionRewind |
| koszt sesji, tokeny, budżet i limity | SessionCost |
| spójność dziennika audytu, odmowy i anomalie | SessionAudit |
| ocena planowanego wywołania bez jego wykonania | SessionPolicy |
| praca na kilku repozytoriach albo katalogach jednocześnie | SessionWorkspace |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Stan, raporty i punkty kontrolne leżą wyłącznie w katalogu sesji wskazanym zmienną DANACO_SESSION.
4. Przywrócenie punktu kontrolnego przebiega w dwóch krokach: podgląd z planem, potem wykonanie.
5. Polecenia zmieniające skład przestrzeni roboczej, załączniki i tury rozmowy wymagają roli Operatora.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Report` | `session` | `render`, `add`, `show`, `stats`, `config`, `activity`, `export` | Składa raport sesji bez udziału modelu z dziennika aktywności, zadań, zmian plików, dowodów i wpisów ręcznych, zapisuje go do pliku w katalogu sesji i zwraca streszczenie; podaje też statystyki narzędzi i stronicowany dziennik zdarzeń. Użyj na koniec pracy albo do zapisania decyzji, problemu i następnego kroku; stan chwili bieżącej zwraca Status. |
| `SessionAttach` | `session` | `add`, `list`, `show`, `remove`, `export` | Prowadzi załączniki sesji, czyli pliki dowolnego formatu przekazane przez Operatora w oknie rozmowy: zwraca wykaz i opis pliku (typ rozpoznany z treści, rozmiar, zarys, znaczniki, ścieżka) i kopiuje załącznik do przestrzeni roboczej. Użyj, gdy Operator załączył plik; przyjmowanie i usuwanie należy do Operatora, a treść czyta Read albo MediaRead. |
| `SessionAudit` | `session` | `verify`, `extract`, `denials`, `anomalies`, `stats`, `anchor`, `export` | Sprawdza dziennik audytu sesji: spójność łańcucha skrótów i zgodność z kotwicą końca dziennika, a także zwraca wyciąg wpisów, odmowy według narzędzia i kodu, anomalie z wagą oraz liczniki zdarzeń. Użyj, aby ustalić, co odrzucono albo czy dziennik jest nienaruszony; zwięzły dziennik wywołań zwraca Report, a ocenę planowanego wywołania SessionPolicy. |
| `SessionCheckpoint` | `session` | `create`, `list`, `show`, `diff`, `restore`, `pin`, `label`, `remove`, `settings` | Zapisuje stan plików przestrzeni roboczej jako punkt kontrolny, bez git i z plikami nieśledzonymi, po każdej turze i na żądanie; porównuje punkty ze stanem bieżącym i przywraca całość albo wybrane pliki w dwóch krokach. Użyj przed ryzykowną zmianą wielu plików i do jej wycofania; jedną operację cofa Undo, a punkt w repozytorium GitCheckpoint. |
| `SessionCost` | `session` | `summary`, `breakdown`, `budget`, `timeline`, `export` | Zestawia koszt sesji w USD według modelu, agenta, narzędzia i polecenia: tokeny, oszczędność z pamięci podręcznej, szacunek kosztu wyników narzędzi, pozostały budżet, limity Operatora i prognozę ich wyczerpania. Użyj, aby sprawdzić wydatek i zapas budżetu albo znaleźć najdroższe pozycje; sam wiersz budżetu obok stanu zadań zwraca Status. |
| `SessionPolicy` | `session` | `check`, `batch`, `paths`, `rules` | Ocenia planowane wywołanie, plan wywołań albo ścieżki bez wykonania i zwraca werdykt allow, ask albo deny z warstwą decyzji: rejestr narzędzi, strażnica ścieżek, zakres zapisu, przestrzeń robocza, polecenia czekające i zmieniające pliki, hooki, uprawnienia. Użyj przed ryzykownym albo kosztownym wywołaniem; zaszłe odmowy pokazuje SessionAudit. |
| `SessionRewind` | `session` | `retry`, `change`, `list`, `compare`, `adopt`, `preview` | Cofa turę rozmowy i wykonuje ją ponownie: przywraca pliki do punktu kontrolnego sprzed tury, obcina rozmowę i przekazuje wiadomość ze wskazówką albo nową treścią, a stan sprzed cofnięcia zachowuje jako próbę do porównania i przyjęcia. Uruchamia je wyłącznie Operator; agent nie cofa własnych tur, a pliki przywraca SessionCheckpoint albo Undo. |
| `SessionWorkspace` | `session` | `add`, `remove`, `list`, `status`, `set`, `resolve`, `search`, `diff`, `checkpoint` | Prowadzi przestrzeń roboczą sesji z kilku repozytoriów albo katalogów: zwraca korzenie z aliasem, trybem i zakresem zapisu, stan repozytoriów, ścieżkę adresu alias:ścieżka i trafienia we wszystkich korzeniach oraz tworzy wspólny punkt kontrolny. Użyj przy pracy na kilku repozytoriach i po odrzuconym zapisie; skład i tryby zmienia Operator. |
| `Status` | `session` | — | Zwraca pulpit bieżącej sesji: pozycje wymagające uwagi, liczniki zadań, zadań w tle, timerów i agentów, ostatnie zdarzenia dziennika, zmiany plików do cofnięcia, budżet i katalog wyników. Użyj, aby sprawdzić, co trwa i wymaga reakcji albo co zmieniło się od poprzedniego odczytu; raport pracy składa Report, a wyjście zadania w tle zwraca Work. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_SESSION_ACTIVITY_LIMIT_DEFAULT` | 50 | domyślna liczba zdarzeń polecenia `activity` | `session/README.md` |
| `DANACO_TOOLS_SESSION_ACTIVITY_LIMIT_MAX` | 500 | limit parametru `limit` polecenia `activity`; wartość wyższa jest obniżana do limitu z notą w pierwszym wierszu | `session/README.md` |
| `DANACO_TOOLS_SESSION_ACTIVITY_LINES_DEFAULT` | 3 | domyślna liczba wierszy dziennika w pulpicie | `session/README.md` |
| `DANACO_TOOLS_SESSION_ACTIVITY_LINES_MAX` | 50 | limit parametru `activity_lines`; wartość wyższa jest obniżana do limitu z notą w wyniku | `session/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_BATCH` | 50 | najwyższa liczba plików jednego wywołania | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_BYTES` | 67108864 (64 MiB) | najwyższy rozmiar jednego pliku w bajtach | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_FILES` | 200 | najwyższa liczba załączników sesji | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_TOTAL_BYTES` | 1073741824 (1 GiB) | najwyższy rozmiar łączny w bajtach | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTENTION_SHOWN` | 3 | liczba pozycji wymagających uwagi w pulpicie | `session/README.md` |
| `DANACO_TOOLS_SESSION_ATTENTION_WINDOW_S` | 1800 | okno błędów zadań w tle w sekundach | `session/README.md` |
| `DANACO_TOOLS_SESSION_AUDIT_BURST_COUNT` | 5 | liczba odmów tworząca serię | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_AUDIT_BURST_WINDOW_S` | 60 | okno serii w sekundach | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_AUDIT_REPEAT_COUNT` | 3 | liczba powtórzeń odrzuconego wywołania | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_EXCLUDE` | node_modules,.venv,venv,__pycache__,.cache,dist,build,target,.next | nazwy katalogów i plików pomijanych, po przecinku | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_FILE_MAX_MB` | 16 | największy plik z treścią w magazynie | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_MAX_FILES` | 50000 | największa liczba plików korzeni | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_MAX_POINTS` | 100 | limit liczby punktów | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_MAX_SIZE_MB` | 2048 | limit rozmiaru treści w magazynie | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_MODE` | turn | `turn` (punkt po każdej turze), `manual` (tylko polecenie `create`), `off` (wyłączone; `create` daje `ERR checkpoint_disabled`) | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_CHECKPOINT_ROOTS` | katalog roboczy | korzenie po dwukropku, gdy brak interfejsu `workspace` | `session/checkpoint/README.md` |
| `DANACO_TOOLS_SESSION_COST_BUDGET_USD` | nieustawiony | budżet sesji w USD | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_COST_CHARS_PER_TOKEN` | 4 | liczba znaków na token w szacunku kosztu narzędzi | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_COST_CONTEXT_MODEL` | model o największym wejściu | model, którego ceną wejścia wycenia się wyniki narzędzi | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_COST_LIMITS` | brak limitów | JSON: `{"session": n, "model": {"<model>": n}, "agent": {"<agent>": n}, "tool": {"<Narzędzie>": n}}` | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_COST_PRICES` | brak cennika | JSON: `{"<model>": {"input": n, "output": n, "cache_read": n, "cache_write": n}}`, ceny w USD za milion tokenów; klucz zakończony `*` jest przedrostkiem, klucz `*` ceną domyślną | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_COST_WARN_RATIO` | 0.8 | część limitu, od której stan to `ostrzeżenie` | `session/operator/README.md` |
| `DANACO_TOOLS_SESSION_ETAG_LEN` | 12 | długość etagu | `session/README.md` |
| `DANACO_TOOLS_SESSION_EXPORT_DIR` | brak | katalog kopii eksportu poza sesją; zapis po zgodzie bramki uprawnień | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEM_REF_MAX` | 200 | największa długość odnośnika wpisu ręcznego w znakach | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEM_TEXT_MAX` | 500 | największa długość treści wpisu ręcznego w znakach | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEMS_PER_CALL` | 50 | największa liczba wpisów ręcznych w jednym wywołaniu | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEMS_SHOWN` | 8 | pozycje sekcji przy `verbosity=verbose` | `session/README.md` |
| `DANACO_TOOLS_SESSION_RECENT_SHOWN` | 5 | ostatnie pozycje w streszczeniu `render` | `session/README.md` |
| `DANACO_TOOLS_SESSION_REPORT_ENABLED` | 1 | wyłączenie narzędzia `Report` (wartość 0) | `session/README.md` |
| `DANACO_TOOLS_SESSION_REPORT_EXPORT_FORMAT` | md | domyślna postać eksportu (zapasowo `DANACO_TOOLS_CORE_REPORT_EXPORT_FORMAT`) | `session/README.md` |
| `DANACO_TOOLS_SESSION_REPORT_MAX_LINES` | 40 | pozycje jednej sekcji w pliku `md` i `html` (0: bez limitu; `json` zawsze pełny) | `session/README.md` |
| `DANACO_TOOLS_SESSION_SESSIONS_DIR` | katalog nadrzędny sesji | katalog sesji dla zakresów `today` i `all` | `session/README.md` |
| `DANACO_TOOLS_SESSION_STATS_TOOLS_SHOWN` | 5 | narzędzia w `stats` | `session/README.md` |
| `DANACO_TOOLS_SESSION_STATUS_ENABLED` | 1 | wyłączenie narzędzia `Status` (wartość 0) | `session/README.md` |
| `DANACO_TOOLS_SESSION_SUMMARY_MAX` | 600 | największa długość streszczenia raportu w znakach; dłuższe jest odrzucane | `session/README.md` |
| `DANACO_TOOLS_SESSION_TITLE_MAX` | 120 | największa długość tytułu raportu w znakach; dłuższy jest odrzucany | `session/README.md` |
| `DANACO_TOOLS_SESSION_WORKSPACE_EXTRA_WRITE` | brak (obowiązują katalog sesji i $TMPDIR) | katalogi zapisu pomocniczego poza korzeniami, rozdzielone dwukropkiem | `session/workspace/README.md` |
| `DANACO_TOOLS_SESSION_WORKSPACE_MAX_ROOTS` | 16 | najwyższa liczba korzeni | `session/workspace/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
