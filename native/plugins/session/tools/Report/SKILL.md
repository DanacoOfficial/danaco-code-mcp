---
name: report
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: Report
  plugin: session
  version: "1.1.0"
---

# Report

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `render`).

### `render`

zapisuje raport do pliku report.md w katalogu sesji i zwraca streszczenie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |
| `title` | string | nie | Tytuł raportu zapisywany przed wykonaniem polecenia. Domyślnie bez zmiany. |
| `summary` | string | nie | Streszczenie raportu zapisywane przed wykonaniem polecenia. Domyślnie bez zmiany. |
| `items` | array<object> | nie | Wpisy raportu {kind: done, problem, decision albo next; text; ref opcjonalny}; ref równy identyfikatorowi dowodu wiąże wpis z dowodem. Domyślnie brak. |
| `unchanged_since` | string | nie | Dla render: etag poprzedniego raportu; zgodny daje potwierdzenie braku zmian. Domyślnie brak. |

### `add`

dopisuje wpisy ręczne, tytuł i streszczenie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |
| `title` | string | nie | Tytuł raportu zapisywany przed wykonaniem polecenia. Domyślnie bez zmiany. |
| `summary` | string | nie | Streszczenie raportu zapisywane przed wykonaniem polecenia. Domyślnie bez zmiany. |
| `items` | array<object> | nie | Wpisy raportu {kind: done, problem, decision albo next; text; ref opcjonalny}; ref równy identyfikatorowi dowodu wiąże wpis z dowodem. Domyślnie brak. |

### `show`

zwraca wpisy ręczne

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |

### `stats`

liczniki zdarzeń oraz czas i znaki na narzędzie

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |

### `config`

zmienne Operatora programu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |

### `activity`

zdarzenia dziennika aktywności od najnowszego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |
| `statuses` | array<string> | nie | Dla activity: stany zdarzeń do pokazania (ok, error, denied, rejected, running, stopped, lost; limit oznacza wynik ucięty, exited kod wyjścia różny od zera). Domyślnie wszystkie. |
| `tools` | array<string> | nie | Dla activity: nazwy narzędzi (np. Read, Bash); najwyżej 30. Domyślnie wszystkie. |
| `limit` | integer | nie | Dla activity: liczba ostatnich zdarzeń; górną granicę ustawia Operator (500). Domyślnie 50. |
| `cursor` | string | nie | Dla activity: kursor starszych zdarzeń z pierwszego wiersza poprzedniej strony. Domyślnie brak. |

### `export`

zapisuje raport do pliku md, html albo json w katalogu sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `session`, `today`, `all` | nie | Zakres danych: session, today albo all. Domyślnie session. |
| `since` | string | nie | Dolna granica czasu UTC w formacie RRRR-MM-DD albo RRRR-MM-DDTGG:MM:SSZ. Domyślnie bez granicy. |
| `verbosity` | `quiet`, `normal`, `verbose` | nie | Szczegółowość wyniku: quiet (jeden wiersz), normal albo verbose (wykazy pozycji). Domyślnie normal. |
| `format` | `text`, `json` | nie | Postać wyniku: text (zwięzły tekst) albo json (obiekt danych). Domyślnie text. |
| `fields` | array<string> | nie | Pola obiektu danych zwracane przy format=json, także ścieżki z kropką (np. work.running). Domyślnie wszystkie. |
| `title` | string | nie | Tytuł raportu zapisywany przed wykonaniem polecenia. Domyślnie bez zmiany. |
| `summary` | string | nie | Streszczenie raportu zapisywane przed wykonaniem polecenia. Domyślnie bez zmiany. |
| `items` | array<object> | nie | Wpisy raportu {kind: done, problem, decision albo next; text; ref opcjonalny}; ref równy identyfikatorowi dowodu wiąże wpis z dowodem. Domyślnie brak. |
| `export_format` | `md`, `html`, `json` | nie | Dla export: postać pliku raportu (md, html albo json). Domyślnie wartość ustawiona przez Operatora (md). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
