<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/remote-service.md -->
<!-- Responsibility:   Documents remote-service.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Usługa zdalna programów Danaco

Usługa zdalna jest siecią dostępną wersją serwera MCP programów Danaco dla użytkowników Danaco Code CLI. Użytkownik pracuje przez
swojego agenta, który ma podłączone połączenie MCP z programami Danaco. Agent wyszukuje programy, czyta ich karty i skille, a pracę programami
prowadzi w jednej z czterech maszyn wirtualnych Danaco: Linux, Windows, Android albo Design Studio. Po zakończeniu pracy agent zabiera wytworzone
pliki, kończy sesję maszyny, a maszyna wraca do stanu pierwotnego. Szczegółowy przebieg opisuje `docs/architecture/remote-machines.md`.

## Architektura

```
użytkownik, Danaco Code CLI
        |  token użytkownika (Authorization: Bearer)
        v
brama danaco-code   sprawdza token, dopisuje nagłówek tożsamości i klucz usługi
        |  /v1/code/mcp   /v1/code/files/*
        v
usługa zdalna       (ten pakiet; proces Python bez zależności spoza biblioteki standardowej i tego repozytorium)
        |  polecenie danaco-vm --zadanie <zadanie użytkownika>
        v
broker maszyn       gniazda, kolejka z priorytetami, role, sesje jednorazowe
        v
maszyna wirtualna   Linux, Windows, Android albo Design Studio, start z czystego wzorca
```

Usługa nie jest związana z konkretnym serwerem. Położenie katalogu programów, katalogu przekazywania plików, katalogu stanu, adres bramy oraz
limity pochodzą z pliku konfiguracji (`docs/architecture/remote-configuration.md`).

## Punkty HTTP

| Punkt | Metoda | Działanie |
|---|---|---|
| `/v1/code/mcp` | POST | MCP Streamable HTTP: odpowiedź `application/json`, bez identyfikatora sesji serwera i bez strumienia zdarzeń |
| `/v1/code/mcp` | GET, DELETE | odpowiedź 405 (usługa nie otwiera strumienia zdarzeń serwera) |
| `/v1/code/files/transfers` | POST | otwarcie transferu plików; odpowiedź 201 z polami `id`, `inputDir`, `resultsDir` |
| `/v1/code/files/transfers/<id>/input/<ścieżka>` | PUT | wysłanie pliku wejściowego; końcowy ukośnik zakłada katalog; odpowiedź 204 |
| `/v1/code/files/transfers/<id>/results` | GET | wykaz plików wynikowych: `{"files": [{"path", "size"}]}` |
| `/v1/code/files/transfers/<id>/results/<ścieżka>` | GET | pobranie pliku wynikowego |
| `/v1/code/files/transfers/<id>` | DELETE | zamknięcie transferu i natychmiastowe usunięcie jego katalogu; odpowiedź 204 |
| `/healthz` | GET | odpowiedź 200 bez uwierzytelnienia i bez danych, dla kontroli działania |

Klient w repozytorium Code CLI buduje adres przekazywania plików z adresu MCP, dopisując `/files`, więc usługa przyjmuje także
`/v1/code/mcp/files/*`. Wszystkie adresy działają również bez przedrostka `/v1/code`. Odpowiedź otwarcia transferu niesie pola w zapisie
`inputDir`, `resultsDir` (czytane przez klienta) oraz `input_dir`, `results_dir` (zapis umowy interfejsu); wartości są ścieżkami widzianymi
przez narzędzia, a nie ścieżkami dysku serwera.

## Uwierzytelnianie

Usługa przyjmuje wyłącznie żądania z poprawnym kluczem usługi w nagłówku `X-Danaco-Service-Key`, porównywanym w stałym czasie. Tożsamość
użytkownika niesie nagłówek `X-Danaco-User`; dozwolone są litery, cyfry i znaki `._@:+-`, najwyżej 128 znaków. Nazwy nagłówków są wartościami
konfiguracji. Brak klucza albo zły klucz daje odpowiedź 401, a brak poprawnej tożsamości odpowiedź 400. Gdy w konfiguracji włączono potwierdzanie
tożsamości (`introspect`), usługa dodatkowo wysyła do bramy żądanie POST `/v1/auth/introspect` z treścią `{"user": "<tożsamość>"}` i kluczem
usługi w nagłówku, wymaga odpowiedzi `{"active": true}` (opcjonalnie z polem `user` równym tożsamości) i zapamiętuje wynik pozytywny na czas
`introspect_cache_s`. Niedostępność bramy kończy się odpowiedzią 503, a więc odmową.

## Narzędzia dla użytkowników zdalnych

Wykaz narzędzi (`tools/list`) zawiera wyłącznie następujące pozycje.

| Narzędzie | Źródło i działanie |
|---|---|
| `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe` | program Programs bez zmian; nazwy i schematy wejścia identyczne z serwerem sesji lokalnych |
| `Programs<Kategoria>` | po jednym narzędziu na kategorię katalogu, jak w serwerze sesji lokalnych |
| `ProgramsRun` | ta sama nazwa i ten sam schemat wejścia i wyniku; wykonanie w jednorazowej maszynie Linux (`docs/architecture/remote-machines.md`) |
| `VmCatalog` | program Vm: wykaz maszyn i skille maszyn |
| `Vm<Pula><Operacja>` | program Vm dla pul z pola `vm_pools` (`Linux`, `Windows`, `WindowsArm`, `Android`, `DesignStudio`) i operacji `Info`, `Status`, `Start`, `Stop`, `Exec`, `Upload`, `Get` |

Usługa nie udostępnia narzędzi plików, powłoki, git, agentów, zadań, sieci, harmonogramu ani kodu. Nazwa spoza wzorca dozwolonego
(`SearchPrograms`, `Programs<Kategoria>`, `VmCatalog`, `Vm<Pula><Operacja>`) jest odrzucana już przy budowie rejestru, a wywołanie nieznanego
narzędzia kończy się błędem `-32602`. Operacje Screenshot, Input, Render, Sheet, Preview, Profile, Install, Run, Ui i Logcat programu Vm
nie są udostępniane, ponieważ ich pola wskazują ścieżki dysku serwera albo wymagają strumienia obrazu.

Wywołanie narzędzia z polem spoza schematu kończy się błędem argumentów. Błąd wewnętrzny nie ujawnia szczegółów wyjątku ani ścieżek serwera.

## Różnice względem serwera sesji lokalnych

- Wyniki dłuższe niż granica `result_limit_chars` są ucinane z informacją o skróceniu, a nie zapisywane w pliku na dysku serwera.
- Ścieżki katalogu programów w tekstach kart i skilli są zastępowane nazwami neutralnymi (`catalog`, `programs`).
- Pole `job` narzędzi Vm jest przyrostkiem nazwy zadania; pełną nazwę zadania usługa wylicza z użytkownika (`docs/architecture/remote-isolation.md`).
- Pola `source_dir`, `target_dir` (oraz `project` w Design Studio), a w `ProgramsRun` pola `files` i `results_dir`, wskazują katalogi
  otwartego transferu plików, a nie katalogi dysku serwera. Każda inna ścieżka kończy wywołanie odmową.
- Wynik `ProgramsRun` ma te same pola co w serwerze sesji lokalnych (`type`, `message`, `exitCode`, `durationMs`, `bytes`, `truncated`,
  `stdoutPath`, `stderrPath`, `resultsDir`, `files`, `job`). Wyjście polecenia obejmuje stdout i stderr razem, a `stderrPath` jest puste.
  Pole `keep_job` jest przyjmowane i ignorowane, ponieważ usługa nie zachowuje katalogów zadań.

## Dziennik

Dziennik usługi (standardowe wyjście błędów, zbierany przez systemd) zawiera metodę, rodzaj punktu (`mcp`, `files:input`, `files:results`
i podobne), kod odpowiedzi, skrót użytkownika i czas. Nie zawiera ścieżek plików, nazw plików, treści plików, poleceń ani wyników.
Rozliczenie zużycia opisuje `docs/runbooks/remote-operations.md`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
