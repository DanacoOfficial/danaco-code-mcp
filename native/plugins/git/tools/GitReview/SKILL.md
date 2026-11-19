---
name: git-review
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu git"
metadata:
  tool: GitReview
  plugin: git
  version: "1.1.0"
---

# GitReview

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
| `scope` | `all`, `staged`, `working` | nie | Zakres zmian: all (HEAD do stanu roboczego z plikami nieśledzonymi), staged (indeks) albo working (zmiany nieindeksowane). Domyślnie all. |
| `base` | string | nie | Rewizja wyjściowa; kontrola różnicy rewizji zamiast zmian roboczych. Domyślnie brak. |
| `target` | string | nie | Rewizja docelowa (wymaga base). Domyślnie brak. |
| `message` | string | nie | Komunikat planowanej rewizji do sprawdzenia formatu. Domyślnie brak. |
| `write_scope` | array<string> | nie | Katalogi i pliki dozwolonego zakresu zapisu; plik spoza zakresu blokuje. Domyślnie zakres z ustawień Operatora (bez ustawienia brak kontroli). |
| `checks` | array<string> | nie | Wykonywane kontrole. Domyślnie wszystkie. |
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
