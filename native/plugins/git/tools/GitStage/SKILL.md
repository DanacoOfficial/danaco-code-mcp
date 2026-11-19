---
name: git-stage
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu git"
metadata:
  tool: GitStage
  plugin: git
  version: "1.1.0"
---

# GitStage

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `list`

wykaz zmian z identyfikatorami fragmentów

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `staged` | boolean | nie | Wykaz fragmentów indeksu (do polecenia unstage) zamiast zmian roboczych. Domyślnie false. |

### `add`

dodaje do indeksu ścieżki albo fragmenty

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `hunks` | array<string> | nie | Fragmenty zmian w postaci plik#numer albo plik#numer:odcisk z polecenia list; dopisek @3-5,8 zawęża fragment do wierszy zmian o tych pozycjach (numery z list verbosity=verbose). Domyślnie brak. |

### `unstage`

zdejmuje z indeksu ścieżki albo fragmenty; pliki robocze bez zmian

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `hunks` | array<string> | nie | Fragmenty zmian w postaci plik#numer albo plik#numer:odcisk z polecenia list; dopisek @3-5,8 zawęża fragment do wierszy zmian o tych pozycjach (numery z list verbosity=verbose). Domyślnie brak. |

### `stash_push`

odkłada zmiany robocze do schowka

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `message` | string | nie | Opis wpisu schowka. Domyślnie „schowek sesji”. |
| `include_untracked` | boolean | nie | Odkłada także pliki nieśledzone. Domyślnie true. |

### `stash_list`

wykaz wpisów schowka

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |

### `stash_apply`

stosuje wpis schowka; wpis pozostaje, chyba że drop=true

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `stash` | string | nie | Wpis schowka w postaci stash@{N} albo skrót rewizji wpisu (także z kosza odwołań). Domyślnie stash@{0}. |
| `drop` | boolean | nie | Po udanym zastosowaniu usuwa wpis ze schowka; kopia zostaje w koszu odwołań. Domyślnie false. |

### `stash_drop`

usuwa wpis schowka: bez plan_id podgląd, z plan_id wykonanie; kopia zostaje w koszu odwołań

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `stash` | string | nie | Wpis schowka w postaci stash@{N} albo skrót rewizji wpisu (także z kosza odwołań). Domyślnie stash@{0}. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |

### `restore`

odrzuca zmiany robocze ścieżek albo fragmentów: bez plan_id podgląd, z plan_id wykonanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `repo` | string | nie | Katalog w repozytorium git (także podkatalog). Domyślnie katalog roboczy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych do zwrócenia; podanie pól daje wynik json zawężony do nich. Domyślnie brak (wynik według format). |
| `paths` | array<string> | nie | Ścieżki zawężające wynik (względem repozytorium albo bezwzględne). Domyślnie całe repozytorium. |
| `hunks` | array<string> | nie | Fragmenty zmian w postaci plik#numer albo plik#numer:odcisk z polecenia list; dopisek @3-5,8 zawęża fragment do wierszy zmian o tych pozycjach (numery z list verbosity=verbose). Domyślnie brak. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje zaplanowaną operację. Domyślnie brak (podgląd). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
