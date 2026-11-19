# Plugin session — Sesja

Stan i raport sesji, załączniki, punkty kontrolne, cofanie tur, koszt, dziennik, zasady i przestrzeń robocza.

| | |
|---|---|
| **Nazwa** | `session` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Session` |
| **Programy** | `session` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `Report` | `session` | `render`, `add`, `show`, `stats`, `config`, `activity`, `export` | — |
| `SessionAttach` | `session` | `add`, `list`, `show`, `remove`, `export` | — |
| `SessionAudit` | `session` | `verify`, `extract`, `denials`, `anomalies`, `stats`, `anchor`, `export` | — |
| `SessionCheckpoint` | `session` | `create`, `list`, `show`, `diff`, `restore`, `pin`, `label`, `remove`, `settings` | — |
| `SessionCost` | `session` | `summary`, `breakdown`, `budget`, `timeline`, `export` | — |
| `SessionPolicy` | `session` | `check`, `batch`, `paths`, `rules` | — |
| `SessionRewind` | `session` | `retry`, `change`, `list`, `compare`, `adopt`, `preview` | — |
| `SessionWorkspace` | `session` | `add`, `remove`, `list`, `status`, `set`, `resolve`, `search`, `diff`, `checkpoint` | — |
| `Status` | `session` | — | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_SESSION_ACTIVITY_LIMIT_DEFAULT` | 50 | zdarzenia polecenia `activity` | `session/README.md` |
| `DANACO_TOOLS_SESSION_ACTIVITY_LIMIT_MAX` | 500 | zdarzenia polecenia `activity` | `session/README.md` |
| `DANACO_TOOLS_SESSION_ACTIVITY_LINES_DEFAULT` | 3 | wiersze dziennika w pulpicie | `session/README.md` |
| `DANACO_TOOLS_SESSION_ACTIVITY_LINES_MAX` | 50 | wiersze dziennika w pulpicie | `session/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_BATCH` | 50 | najwyższa liczba plików jednego wywołania | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_BYTES` | 67108864 (64 MiB) | najwyższy rozmiar jednego pliku w bajtach | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_FILES` | 200 | najwyższa liczba załączników sesji | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTACH_MAX_TOTAL_BYTES` | 1073741824 (1 GiB) | najwyższy rozmiar łączny w bajtach | `session/attach/README.md` |
| `DANACO_TOOLS_SESSION_ATTENTION_SHOWN` | 3 | liczba pozycji wymagających uwagi i okno błędów zadań w tle | `session/README.md` |
| `DANACO_TOOLS_SESSION_ATTENTION_WINDOW_S` | 1800 | liczba pozycji wymagających uwagi i okno błędów zadań w tle | `session/README.md` |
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
| `DANACO_TOOLS_SESSION_ITEM_REF_MAX` | 200 | limity wpisów ręcznych | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEM_TEXT_MAX` | 500 | limity wpisów ręcznych | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEMS_PER_CALL` | 50 | limity wpisów ręcznych | `session/README.md` |
| `DANACO_TOOLS_SESSION_ITEMS_SHOWN` | 8 | pozycje sekcji przy `verbosity=verbose` | `session/README.md` |
| `DANACO_TOOLS_SESSION_RECENT_SHOWN` | 5 | ostatnie pozycje w streszczeniu `render` | `session/README.md` |
| `DANACO_TOOLS_SESSION_REPORT_ENABLED` | 1 | wyłączenie narzędzia | `session/README.md` |
| `DANACO_TOOLS_SESSION_REPORT_EXPORT_FORMAT` | md | domyślna postać eksportu (zapasowo `DANACO_TOOLS_CORE_REPORT_EXPORT_FORMAT`) | `session/README.md` |
| `DANACO_TOOLS_SESSION_REPORT_MAX_LINES` | 40 | pozycje jednej sekcji w pliku `md` i `html` (0: bez limitu; `json` zawsze pełny) | `session/README.md` |
| `DANACO_TOOLS_SESSION_SESSIONS_DIR` | katalog nadrzędny sesji | katalog sesji dla zakresów `today` i `all` | `session/README.md` |
| `DANACO_TOOLS_SESSION_STATS_TOOLS_SHOWN` | 5 | narzędzia w `stats` | `session/README.md` |
| `DANACO_TOOLS_SESSION_STATUS_ENABLED` | 1 | wyłączenie narzędzia | `session/README.md` |
| `DANACO_TOOLS_SESSION_SUMMARY_MAX` | 600 | limity wpisów ręcznych | `session/README.md` |
| `DANACO_TOOLS_SESSION_TITLE_MAX` | 120 | limity wpisów ręcznych | `session/README.md` |
| `DANACO_TOOLS_SESSION_WORKSPACE_EXTRA_WRITE` | brak (obowiązują katalog sesji i $TMPDIR) | katalogi zapisu pomocniczego poza korzeniami, rozdzielone dwukropkiem | `session/workspace/README.md` |
| `DANACO_TOOLS_SESSION_WORKSPACE_MAX_ROOTS` | 16 | najwyższa liczba korzeni | `session/workspace/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
