---
name: prompt-query
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu prompt-query"
metadata:
  tool: PromptQuery
  plugin: prompt-query
  version: "1.1.0"
---

# PromptQuery

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `count`).

### `count`

liczba pozycji oczekujących i stan wydawania; dostępne bez roli Operatora

Bez parametrów.

### `list`

wykaz numerowany kolejki i historia pozycji wydanych, pominiętych i usuniętych

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `queue`, `history`, `all` | nie | Zakres: queue (kolejka), history (historia) albo all. Domyślnie all w poleceniu list i queue w poleceniu clear. |

### `show`

pełna treść i metadane pozycji z kolejki albo historii

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |

### `add`

dodaje jedną pozycję (content) albo wiele (contents) na końcu albo od miejsca position

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `content` | string | nie | Treść jednej pozycji. Domyślnie brak. |
| `contents` | array<string> | nie | Treści wielu pozycji w kolejności dodania. Domyślnie brak. |
| `position` | integer | nie | Miejsce docelowe liczone od 1; wartość większa od długości kolejki oznacza koniec. Domyślnie koniec kolejki. |

### `edit`

zmienia treść pozycji oczekującej

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |
| `content` | string | tak | Treść jednej pozycji. Domyślnie brak. |

### `move`

przenosi pozycję na miejsce position

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |
| `position` | integer | tak | Miejsce docelowe liczone od 1; wartość większa od długości kolejki oznacza koniec. Domyślnie koniec kolejki. |

### `first`

przenosi pozycję na początek kolejki

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |

### `last`

przenosi pozycję na koniec kolejki

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |

### `swap`

zamienia miejscami pozycje item i other

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |
| `other` | string | tak | Druga pozycja zamiany: identyfikator prompt-N albo numer kolejny. Domyślnie brak (wymagany). |

### `order`

ustawia całą kolejność od nowa według listy items

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `items` | array<string> | tak | Pozycje: identyfikatory prompt-N albo numery kolejne sprzed zmiany; w poleceniu order pełna nowa kolejność. Domyślnie brak. |

### `remove`

usuwa pozycje z kolejki; wpis pozostaje w historii jako usunięty

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | nie | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |
| `items` | array<string> | nie | Pozycje: identyfikatory prompt-N albo numery kolejne sprzed zmiany; w poleceniu order pełna nowa kolejność. Domyślnie brak. |

### `skip`

pomija pozycję bez wydania; bez item pierwszą w kolejce

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | nie | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |

### `requeue`

wstawia ponownie pozycję z historii jako nową pozycję kolejki

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `item` | string | tak | Pozycja: stały identyfikator prompt-N albo bieżący numer kolejny; w poleceniu skip pominięcie parametru wskazuje pierwszą pozycję. Domyślnie brak. |
| `position` | integer | nie | Miejsce docelowe liczone od 1; wartość większa od długości kolejki oznacza koniec. Domyślnie koniec kolejki. |

### `clear`

czyści kolejkę, historię albo jedno i drugie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `queue`, `history`, `all` | nie | Zakres: queue (kolejka), history (historia) albo all. Domyślnie all w poleceniu list i queue w poleceniu clear. |

### `pause`

wstrzymuje wydawanie; kolejkę nadal można zmieniać

Bez parametrów.

### `resume`

wznawia wydawanie od następnej zakończonej tury

Bez parametrów.

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
