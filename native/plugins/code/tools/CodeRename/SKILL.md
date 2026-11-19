---
name: code-rename
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu code"
metadata:
  tool: CodeRename
  plugin: code
  version: "1.1.0"
---

# CodeRename

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `plan`).

### `plan`

podgląd zmiany nazwy z identyfikatorem planu; niczego nie zapisuje

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file` | string | tak | Plik kodu z symbolem. Domyślnie brak (wymagany). |
| `new_name` | string | tak | Nowa nazwa symbolu. Domyślnie brak (wymagany). |
| `symbol` | string | nie | Nazwa albo ścieżka kwalifikowana symbolu (Klasa.metoda); narzędzie samo wyznacza pozycję. Domyślnie brak (wtedy wymagane line i column). |
| `line` | integer | nie | Wiersz symbolu od 1, gdy nie podano symbol. Domyślnie brak. |
| `column` | integer | nie | Kolumna symbolu od 1, gdy nie podano symbol. Domyślnie 1. |
| `root` | string | nie | Korzeń projektu. Domyślnie najbliższy katalog ze znacznikiem projektu. |
| `scope` | array<string> | nie | Katalogi i pliki zakresu; zmiana pliku spoza zakresu wymaga potwierdzenia. Domyślnie korzeń projektu. |
| `analysis` | `auto`, `semantic`, `text` | nie | Sposób wyznaczenia odwołań: semantic (tylko serwer języka), text (cały identyfikator w kodzie), auto (serwer języka, a bez niego text). Domyślnie auto. |
| `include_comments` | boolean | nie | Zamienia nazwę także w komentarzach plików tej samej rodziny języka. Domyślnie false. |
| `include_strings` | boolean | nie | Zamienia nazwę także w napisach plików tej samej rodziny języka. Domyślnie false. |
| `diff_lines` | integer | nie | Liczba wierszy próbki różnic w podglądzie; pełna różnica trafia do pliku sesji. Domyślnie 30. |
| `timeout_s` | number | nie | Limit pracy serwera języka w sekundach; po limicie obowiązuje analysis. Domyślnie 20. |

### `apply`

wykonuje plan zmiany nazwy jedną operacją z kontrolą po zapisie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `plan_id` | string | tak | Identyfikator planu z podglądu. Domyślnie brak (wymagany). |
| `intended` | array<string> | nie | Elementy z alarmu potwierdzone jako zamierzone (pliki poza zakresem, kolizje nazw, inne definicje, zmiany inne niż nazwa). Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
