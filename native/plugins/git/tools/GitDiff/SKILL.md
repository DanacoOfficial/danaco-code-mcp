---
name: git-diff
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu git"
metadata:
  tool: GitDiff
  plugin: git
  version: "1.1.0"
---

# GitDiff

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `staged` | boolean | nie | Różnica indeksu (zmiany zaindeksowane). Domyślnie false. |
| `base` | string | nie | Rewizja wyjściowa. Domyślnie brak. |
| `target` | string | nie | Rewizja docelowa (wymaga base). Domyślnie brak. |
| `stat` | boolean | nie | Tylko zestawienie zmian zamiast fragmentów. Domyślnie false. |
| `context` | integer | nie | Liczba wierszy kontekstu. Domyślnie 3. |
| `function_context` | boolean | nie | Rozszerza fragmenty do całych funkcji. Domyślnie false. |
| `symbol` | string | nie | Nazwa albo ścieżka elementu (funkcja, klasa, klucz); zostają fragmenty w jego granicach wyznaczonych w nowej stronie różnicy (rewizja target, indeks albo plik roboczy), wymaga jednego pliku w paths. Domyślnie brak. |
| `word_diff` | boolean | nie | Różnica na poziomie słów ([-stare-]{+nowe+}) dla dokumentów i długich wierszy; suma liczy zmienione segmenty słów. Domyślnie false. |
| `ignore_whitespace` | boolean | nie | Pomija zmiany samych białych znaków. Domyślnie false. |
| `ignore_moved` | boolean | nie | Bloki przeniesione oznacza jednym wierszem zamiast wypisywać je dwa razy. Domyślnie false. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
