---
name: git-log
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu git"
metadata:
  tool: GitLog
  plugin: git
  version: "1.1.0"
---

# GitLog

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
| `range` | string | nie | Rewizja lub zakres (a..b). Domyślnie HEAD. |
| `author` | string | nie | Filtr autora (wyrażenie regularne). Domyślnie brak. |
| `since` | string | nie | Rewizje od daty (2026-11-01, „2 weeks ago”). Domyślnie brak. |
| `until` | string | nie | Rewizje do daty. Domyślnie brak. |
| `grep` | string | nie | Filtr komunikatu (wyrażenie regularne). Domyślnie brak. |
| `pickaxe` | string | nie | Rewizje zmieniające liczbę wystąpień podanego napisu w treści plików. Domyślnie brak. |
| `regex` | string | nie | Rewizje, których zmienione wiersze pasują do wyrażenia regularnego. Domyślnie brak. |
| `follow` | boolean | nie | Śledzi historię jednego pliku przez zmiany nazwy. Domyślnie false. |
| `symbol` | string | nie | Nazwa albo ścieżka elementu (funkcja, klasa, klucz): historia rewizji zmieniających jego wiersze; wymaga jednego pliku w paths, wyklucza follow i stat. Domyślnie brak. |
| `stat` | boolean | nie | Dodaje liczbę plików i wierszy każdej rewizji. Domyślnie false. |
| `group_by` | `type`, `author`, `day` | nie | Liczniki zamiast listy: type (typ Conventional Commits), author albo day. Domyślnie brak. |
| `max_count` | integer | nie | Liczba rewizji. Domyślnie 30. |
| `skip` | integer | nie | Liczba pomijanych rewizji (strona). Domyślnie 0. |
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
