---
name: work
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu terminal"
metadata:
  tool: Work
  plugin: terminal
  version: "1.1.0"
---

# Work

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `list`

wykaz zadań, jeden wiersz na zadanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `state` | `all`, `running`, `queued`, `finished` | nie | Zawężenie wykazu do stanu: all, running, queued albo finished. Domyślnie all. |
| `tool` | string | nie | Nazwa narzędzia zawężająca zadania, na przykład Bash. Domyślnie wszystkie narzędzia. |
| `limit` | integer | nie | Najwyższa liczba wierszy wykazu. Domyślnie 30. |
| `cursor` | string | nie | Wartość cursor= z poprzedniego wyniku: dalsza część wykazu albo nowe wyjście zadania. Domyślnie od początku. |

### `status`

stan zadania z postępem i końcem wyjścia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |
| `work_ids` | array<string> | nie | Wiele zadań w jednym wywołaniu (work-N). Domyślnie brak. |
| `progress_regex` | string | nie | Wyrażenie regularne z grupą 1 liczbową, przykład: (\d+)%; ostatnie trafienie w wyjściu daje procent w wierszu stanu. Domyślnie ustawienie Operatora (brak). |

### `output`

nowe wyjście zadania od cursor

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |
| `cursor` | string | nie | Wartość cursor= z poprzedniego wyniku: dalsza część wykazu albo nowe wyjście zadania. Domyślnie od początku. |
| `progress_regex` | string | nie | Wyrażenie regularne z grupą 1 liczbową, przykład: (\d+)%; ostatnie trafienie w wyjściu daje procent w wierszu stanu. Domyślnie ustawienie Operatora (brak). |
| `output` | `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | nie | Tryb wyjścia: auto, head_tail, head, tail, stderr, errors, summary albo none. Domyślnie auto. |
| `output_filter` | string | nie | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak. |
| `filter_context` | integer | nie | Liczba wierszy kontekstu wokół trafień output_filter. Domyślnie 0. |
| `dedupe_lines` | boolean | nie | Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true. |
| `max_output_chars` | integer | nie | Najwyższa liczba znaków wyniku w kontekście; pełny wynik jest w pliku sesji. Domyślnie 1000. |

### `result`

ponowne doręczenie zapisanego wyniku z innym limitem, trybem albo filtrem

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |
| `output` | `auto`, `head_tail`, `head`, `tail`, `stderr`, `errors`, `summary`, `none` | nie | Tryb wyjścia: auto, head_tail, head, tail, stderr, errors, summary albo none. Domyślnie auto. |
| `output_filter` | string | nie | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak. |
| `filter_context` | integer | nie | Liczba wierszy kontekstu wokół trafień output_filter. Domyślnie 0. |
| `dedupe_lines` | boolean | nie | Zwija kolejne identyczne wiersze do postaci wiersz (×N). Domyślnie true. |
| `max_output_chars` | integer | nie | Najwyższa liczba znaków wyniku w kontekście; pełny wynik jest w pliku sesji. Domyślnie 1000. |

### `stop`

zatrzymanie zadania, wielu zadań, zadań narzędzia albo wszystkich

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |
| `work_ids` | array<string> | nie | Wiele zadań w jednym wywołaniu (work-N). Domyślnie brak. |
| `tool` | string | nie | Nazwa narzędzia zawężająca zadania, na przykład Bash. Domyślnie wszystkie narzędzia. |
| `all` | boolean | nie | Obejmuje wszystkie zadania niezakończone. Domyślnie false. |
| `signal` | `TERM`, `INT`, `HUP`, `KILL` | nie | Sygnał dla grup procesów zadania: TERM, INT, HUP albo KILL. Domyślnie TERM. |
| `grace_s` | number | nie | Sekundy zwłoki przed wymuszeniem zakończenia. Domyślnie 5 (dla TERM karencja rdzenia). |

### `rerun`

ponowienie wywołania jako nowe zadanie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | tak | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |

### `purge`

usunięcie zakończonych zadań do kosza sesji: podgląd, potem plan_id

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `plan_id` | string | nie | Identyfikator planu z podglądu; wykonuje usunięcie. Domyślnie brak (podgląd). |
| `work_ids` | array<string> | nie | Wiele zadań w jednym wywołaniu (work-N). Domyślnie brak. |
| `tool` | string | nie | Nazwa narzędzia zawężająca zadania, na przykład Bash. Domyślnie wszystkie narzędzia. |
| `older_than_s` | integer | nie | Najmniejszy wiek zakończonego zadania w sekundach. Domyślnie 0. |

### `sessions`

sesje terminala: nazwa, PID, zajętość, zadanie, katalog

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |

### `timers`

timery długich zadań; próg i okres zmienia Operator

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `tool` | string | nie | Nazwa narzędzia zawężająca zadania, na przykład Bash. Domyślnie wszystkie narzędzia. |
| `threshold_s` | integer | nie | Nowy próg rejestracji timera w sekundach; wymaga zgody Operatora. Domyślnie bez zmiany. |
| `interval_s` | integer | nie | Nowy okres zdarzeń stanu w sekundach; wymaga zgody Operatora. Domyślnie bez zmiany. |

### `pause`

wstrzymanie startu zadań z kolejki; z work_id albo all także procesów (Operator)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |
| `all` | boolean | nie | Obejmuje wszystkie zadania niezakończone. Domyślnie false. |

### `resume`

wznowienie kolejki i wstrzymanych procesów (Operator)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | nie | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |

### `limits`

limity równoległości i priorytety; zmiana wymaga zgody Operatora

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `parallel` | integer | nie | Nowy limit zadań działających równocześnie. Domyślnie bez zmiany. |
| `queue_max` | integer | nie | Nowa pojemność kolejki zadań. Domyślnie bez zmiany. |
| `tool` | string | nie | Nazwa narzędzia zawężająca zadania, na przykład Bash. Domyślnie wszystkie narzędzia. |
| `tool_parallel` | integer | nie | Nowy limit równoległości narzędzia wskazanego w tool. Domyślnie bez zmiany. |
| `tool_priority` | integer | nie | Nowy priorytet startu zadań narzędzia wskazanego w tool. Domyślnie bez zmiany. |

### `priority`

priorytet zadania oczekującego w kolejce (Operator)

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet, normal albo verbose. Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text albo json. Domyślnie text. |
| `fields` | array<string> | nie | Nazwy pól wyniku do zwrócenia; reszta pomijana. Domyślnie wszystkie. |
| `work_id` | string | tak | Identyfikator zadania w formacie work-N. Domyślnie ostatnie zadanie w tle; stop, rerun, priority wymagają wartości. |
| `priority` | integer | tak | Priorytet zadania; wyższy startuje wcześniej. Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
