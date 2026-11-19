---
name: programs-run
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu programs"
metadata:
  tool: ProgramsRun
  plugin: programs
  version: "1.1.0"
---

# ProgramsRun

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `command` | string | tak | Polecenie bash wykonywane w $OUTPUT_DIR; pliki wejściowe leżą w $INPUT_DIR. Domyślnie brak (wymagany). |
| `files` | array<string> | nie | Pliki lub katalogi udostępniane w $INPUT_DIR; nazwy muszą być różne. Domyślnie brak plików. |
| `results_dir` | string | nie | Katalog, do którego trafia zawartość $OUTPUT_DIR. Domyślnie nexus-results/<nazwa uruchomienia> w katalogu roboczym. |
| `timeout_s` | integer | nie | Limit czasu polecenia w sekundach. Domyślnie 3600. |
| `keep_work` | boolean | nie | Zostawia katalog roboczy uruchomienia (input i output) po przeniesieniu wyników. Domyślnie false. |
| `expect_files` | array<string> | nie | Wzorce plików (`*`, `**`, `?`), które muszą powstać w results_dir; brak oznacza błąd z wykazem. Domyślnie brak. |
| `replace` | boolean | nie | Zezwala na katalog wyników z zawartością; poprzednia zawartość trafia do kosza sesji (Undo). Domyślnie false. |
| `progress_regex` | string | nie | Wyrażenie regularne wiersza postępu; grupa 1 liczbowa daje procent w zdarzeniach stanu. Domyślnie brak (ostatni wiersz wyjścia). |
| `output` | `auto`, `errors`, `none` | nie | Wyjście polecenia w wyniku: auto (stdout i stderr), errors (wiersze błędów) albo none. Domyślnie auto. |
| `intended` | array<string> | nie | Cele spoza $OUTPUT_DIR wymienione w alarmie, potwierdzone jako zamierzone. Domyślnie brak. |
| `max_mem_mb` | integer | nie | Limit pamięci wirtualnej polecenia w MB, nie większy od limitu Operatora; 0 oznacza limit Operatora. Domyślnie 0. |
| `max_cpu_s` | integer | nie | Limit czasu CPU procesu polecenia w sekundach, nie większy od limitu Operatora; 0 oznacza limit Operatora. Domyślnie 0. |
| `nice` | integer | nie | Obniżenie priorytetu polecenia (nice), nie mniejsze od wartości Operatora. Domyślnie 0. |
| `notify` | `all`, `error`, `none` | nie | Zdarzenie wyniku uruchomionego polecenia: all, error (tylko wynik z błędem) albo none (wynik wyłącznie w pliku sesji i w Work); odrzucenia przed uruchomieniem są doręczane zawsze. Domyślnie all. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
