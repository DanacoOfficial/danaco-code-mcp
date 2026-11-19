---
name: vm-android-logcat
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu vm"
metadata:
  tool: VmAndroidLogcat
  plugin: vm
  version: "1.1.0"
---

# VmAndroidLogcat

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `vm_session` | string | nie | Identyfikator sesji maszyny (litery, cyfry, kropka, podkreślenie, @, łącznik); inna wartość oznacza osobną maszynę. Domyślnie 8 pierwszych znaków identyfikatora sesji Code CLI. |
| `package` | string | nie | Zawęża dziennik do pakietu. Domyślnie brak. |
| `lines` | integer | nie | Liczba wierszy pobieranych z urządzenia. Domyślnie wartość klienta (500). |
| `filter` | string | nie | Znaczniki dziennika, np. 'flutter:V *:S'; zastępuje level. Domyślnie brak. |
| `level` | `V`, `D`, `I`, `W`, `E`, `F` | nie | Najniższy poziom wierszy. Domyślnie W. |
| `since_start` | boolean | nie | Tylko wiersze od ostatniego VmAndroidRun. Domyślnie false. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
