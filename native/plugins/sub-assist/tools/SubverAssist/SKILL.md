---
name: subver-assist
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu sub-assist"
metadata:
  tool: SubverAssist
  plugin: sub-assist
  version: "1.1.0"
---

# SubverAssist

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `status`).

### `status`

stan okna, trybu, sterownika, interwencji i ocen

Bez parametrów.

### `open`

otwiera okno boczne

Bez parametrów.

### `close`

zamyka okno boczne; nadzór i stan pozostają

Bez parametrów.

### `mode`

przełącznik trybu i samodzielności interwencji; działa od razu, bez restartu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `mode` | `watch`, `on_demand` | nie | Tryb: watch (czuwanie, asystent reaguje sam) albo on_demand (wyłącznie na żądanie Operatora). Domyślnie bez zmiany. |
| `autonomy` | `auto`, `consent` | nie | Samodzielność interwencji: auto (samodzielnie) albo consent (za zgodą Operatora). Domyślnie bez zmiany. |

### `trigger`

przełącznik sposobu uruchamiania ocen i odstępu oceny okresowej; działa od razu, bez restartu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `trigger` | `turn_end`, `periodic` | nie | Sposób uruchamiania ocen modelu: turn_end albo periodic (periodic: co every_min minut z harmonogramu). Domyślnie bez zmiany. |
| `every_min` | integer | nie | Odstęp oceny okresowej w minutach. Domyślnie bez zmiany. |

### `assess`

ocena wynik: pokrycie twierdzeń dowodami i zgodność raportu końcowego ze stanem faktycznym i ewentualne interwencje

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `question` | string | nie | Pytanie albo polecenie Operatora do asystenta. Domyślnie ocena bez pytania. |
| `ticket` | string | nie | Bilet oceny zleconej przez sterownik zdarzeń. Domyślnie ocena na żądanie Operatora. |

### `tell`

wiadomość Operatora natychmiast do agenta głównego, opcjonalnie z zatrzymaniem tury

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `content` | string | tak | Treść Operatora: wiadomość dla agenta głównego (tell) albo brzmienie pozycji rejestru. Domyślnie brak. |
| `agreement_id` | string | nie | Identyfikator pozycji rejestru ustaleń. Domyślnie brak (wymagany). |
| `stop` | boolean | nie | Wartość true zatrzymuje bieżącą turę i zadania w tle. Domyślnie false. |

### `approve`

przycisk Wykonaj: zgoda Operatora na interwencję oczekującą

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `intervention_id` | string | tak | Identyfikator interwencji. Domyślnie brak (wymagany). |

### `dismiss`

przycisk Odrzuć: zamyka interwencję oczekującą bez wykonania

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `intervention_id` | string | tak | Identyfikator interwencji. Domyślnie brak (wymagany). |
| `reason` | string | nie | Powód decyzji Operatora. Domyślnie brak. |

### `interventions`

wykaz interwencji i ścieżka dziennika interwencji

Bez parametrów.

### `ledger`

wykaz rejestru ustaleń sesji

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `scope` | `open`, `active`, `pending`, `revoked`, `all` | nie | Zakres wykazu rejestru. Domyślnie open (pozycje obowiązujące i do potwierdzenia). |

### `ledger_add`

Operator dodaje pozycję rejestru ustaleń

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `kind` | `decision`, `scope`, `prohibition`, `obligation`, `procedure`, `acceptance` | tak | Rodzaj pozycji: decision, scope, prohibition, obligation, procedure albo acceptance. Domyślnie brak. |
| `content` | string | tak | Treść Operatora: wiadomość dla agenta głównego (tell) albo brzmienie pozycji rejestru. Domyślnie brak. |
| `rule` | object | nie | Reguła deterministyczna pozycji: write_scope (allow), forbid (tools, pattern) albo require_before (step, before, per). Domyślnie brak reguły. |
| `reaction` | array<string> | nie | Interwencje po naruszeniu reguły: stop, rollback, correction, escalation. Domyślnie stop i correction. |
| `rollback` | array<object> | nie | Kroki cofnięcia dla reakcji rollback: obiekty z polami tool (Undo albo GitCheckpoint) i input. Domyślnie brak. |

### `ledger_edit`

Operator poprawia pozycję rejestru ustaleń

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `agreement_id` | string | tak | Identyfikator pozycji rejestru ustaleń. Domyślnie brak (wymagany). |
| `kind` | `decision`, `scope`, `prohibition`, `obligation`, `procedure`, `acceptance` | nie | Rodzaj pozycji: decision, scope, prohibition, obligation, procedure albo acceptance. Domyślnie brak. |
| `content` | string | nie | Treść Operatora: wiadomość dla agenta głównego (tell) albo brzmienie pozycji rejestru. Domyślnie brak. |
| `rule` | object | nie | Reguła deterministyczna pozycji: write_scope (allow), forbid (tools, pattern) albo require_before (step, before, per). Domyślnie brak reguły. |
| `reaction` | array<string> | nie | Interwencje po naruszeniu reguły: stop, rollback, correction, escalation. Domyślnie stop i correction. |
| `rollback` | array<object> | nie | Kroki cofnięcia dla reakcji rollback: obiekty z polami tool (Undo albo GitCheckpoint) i input. Domyślnie brak. |

### `ledger_confirm`

Operator potwierdza pozycję oznaczoną jako niejednoznaczna

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `agreement_id` | string | tak | Identyfikator pozycji rejestru ustaleń. Domyślnie brak (wymagany). |

### `ledger_revoke`

Operator uchyla pozycję rejestru ustaleń

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `agreement_id` | string | tak | Identyfikator pozycji rejestru ustaleń. Domyślnie brak (wymagany). |
| `reason` | string | nie | Powód decyzji Operatora. Domyślnie brak. |

### `events`

zdarzenia okna bocznego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `after` | integer | nie | Numer zdarzenia, po którym zaczyna się wykaz. Domyślnie 0. |

### `verdicts`

wykaz werdyktów tur z wynikiem i interwencjami

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `outcome` | `all`, `ok`, `violation`, `unclear`, `failed` | nie | Filtr wykazu: ok, violation, unclear, failed (ocena nieudana) albo all. Domyślnie all. |

### `evidence`

karta dowodowa tury: zmiany, uruchomienia testów, twierdzenia raportu, rozbieżności, werdykt

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `turn` | integer | nie | Numer tury agenta głównego. Domyślnie najpóźniejsza oceniona tura. |

### `recheck`

żądanie ponownej weryfikacji wyniku tury wysyłane natychmiast do agenta głównego

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `turn` | integer | nie | Numer tury agenta głównego. Domyślnie najpóźniejsza oceniona tura. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
