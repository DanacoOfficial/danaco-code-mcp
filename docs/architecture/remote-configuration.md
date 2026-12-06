<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/remote-configuration.md -->
<!-- Responsibility:   Documents remote-configuration.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Konfiguracja usługi zdalnej

Konfiguracja pochodzi z pliku TOML wskazanego opcją `--config` albo zmienną `DANACO_CODE_MCP_REMOTE_CONFIG`. Każde pole można nadpisać zmienną środowiska
`DANACO_CODE_MCP_REMOTE_<NAZWA_POLA>` zapisaną wielkimi literami (na przykład `DANACO_CODE_MCP_REMOTE_LISTEN_PORT`). Listy w zmiennych środowiska rozdziela przecinek.
Nieznane pole pliku kończy start błędem. Polecenie `--check` sprawdza konfigurację i kończy działanie. Przykładowy plik leży w
`remote/deploy/remote.example.toml`.

Usługa nie zawiera ścieżek ani adresów przypisanych do konkretnego serwera: katalog programów, katalogi robocze i adres bramy są polami konfiguracji.

## Sieć i uwierzytelnianie

| Pole | Domyślnie | Znaczenie |
|---|---|---|
| `listen_host` | `127.0.0.1` | adres nasłuchu; brama łączy się z usługą po sieci wewnętrznej, więc adres należy ustawić świadomie |
| `listen_port` | 8787 | port nasłuchu; wartość 0 wybiera wolny port |
| `service_key` | pusty | klucz usługi (co najmniej 24 znaki), który brama dopisuje do żądań |
| `service_key_file` | pusty | plik z kluczem usługi; zalecany zamiast `service_key`, z uprawnieniami tylko dla konta usługi |
| `key_header` | `X-Danaco-Service-Key` | nazwa nagłówka z kluczem usługi |
| `user_header` | `X-Danaco-User` | nazwa nagłówka z tożsamością użytkownika |
| `gateway_url` | pusty | adres bramy (na przykład `https://brama.example`); wymagany przy `introspect` |
| `introspect` | `false` | potwierdzanie tożsamości przez `POST <gateway_url>/v1/auth/introspect` |
| `introspect_timeout_s` | 5 | limit czasu zapytania do bramy |
| `introspect_cache_s` | 60 | czas pamiętania pozytywnego potwierdzenia |

## Katalogi

| Pole | Domyślnie | Znaczenie |
|---|---|---|
| `programs_dir` | wymagane | katalog programów (ścieżka bezwzględna) |
| `catalog_dir` | `<programs_dir>/catalog` | katalog z rejestrem programów: `registry/*.json`, `categories.json`, `vms.json`, `skills/` |
| `assignment_file` | pusty | plik przydziału programów i maszyn profilu (zmienna `DANACO_CODE_MCP_ASSIGNMENT` programów); pusty oznacza cały katalog |
| `transfers_dir` | `/var/lib/danaco-code-mcp/transfers` | katalog transferów plików |
| `state_dir` | `/var/lib/danaco-code-mcp/state` | katalog stanu: rozliczenie zużycia |
| `vm_client_dir` | pusty | katalog dopisywany na początek zmiennej PATH, gdy polecenie `danaco-vm` nie leży w standardowej ścieżce |

Pola `transfers_dir` i `state_dir` nie mogą się zawierać nawzajem ani leżeć w katalogu programów (i katalogu z rejestrem), ani go zawierać. Usługa
tylko odczytuje katalog programów: nie zapisuje w nim, nie zmienia go i nie uruchamia niczego, co by w nim zapisywało, a programy uruchamiają się
wyłącznie w maszynach wirtualnych. Kontrola konfiguracji (`--check`) odrzuca układ katalogów, w którym zapis usługi trafiłby do katalogu programów.

## Maszyny

| Pole | Domyślnie | Znaczenie |
|---|---|---|
| `vm_pools` | `linux`, `windows`, `android`, `design-studio` | pule maszyn udostępniane użytkownikom (przecięcie z przydziałem maszyn profilu) |
| `vm_job_prefix` | `zdalne` | przedrostek nazwy zadania maszyny |
| `vm_wait_s` | 600 | najdłuższe oczekiwanie w kolejce na gniazdo przy starcie maszyny przez `ProgramsRun` |

## Limity

| Pole | Domyślnie | Znaczenie |
|---|---|---|
| `max_concurrent_runs_per_user` | 2 | liczba równoczesnych uruchomień (`ProgramsRun` i `Vm<Pula>Exec` łącznie) jednego użytkownika |
| `daily_run_seconds_per_user` | 14400 | dzienny limit czasu uruchomień użytkownika w sekundach (doba UTC) |
| `run_timeout_default_s` | 3600 | czas polecenia, gdy wywołanie go nie podaje |
| `run_timeout_max_s` | 7200 | najdłuższy czas jednego polecenia |
| `result_limit_chars` | 100000 | największa długość tekstu wyniku narzędzia |
| `max_request_bytes`, `max_file_bytes`, `max_transfer_bytes`, `max_transfer_entries`, `max_results_bytes`, `max_open_transfers_per_user` | `docs/architecture/remote-file-transfer.md` | limity przekazywania plików |
| `socket_timeout_s` | 120 | czas bezczynności gniazda połączenia HTTP w sekundach; po nim usługa zamyka połączenie |
| `max_workers` | 32 | największa liczba równocześnie obsługiwanych żądań HTTP; kolejne połączenia czekają w kolejce gniazda nasłuchu |

Limit `max_results_bytes` działa w trzech miejscach. Przed pobraniem wyników `ProgramsRun` usługa mierzy w maszynie łączny rozmiar plików katalogu `out` (`find` i `awk`) i przy
przekroczeniu limitu nie pobiera wyników. W trakcie pobierania (`ProgramsRun` i `Vm<Pula>Get`) usługa co 0,5 s mierzy katalog docelowy i po przekroczeniu
limitu przerywa polecenie `danaco-vm` oraz usuwa pobrane części. Po pobraniu sprawdza łączny rozmiar katalogu wyników transferu.

Do dziennego limitu liczy się czas od uruchomienia maszyny przez `ProgramsRun` do zatrzymania sesji oraz czas wykonania polecenia `Vm<Pula>Exec`; oczekiwanie
w kolejce na gniazdo i nieudany start nie są liczone. Czas polecenia jest ograniczany do najmniejszej z wartości: czas z wywołania, `run_timeout_max_s` i pozostały dzienny limit użytkownika. Wyczerpany dzienny
limit kończy wywołanie odmową bez startu maszyny. Przekroczenie limitu równoczesnych uruchomień również kończy je odmową.

Limity maszyn (liczba gniazd roli, długość sesji, bezczynność, rozmiar przesyłania) są polami konfiguracji brokera maszyn, a nie tej usługi.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
