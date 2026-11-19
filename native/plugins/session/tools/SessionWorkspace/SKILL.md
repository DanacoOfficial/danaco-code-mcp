---
name: session-workspace
description: "SZKIELET: co narzędzie robi oraz frazy wyzwalające w cudzysłowach „…”."
license: "Plik LICENSE pluginu session"
metadata:
  tool: SessionWorkspace
  plugin: session
  version: "1.1.0"
---

# SessionWorkspace

## Do czego służy

SZKIELET: dwa–cztery zdania: co narzędzie robi, na czym działa i co zwraca.

## Kiedy używać, a kiedy innego narzędzia

SZKIELET: tabela „Zadanie | Narzędzie” z wierszami dla tego narzędzia i dla narzędzi, z którymi bywa mylone.

## Polecenia i parametry

SZKIELET: sprawdź tabele z kodu, dopisz znaczenie wartości i zależności między parametrami.

Polecenie wybiera parametr `action` (domyślnie `list`).

### `add`

dodaje repozytorium albo katalog pod aliasem

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `path` | string | tak | Ścieżka repozytorium albo katalogu. Domyślnie brak (wymagany). |
| `alias` | string | nie | Alias korzenia: małe litery, cyfry, podkreślnik i łącznik. Domyślnie nazwa katalogu w poleceniu add; w pozostałych wymagany. |
| `mode` | `write`, `read` | nie | Tryb korzenia: write (zapis) albo read (tylko odczyt). Domyślnie read przy dodaniu, bez zmiany przy set. |
| `primary` | boolean | nie | Ustawia korzeń jako repozytorium główne. Domyślnie false; pierwszy korzeń jest główny. |

### `remove`

odłącza korzeń; pliki pozostają bez zmian

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `alias` | string | tak | Alias korzenia: małe litery, cyfry, podkreślnik i łącznik. Domyślnie nazwa katalogu w poleceniu add; w pozostałych wymagany. |

### `list`

korzenie z trybem, rodzajem i zakresem zapisu

Bez parametrów.

### `status`

stan git każdego repozytorium: gałąź, zmiany, rewizje przed i za

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `aliases` | array<string> | nie | Zawężenie do wskazanych aliasów. Domyślnie wszystkie korzenie. |

### `set`

zmienia tryb, repozytorium główne albo zakres zapisu korzenia

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `alias` | string | tak | Alias korzenia: małe litery, cyfry, podkreślnik i łącznik. Domyślnie nazwa katalogu w poleceniu add; w pozostałych wymagany. |
| `mode` | `write`, `read` | nie | Tryb korzenia: write (zapis) albo read (tylko odczyt). Domyślnie read przy dodaniu, bez zmiany przy set. |
| `primary` | boolean | nie | Ustawia korzeń jako repozytorium główne. Domyślnie false; pierwszy korzeń jest główny. |
| `write_scope` | array<string> | nie | Podkatalogi korzenia dopuszczone do zapisu; pusty wykaz przywraca cały korzeń. Domyślnie bez zmiany. |

### `resolve`

zamienia adres alias:ścieżka na ścieżkę bezwzględną i podaje, czy zapis jest dozwolony

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `address` | string | tak | Adres alias:ścieżka albo ścieżka. Domyślnie brak (wymagany). |

### `search`

wyszukuje pliki i treść we wszystkich korzeniach, wynik pogrupowany według aliasu

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `pattern` | string | nie | Wyrażenie regularne szukane w treści plików. Domyślnie brak (wyszukiwanie po nazwie). |
| `name` | string | nie | Wzorzec nazw plików (*, **, ?); z pattern zawęża pliki. Domyślnie brak. |
| `limit` | integer | nie | Najwyższa liczba trafień na korzeń. Domyślnie 5. |
| `aliases` | array<string> | nie | Zawężenie do wskazanych aliasów. Domyślnie wszystkie korzenie. |

### `diff`

podsumowanie zmian we wszystkich repozytoriach

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `aliases` | array<string> | nie | Zawężenie do wskazanych aliasów. Domyślnie wszystkie korzenie. |

### `checkpoint`

tworzy wspólny punkt rollback wszystkich korzeni

| Parametr | Typ | Wymagany | Opis i wartość domyślna |
|---|---|---|---|
| `label` | string | nie | Etykieta punktu. Domyślnie punkt wspólny. |
| `aliases` | array<string> | nie | Zawężenie do wskazanych aliasów. Domyślnie wszystkie korzenie. |

## Przykłady

SZKIELET: co najmniej dwa przykłady: blok json z wejściem wywołania i blok text z wynikiem.

## Zasady działania

SZKIELET: praca w tle, doręczenie wyniku zdarzeniem, limit 1000 znaków i plik pełnego wyniku; dla narzędzia zmieniającego treść: podgląd, alarm, cofanie.

## Pułapki i typowe błędy

SZKIELET: typowe błędy z kodami (np. `invalid_argument`) i sposób naprawy.

## Narzędzia powiązane

SZKIELET: lista narzędzi z pola related pliku tool.json z jednym zdaniem o każdym.
