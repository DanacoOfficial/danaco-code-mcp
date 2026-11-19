---
name: vm-design-studio-exec
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu vm"
metadata:
  tool: VmDesignStudioExec
  plugin: vm
  version: "1.1.0"
---

# VmDesignStudioExec

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `vm_session` | string | nie | Identyfikator sesji maszyny (litery, cyfry, kropka, podkreślenie, @, łącznik); inna wartość oznacza osobną maszynę. Domyślnie 8 pierwszych znaków identyfikatora sesji Code CLI. |
| `profile` | `graphics`, `web`, `3d`, `animation`, `video` | nie | Profil sandboxa; wymagany przy starcie, przy kilku otwartych sandboxach wskazuje właściwy. Domyślnie brak. |
| `command` | string | nie | Polecenie (bash) w katalogu pracy /praca; wyklucza commands. Domyślnie brak. |
| `commands` | array<string> | nie | Polecenia wykonywane kolejno z przerwaniem po pierwszym błędzie i wynikiem na polecenie; wyklucza command. Domyślnie brak. |
| `timeout_s` | integer | nie | Limit czasu jednego polecenia w maszynie w sekundach. Domyślnie 1800. |
| `cwd` | string | nie | Katalog polecenia względem katalogu pracy maszyny. Domyślnie katalog pracy. |
| `env` | object | nie | Zmienne środowiska polecenia {nazwa: wartość}. Domyślnie brak. |
| `stdin` | string | nie | Tekst przekazany poleceniu na standardowe wejście. Domyślnie brak. |
| `output` | `auto`, `head`, `tail`, `stderr`, `errors`, `none` | nie | Część wyjścia w wyniku: auto i tail zachowują koniec, head początek, stderr strumień błędów, errors wiersze z błędami, none sam wiersz stanu. Domyślnie auto. |
| `output_filter` | string | nie | Wyrażenie regularne; wynik zawiera tylko pasujące wiersze. Domyślnie brak. |
| `quiet_on_success` | boolean | nie | Przy kodzie wyjścia 0 zwraca sam wiersz stanu. Domyślnie false. |
| `progress_regex` | string | nie | Wyrażenie regularne z grupą 1 liczbową; ostatnie trafienie w wyjściu daje procent w powiadomieniach o stanie. Domyślnie brak. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
