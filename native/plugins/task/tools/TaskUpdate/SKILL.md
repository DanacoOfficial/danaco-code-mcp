---
name: task-update
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu task"
metadata:
  tool: TaskUpdate
  plugin: task
  version: "1.1.0"
---

# TaskUpdate

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `update`).

### `update`

zmiana pól, statusu i zależności

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `compact`, `json`, `markdown` | nie | Postać wyniku: text (zwarta; compact to ta sama postać), json albo markdown. Domyślnie text. |
| `taskId` | string albo integer | nie | Numer zadania (do 9 cyfr). Domyślnie brak (wymagany, gdy ids i updates są pominięte). |
| `ids` | array<string,integer> | nie | Dodatkowe numery zadań objętych tym samym poleceniem. Domyślnie brak. |
| `status` | `pending`, `in_progress`, `completed`, `blocked`, `cancelled`, `deleted` | nie | Nowy status; deleted nie usuwa od razu, tylko zwraca plan usunięcia do wykonania poleceniem apply. Domyślnie bez zmiany. |
| `subject` | string | nie | Nowy temat (jedno zadanie). Domyślnie bez zmiany. |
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
| `tags` | array<string> | nie | Nowa pełna lista tagów. Domyślnie bez zmiany. |
| `add_tags` | array<string> | nie | Tagi do dopisania. Domyślnie brak. |
| `remove_tags` | array<string> | nie | Tagi do usunięcia. Domyślnie brak. |
| `addBlockedBy` | array<string,integer> | nie | Numery zadań blokujących do dodania. Domyślnie brak. |
| `removeBlockedBy` | array<string,integer> | nie | Numery zadań blokujących do usunięcia. Domyślnie brak. |
| `addBlocks` | array<string,integer> | nie | Numery zadań czekających na to zadanie, do dodania. Domyślnie brak. |
| `removeBlocks` | array<string,integer> | nie | Numery zadań czekających na to zadanie, do usunięcia. Domyślnie brak. |
| `comment` | string | nie | Komentarz do historii zadania. Domyślnie brak. |
| `done_summary` | string | nie | Podsumowanie ukończenia do 300 znaków, widoczne w tablicy i raporcie. Domyślnie brak. |
| `expect_rev` | integer | nie | Oczekiwana rewizja zadania (jedno zadanie); inna rewizja odrzuca zmianę. Domyślnie brak. |
| `updates` | array<object> | nie | Wsad różnych zmian wielu zadań: elementy z taskId albo ids i polami jak w zmianie pojedynczej; wykonywany jako jedna transakcja. Domyślnie brak. |

### `plan`

podgląd usunięcia zadań z identyfikatorem planu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `compact`, `json`, `markdown` | nie | Postać wyniku: text (zwarta; compact to ta sama postać), json albo markdown. Domyślnie text. |
| `taskId` | string albo integer | nie | Numer zadania (do 9 cyfr). Domyślnie brak (wymagany, gdy ids i updates są pominięte). |
| `ids` | array<string,integer> | nie | Dodatkowe numery zadań objętych tym samym poleceniem. Domyślnie brak. |

### `apply`

wykonanie planu usunięcia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `compact`, `json`, `markdown` | nie | Postać wyniku: text (zwarta; compact to ta sama postać), json albo markdown. Domyślnie text. |
| `plan_id` | string | tak | Identyfikator planu z polecenia plan. Domyślnie brak (wymagany). |
| `intended` | array<string,integer> | nie | Numery zadań spoza celu, których zmianę (utratę zależności albo zadania nadrzędnego) potwierdzasz jako zamierzoną. Domyślnie brak. |

### `restore`

przywrócenie zadań z kosza sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `compact`, `json`, `markdown` | nie | Postać wyniku: text (zwarta; compact to ta sama postać), json albo markdown. Domyślnie text. |
| `taskId` | string albo integer | nie | Numer zadania (do 9 cyfr). Domyślnie brak (wymagany, gdy ids i updates są pominięte). |
| `ids` | array<string,integer> | nie | Dodatkowe numery zadań objętych tym samym poleceniem. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
