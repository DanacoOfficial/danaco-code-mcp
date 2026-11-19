---
name: task-list
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu task"
metadata:
  tool: TaskList
  plugin: task
  version: "1.1.0"
---

# TaskList

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `status` | `pending`, `in_progress`, `completed`, `blocked`, `cancelled`, `open`, `all` | nie | Filtr statusu: wartość statusu, open (pending, in_progress, blocked) albo all. Domyślnie all. |
| `owner` | string albo integer | nie | Filtr po przypisaniu zadania: numer agenta albo nazwa adresata. Domyślnie brak. |
| `tag` | string | nie | Filtr tagu: dokładna nazwa tagu. Domyślnie brak. |
| `view` | `summary`, `list`, `board`, `tree`, `timeline`, `trash` | nie | Widok: summary, list, board, tree, timeline albo trash (zadania usunięte, do przywrócenia przez TaskUpdate action=restore). Domyślnie summary. |
| `ready` | boolean | nie | Zwraca tylko zadania pending bez otwartych zadań blokujących. Domyślnie false. |
| `include_done` | boolean | nie | Pokazuje także zadania zamknięte ponad 7 dni temu. Domyślnie false. |
| `sort` | `priority`, `updated`, `created`, `id` | nie | Sortowanie: priority, updated, created albo id. Domyślnie id. |
| `order` | `asc`, `desc` | nie | Kierunek sortowania: asc albo desc. Domyślnie asc. |
| `group_by` | `status`, `owner`, `tag`, `priority` | nie | Grupowanie widoku list: status, przypisanie, tag albo priority. Domyślnie brak. |
| `search` | string | nie | Tekst szukany w temacie, opisie i tagach (bez wielkości liter). Domyślnie brak. |
| `overdue` | boolean | nie | Zwraca tylko otwarte zadania po terminie due. Domyślnie false. |
| `changed_since` | integer | nie | Zwraca zadania zmienione po rewizji magazynu (liczba z r12 w wyniku). Domyślnie brak. |
| `limit` | integer | nie | Rozmiar strony widoku list albo liczba zadań gotowych w summary; 0 oznacza brak podziału. Domyślnie 0. |
| `offset` | integer | nie | Liczba pominiętych zadań widoku list. Domyślnie 0. |
| `cursor` | string | nie | Wskaźnik kolejnej strony widoku list z wiersza „dalej”. Domyślnie brak. |
| `next` | boolean | nie | Zwraca jedno zadanie do podjęcia teraz (priorytet, termin, liczba odblokowanych zadań) z uzasadnieniem. Domyślnie false. |
| `critical_path` | boolean | nie | Zwraca najdłuższy łańcuch zależności otwartych zadań z sumą estimate_min. Domyślnie false. |
| `fields` | array<string> | nie | Nazwy pól zwracanych dla każdego zadania zamiast wiersza. Domyślnie wiersz zadania. |
| `unchanged_since` | string | nie | Rewizja magazynu z poprzedniego wyniku (r12); zgodna zwraca samo potwierdzenie braku zmian bez renderowania. Domyślnie brak. |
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
