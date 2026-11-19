# Program Files — narzędzia zapisu

| | |
|---|---|
| **Klucz programu** | `files` |
| **Katalog** | `native/files/write` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/files/write/LICENSE` |
| **Rola** | narzędzia zmieniające treść plików: `Write`, `Edit`, `NotebookEdit`; całość zapisu przez warstwę `native/safety` |
| **Obszar sesji** | `$DANACO_SESSION/native/safety/` (migawki, dziennik operacji, plany), `$DANACO_SESSION/native/files/export/` (eksport notebooków) |
| **Opis użycia** | `native/files/write/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `Write` | `Write` (`danaco_write`) | — | `LICENSE` | zbudowane |
| `Edit` | `Edit` (`danaco_edit`) | `edit`, `plan`, `apply` | `LICENSE` | zbudowane |
| `NotebookEdit` | `NotebookEdit` (`danaco_notebook_edit`) | `read`, `replace`, `insert`, `delete`, `move`, `copy`, `clear_outputs`, `normalize`, `export`, `ops`, `apply` | `LICENSE` | zbudowane |

## Polecenia narzędzia `Edit`

Parametr wyboru: `action`; polecenie domyślne: `edit` (wywołanie bez `action` odpowiada wywołaniu MCP).

| Polecenie | Skutek | Parametry |
|---|---|---|
| `edit` | zmiana jednego pliku: zamiana fragmentu, zakres wierszy, wstawienie, cel strukturalny, seria `edits` | `file_path` (wymagany), `old_string`, `new_string`, `replace_all`, `occurrence`, `regex`, `expected_count`, `line_range`, `insert_after`, `insert_before`, `at_line`, `in_lines`, `whitespace`, `on_missing`, `target`, `scope`, `whole_identifier`, `edits`, `intended`, `validate`, `dry_run`, `expect_sha256`, `diff`, `context_lines`, `undo`, `verbosity` |
| `plan` | podgląd zamiany masowej albo zmiany wielu plików; zwraca `plan-N`, wykaz plików, liczbę zmian, próbkę różnic i pozostawione odwołania; niczego nie zapisuje | `file_path`, `files`, `glob`, `path`, pola zmiany jak w `edit`, `edits` (pozycja może mieć `file_path`), `expected_count` (suma zmian), `intended`, `validate`, `verbosity` |
| `apply` | wykonanie planu jedną transakcją | `plan_id` (wymagany), `verbosity` |

## Polecenia narzędzia `NotebookEdit`

Parametr wyboru: `action` (wymagany, jak w MCP).

| Polecenie | Skutek | Tryb |
|---|---|---|
| `read` | zarys komórek albo pełne źródło wskazanych; `find` ze `scope` (`source`, `outputs`) | odczyt |
| `replace` | nowe źródło komórki; z `find` zamiana tekstu w źródłach świadoma składni | od razu; zamiana `find` w wielu komórkach zwraca plan |
| `insert`, `move`, `copy` | nowa komórka, przeniesienie, kopia | od razu |
| `delete` | usunięcie komórek (`cell_id`, `index`, `cell_ids`, `index_range`) | zawsze plan |
| `clear_outputs` | czyszczenie wyjść | jedna komórka od razu; wszystkie komórki zwracają plan |
| `normalize` | identyfikatory i pola nbformat 4 | od razu |
| `export` | skrypt `py` albo `md` w katalogu sesji | odczyt |
| `ops` | lista operacji w jednym zapisie | zawsze plan |
| `apply` | wykonanie planu (`plan_id`) | zapis |

## Zmiany względem MCP

| Element MCP | Stan natywny |
|---|---|
| `save_to` (`Edit`, `NotebookEdit`) | usunięty; pełny wynik zapisuje rdzeń w `$DANACO_SESSION/native/results/work-N.txt` |
| `undo` w `Edit` | zachowany dla zgodności; przyjmuje `op-N` albo `last` i wywołuje warstwę cofania narzędzia `Undo` |
| `whitespace` domyślnie `exact` | domyślnie `normalize` z zachowaniem stylu pliku |
| `validate` domyślnie `warn` | domyślnie `reject` (nowy błąd wycofuje zapis) |
| `NotebookEdit` `view` domyślnie `full` | domyślnie `outline`; `full`, gdy wskazano komórki albo `find` |
| `NotebookEdit` `replace` czyści wyjścia | wyjścia zostają; czyści je `reset_outputs=true` |
| `NotebookEdit` nadaje identyfikatory przy każdym zapisie | wyłącznie `normalize` i nowe komórki; pozostałe polecenia nie zmieniają cudzych komórek |
| `NotebookEdit` `delete`, `ops`, `clear_outputs` wszystkich komórek | dwa kroki: podgląd z `plan_id`, potem `apply` |
| `format` (`markdown`, `compact`) | `text` i `json` |

## Zastosowanie wymagań wspólnych

- Każde wywołanie przechodzi przez `Executor.submit` i działa w tle; narzędzia nie mają parametru oczekiwania.
- Wynik zaczyna się wierszem rozstrzygającym (`OK …`, `plan-N: …`, `!!! ALARM …`, `WYCOFANO …`, `ERR …`); ucinanie i plik pełnego wyniku należą do rdzenia.
- Usługi wstrzykiwane przez integratora: `reads` (rejestr odczytów narzędzia `Read`) i `lsp` (diagnostyka pliku); brak usługi nie zatrzymuje narzędzia.
