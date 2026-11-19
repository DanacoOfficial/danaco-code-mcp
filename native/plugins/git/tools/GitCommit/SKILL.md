---
name: git-commit
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu git"
metadata:
  tool: GitCommit
  plugin: git
  version: "1.1.0"
---

# GitCommit

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `message` | string | nie | Komunikat rewizji (Conventional Commits: typ(zakres): temat). Domyślnie brak (wymagany poza wykonaniem planu). |
| `files` | array<string> | nie | Jawna lista plików i katalogów rewizji; wyklucza all. Domyślnie brak. |
| `all` | boolean | nie | Rewizja wszystkich zmian (także plików nieśledzonych) w dwóch krokach; wyklucza files. Domyślnie false. |
| `amend` | boolean | nie | Poprawia ostatnią rewizję; wyłącznie utworzoną w tej sesji i nieobecną w repozytorium zdalnym. Domyślnie false. |
| `signoff` | boolean | nie | Dopisuje stopkę Signed-off-by. Domyślnie true. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |
| `intended` | array<string> | nie | Elementy z alarmu potwierdzone jako zamierzone. Domyślnie brak. |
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
