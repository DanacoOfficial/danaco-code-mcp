---
name: cron-create
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu cron"
metadata:
  tool: CronCreate
  plugin: cron
  version: "1.1.0"
---

# CronCreate

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `create`).

### `create`

tworzy zadanie i zwraca wiersz: identyfikator, harmonogram, następny termin

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `schedule` | string | nie | Wyrażenie cron z pięcioma polami (minuta godzina dzień miesiąc dzień_tygodnia) albo interwał (every 10m, 30s, 2h, 1d); wyklucza at. Domyślnie brak. |
| `at` | string | nie | Jednorazowe uruchomienie: czas względny (10m, 2h, 1d) albo data ISO 8601; wyklucza schedule. Domyślnie brak. |
| `command` | string | nie | Polecenie bash uruchamiane w terminie; wyklucza message. Domyślnie brak. |
| `message` | string | nie | Przypomnienie doręczane do kontekstu w terminie i dopisywane do inbox.jsonl sesji; wyklucza command. Domyślnie brak. |
| `confirm_command` | boolean | nie | Jawna zgoda na polecenie wykonywane cyklicznie bez ponownego pytania o zgodę (wymagana z command). Domyślnie false. |
| `intended` | array<string> | nie | Identyfikatory wzorców zmiany albo usuwania plików wymienione w alarmie, uznane za zamierzone. Domyślnie brak. |
| `timeout_s` | integer | nie | Limit czasu jednego uruchomienia polecenia w sekundach. Domyślnie 900. |
| `cwd` | string | nie | Katalog roboczy polecenia. Domyślnie katalog roboczy sesji. |
| `max_runs` | integer | nie | Liczba uruchomień terminowych, po której zadanie się kończy. Domyślnie bez limitu. |
| `expires` | string | nie | Wygaśnięcie: czas względny (2h, 1d) albo data ISO 8601. Domyślnie bez wygaśnięcia. |
| `name` | string | nie | Krótka nazwa zadania w wykazie. Domyślnie brak. |
| `deliver` | `always`, `error`, `change`, `none` | nie | Które uruchomienia terminowe są doręczane do kontekstu: always (każde), error (tylko nieudane), change (tylko gdy wynik różni się od poprzedniego), none (żadne; stan pokazuje CronList). Przypomnienie wycisza wyłącznie none. Domyślnie always. |
| `run_max_chars` | integer | nie | Limit znaków wyniku każdego uruchomienia terminowego w kontekście. Domyślnie limit wspólny (1000). |
| `overlap` | `skip`, `queue` | nie | Termin w czasie trwania poprzedniego uruchomienia: skip (pominięcie) albo queue (jedno uruchomienie zaraz po zakończeniu). Domyślnie skip. |
| `run_now` | boolean | nie | Zleca dodatkowe uruchomienie zaraz po utworzeniu, poza terminami i limitem max_runs; jego wynik jest doręczany osobno. Domyślnie false. |

### `run`

uruchamia istniejące zadanie od razu, poza terminami i limitem max_runs; wynik jest doręczany zawsze

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `id` | string | tak | Identyfikator zadania (cron-N). Domyślnie brak (wymagany). |

### `tick`

termin zadania zgłaszany przez zegar harmonogramu; poza terminem niczego nie uruchamia (do uruchomienia ręcznego służy run)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (identyfikator i stan), normal albo verbose (z akcją i limitami). Domyślnie normal. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia w postaci pole=wartość. Domyślnie wiersz zwięzły. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `id` | string | tak | Identyfikator zadania (cron-N). Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
