---
name: vm-design-studio-start
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu vm"
metadata:
  tool: VmDesignStudioStart
  plugin: vm
  version: "1.1.0"
---

# VmDesignStudioStart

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
| `upload_dir` | string | nie | Katalog na serwerze wysyłany do maszyny od razu po starcie. Domyślnie brak. |
| `ttl_min` | integer | nie | Minuty bezczynności (bez operacji innych niż odczyt stanu), po których sesja jest zatrzymywana samoczynnie, a wynik zatrzymania doręczany zdarzeniem. Domyślnie brak (bez samoczynnego zatrzymania). |
| `get_on_stop` | array<string> | nie | Ścieżki pobierane do target_dir przed samoczynnym zatrzymaniem; wymaga ttl_min. Domyślnie brak. |
| `target_dir` | string | nie | Katalog docelowy na serwerze dla get_on_stop. Domyślnie brak. |
| `project` | string | nie | Katalog projektu na serwerze udostępniany sandboxowi. Domyślnie brak (wymagany). |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
