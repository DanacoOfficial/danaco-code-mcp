---
name: task-create
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu task"
metadata:
  tool: TaskCreate
  plugin: task
  version: "1.1.0"
---

# TaskCreate

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `subject` | string | nie | Temat zadania; z parametrem template przedrostek tematów szablonu. Domyślnie brak (wymagany, gdy tasks i template są pominięte). |
| `description` | string | nie | Opis zadania: zakres i kontekst. Domyślnie brak. |
| `activeForm` | string | nie | Forma czynna tematu do paska postępu (Piszę testy); pusty napis usuwa. Domyślnie brak. |
| `priority` | `low`, `normal`, `high`, `urgent` | nie | Priorytet: low, normal, high albo urgent. Domyślnie normal przy tworzeniu, bez zmiany przy zmianie. |
| `owner` | string albo integer | nie | Przypisanie zadania: numer agenta albo nazwa adresata; pusty napis usuwa przypisanie. Domyślnie brak. |
| `metadata` | object | nie | Dane dodatkowe (obiekt JSON) do 8192 znaków; w zmianie klucze są scalane, a null usuwa klucz. Domyślnie brak. |
| `done_when` | string albo object | nie | Kryterium ukończenia: tekst albo postać sprawdzalna {command, expect_exit} lub {evidence}; postać sprawdzalna wymaga aktualnego dowodu przy zamknięciu zadania; pusty napis usuwa. Domyślnie brak. |
| `due` | string | nie | Termin RRRR-MM-DD albo RRRR-MM-DDTGG:MM; pusty napis usuwa. Domyślnie brak. |
| `estimate_min` | integer | nie | Szacunek pracy w minutach. Domyślnie brak. |
| `parent_id` | string albo integer | nie | Numer zadania nadrzędnego (widok tree), we wsadzie także ref; pusty napis usuwa. Domyślnie brak. |
| `progress` | integer | nie | Postęp zadania w procentach, 0–100; 100 nie zmienia statusu. Domyślnie brak. |
| `write_scope` | array<string> | nie | Ścieżki, które wykonawca zadania może zmieniać (dane dla TaskDispatch); pusta lista usuwa. Domyślnie brak. |
| `budget` | object | nie | Budżet wykonawcy zadania {tokens, minutes, cost} (dane dla TaskDispatch); pusty obiekt usuwa. Domyślnie brak. |
| `work_ids` | array<string> | nie | Zadania w tle powiązane z zadaniem (work-N), pokazywane przez TaskGet with_work; pusta lista usuwa. Domyślnie brak. |
| `status` | `pending`, `in_progress`, `completed`, `blocked`, `cancelled` | nie | Status początkowy zadania. Domyślnie pending. |
| `tags` | array<string> | nie | Tagi zadania (najwyżej 20; litery, cyfry, . : / # + @ -). Domyślnie brak. |
| `blockedBy` | array<string,integer> | nie | Numery zadań blokujących albo ref z wsadu (to zadanie czeka na ich zamknięcie). Domyślnie brak. |
| `blocks` | array<string,integer> | nie | Numery zadań albo ref z wsadu czekających na zamknięcie tego zadania. Domyślnie brak. |
| `ref` | string | nie | Lokalna nazwa zadania we wsadzie (litera, potem litery, cyfry, _ . -). Domyślnie brak. |
| `tasks` | array<object> | nie | Wsad do 200 zadań z polami jak w trybie pojedynczym. Domyślnie brak. |
| `dedupe` | boolean | nie | Zwraca istniejące otwarte zadanie o tym samym temacie zamiast kopii. Domyślnie false (ustawienie DANACO_TOOLS_TASKS_DEDUPE). |
| `template` | string | nie | Nazwa szablonu wsadu: change (zmiana, testy, przegląd), bugfix albo szablon zapisany w sesji; pozostałe pola wywołania są wartościami domyślnymi zadań. Domyślnie brak. |
| `save_template` | string | nie | Zapisuje wsad tasks jako szablon sesji o tej nazwie i tworzy zadania. Domyślnie brak. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `compact`, `json`, `markdown` | nie | Postać wyniku: text (zwarta; compact to ta sama postać), json albo markdown. Domyślnie text. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
