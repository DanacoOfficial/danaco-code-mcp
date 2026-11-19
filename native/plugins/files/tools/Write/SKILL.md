---
name: write
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu files"
metadata:
  tool: Write
  plugin: files
  version: "1.1.0"
---

# Write

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `file_path` | string | nie | Ścieżka pliku do zapisu. Domyślnie brak (wymagany, gdy files jest pominięty). |
| `content` | string | nie | Treść do zapisania; wyklucza content_from. Domyślnie brak. |
| `content_from` | string | nie | Ścieżka pliku z treścią do zapisania; wyklucza content. Domyślnie brak. |
| `mode` | `create`, `overwrite`, `append`, `prepend` | nie | Tryb zapisu: create, overwrite, append albo prepend. Domyślnie overwrite. |
| `expect_sha256` | string | nie | Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak. |
| `mkdir_parents` | boolean | nie | Tworzy brakujące katalogi nadrzędne. Domyślnie false. |
| `mode_octal` | string | nie | Prawa pliku w zapisie ósemkowym (0644). Domyślnie prawa istniejącego pliku; nowy plik 0644. |
| `eol` | `keep`, `lf`, `crlf` | nie | Końce wierszy treści: keep, lf albo crlf. Domyślnie keep (CRLF tylko, gdy istniejący plik używa CRLF). |
| `target` | object | nie | Zapis strukturalny: content zastępuje wartość klucza {key}, sekcję {section} albo symbol {symbol} istniejącego pliku, bez podawania całej treści. Domyślnie brak. |
| `files` | array<object> | nie | Wsad plików zapisywanych jedną transakcją (wszystkie albo żaden); pozycja ma pola jak pojedynczy zapis. Domyślnie brak. |
| `skip_if_identical` | boolean | nie | Treść identyczna z plikiem nie tworzy operacji; wartość false jest przyjmowana dla zgodności i nie wymusza zapisu. Domyślnie true. |
| `diff` | `none`, `stat`, `unified` | nie | Różnica w wyniku: none, stat albo unified. Domyślnie stat (unified przy dry_run=true). |
| `validate` | `off`, `warn`, `reject` | nie | Kontrola składni po zapisie (JSON, YAML, TOML, XML, kod): off, warn albo reject (nowy błąd wycofuje zapis). Domyślnie reject. |
| `dry_run` | boolean | nie | Zwraca różnicę, wynik kontroli składni i rozmiar bez zapisu. Domyślnie false. |
| `intended` | array<string> | nie | Elementy spoza celu wymienione w alarmie, potwierdzone jako zamierzone (ścieżka elementu albo plik::ścieżka). Domyślnie brak. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
