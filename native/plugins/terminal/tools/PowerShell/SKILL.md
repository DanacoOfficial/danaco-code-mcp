---
name: power-shell
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu terminal"
metadata:
  tool: PowerShell
  plugin: terminal
  version: "1.1.0"
---

# PowerShell

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `command` | string | tak | Polecenie PowerShell do wykonania. Domyślnie brak (wymagany). |
| `cwd` | string | nie | Katalog jednorazowego wykonania; stan sesji terminala pozostaje bez zmian. Domyślnie katalog sesji terminala. |
| `timeout_s` | integer | nie | Limit czasu polecenia w sekundach; po nim polecenie jest zatrzymywane, a wynik niesie stan TIMEOUT. Domyślnie limit Operatora, a bez niego 3600. |
| `timeout` | integer | nie | Limit czasu polecenia w milisekundach (równoważnik timeout_s). Domyślnie limit Operatora, a bez niego 3 600 000. |
| `session_name` | string | nie | Nazwa sesji terminala; inna nazwa daje niezależny stan (katalog, zmienne, funkcje). Domyślnie main. |
| `restart` | boolean | nie | Czyści stan sesji terminala przed poleceniem. Domyślnie false. |
| `stdin` | string | nie | Tekst przekazany poleceniu na standardowe wejście, do 1000000 znaków. Domyślnie brak (wejście zamknięte). |
| `env` | object | nie | Dodatkowe zmienne środowiska {nazwa: wartość} z listy dozwolonej Operatora (DANACO_SESSION, TMPDIR); bez poświadczeń; stan sesji pozostaje bez zmian. Domyślnie brak. |
| `max_output_chars` | integer | nie | Najwyższa liczba znaków wyniku w kontekście (równoważnik max_chars). Domyślnie 1000. |
| `tail` | boolean | nie | Zwraca koniec wyjścia; równoważne output=tail, gdy output jest pominięty. Domyślnie false. |
| `merge_stderr` | boolean | nie | Zapisuje stderr razem ze stdout w kolejności zdarzeń. Domyślnie false. |
| `description` | string | nie | Krótki opis polecenia; służy jako label, gdy label jest pominięty. Domyślnie brak. |
| `label` | string | nie | Etykieta zadania widoczna w wykazie zadań i w zdarzeniach stanu. Domyślnie początek description. |
| `output` | `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | nie | Tryb wyjścia w wyniku: auto (koniec wyjścia, a przy błędzie wiersze błędów z otoczeniem), head_tail, head, tail, stderr, errors, summary (sam wiersz stanu z licznikami) albo none. Domyślnie auto. |
| `output_filter` | string | nie | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze, a wiersz stanu liczbę trafień. Domyślnie brak. |
| `filter_context` | integer | nie | Liczba wierszy otoczenia wokół trafień output_filter. Domyślnie 0. |
| `dedupe_lines` | boolean | nie | Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true. |
| `quiet_on_success` | boolean | nie | Przy kodzie wyjścia 0 zwraca sam wiersz stanu. Domyślnie true dla poleceń budowania i instalacji z listy Operatora, w pozostałych false. |
| `max_mem_mb` | integer | nie | Limit pamięci wirtualnej polecenia w MB, nie większy od limitu Operatora; 0 oznacza limit Operatora. Domyślnie 0. |
| `max_cpu_s` | integer | nie | Limit czasu CPU polecenia w sekundach, nie większy od limitu Operatora; 0 oznacza limit Operatora. Domyślnie 0. |
| `nice` | integer | nie | Obniżenie priorytetu polecenia (nice), nie mniejsze od wartości Operatora. Domyślnie 0. |
| `progress_regex` | string | nie | Wyrażenie regularne z grupą 1 liczbową, przykład: (\d+)%; ostatnie trafienie daje procent postępu w zdarzeniach stanu długiego zadania. Domyślnie wartość DANACO_TOOLS_TERMINAL_PROGRESS_REGEX (pusta: postępem jest ostatni wiersz wyjścia). |
| `summary_regex` | string albo array | nie | Wyrażenia regularne, których ostatnie trafienia trafiają do wiersza stanu, przykład: ["\\d+ pass", "\\d+ fail"]. Domyślnie brak. |
| `intended` | array<string> | nie | Cele nadpisania albo porzucenia zmian wymienione w alarmie strażnicy, potwierdzone jako zamierzone; ich stan sprzed polecenia trafia do migawki cofanej przez Undo. Domyślnie brak. |
| `notify` | `exit`, `error`, `none` | nie | Zdarzenie końcowe polecenia: exit (zawsze), error (tylko wynik inny niż powodzenie) albo none (bez zdarzenia końcowego; wynik zostaje w pliku sesji i w wykazie Work). Odrzucenie, alarm strażnicy oraz zdarzenia timera długiego zadania przychodzą zawsze. Domyślnie wartość DANACO_TOOLS_TERMINAL_NOTIFY (exit). |
| `timer_interval_s` | integer | nie | Okres zdarzeń stanu tego polecenia w sekundach po przekroczeniu progu długiego zadania, w granicach ustawionych przez Operatora (domyślnie od 10 do 600). Domyślnie okres Operatora (60). |
| `changed_files` | boolean | nie | Dodaje wykaz plików repozytorium git zmienionych przez polecenie. Domyślnie wartość DANACO_TOOLS_TERMINAL_CHANGED_FILES (false). |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (sam wiersz stanu przy powodzeniu), normal albo verbose (dodatkowo ścieżki plików wyjścia). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json (dane strukturalne). Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól danych strukturalnych do zwrócenia zamiast pełnego wyniku. Domyślnie wszystkie. |
| `on_error` | `continue`, `stop` | nie | Wartość $ErrorActionPreference: continue (błąd niekończący nie przerywa polecenia) albo stop (pierwszy błąd przerywa). Domyślnie continue. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
