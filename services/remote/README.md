<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/remote/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Usługa zdalna programów Danaco

Usługa zdalna udostępnia programy Danaco użytkownikom Danaco Code CLI z całego świata. Użytkownik przez swojego agenta wyszukuje programy,
czyta ich karty i skille oraz uruchamia je w jednorazowej maszynie wirtualnej Danaco, a jego pliki są przesyłane do maszyny, wyniki wracają do
użytkownika, po czym sesja maszyny kończy się i maszyna wraca do stanu pierwotnego. Usługa nie udostępnia dysku ani powłoki serwera.

Ruch użytkowników dociera przez bramę danaco-code, która sprawdza token użytkownika i przekazuje żądania `/v1/code/mcp` oraz `/v1/code/files/*`
z nagłówkiem tożsamości użytkownika i kluczem usługi. Usługa przyjmuje wyłącznie żądania z poprawnym kluczem usługi.

## Układ

| Plik | Zawartość |
|---|---|
| `src/danaco_remote/config.py` | konfiguracja: plik TOML, zmienne `DANACO_CODE_MCP_REMOTE_*`, kontrola poprawności |
| `src/danaco_remote/auth.py` | klucz usługi, tożsamość użytkownika, potwierdzanie tożsamości przez bramę |
| `src/danaco_remote/mcp.py` | protokół MCP Streamable HTTP (`initialize`, `ping`, `tools/list`, `tools/call`) |
| `src/danaco_remote/tools.py` | rejestr narzędzi dla użytkowników zdalnych i wywołanie narzędzia |
| `src/danaco_remote/machine.py` | narzędzia `VmCatalog` i `Vm<Pula><Operacja>` oraz zdalne `ProgramsRun` w maszynie Linux |
| `src/danaco_remote/program_modules.py` | dostęp do modułów programów Programs i Vm z tego repozytorium |
| `src/danaco_remote/transfers.py`, `safefs.py` | transfer plików: katalogi, limity, ścieżki bez wyjścia poza katalog, brak dowiązań |
| `src/danaco_remote/usage.py` | limity równoczesnych uruchomień, dzienny limit czasu, zapis zużycia na użytkownika |
| `src/danaco_remote/http_app.py`, `service.py`, `__main__.py` | warstwa HTTP, złożenie usługi, punkt wejścia |
| `tests/` | testy jednostkowe i integracyjne (usługa w osobnym procesie, próbne `danaco-vm`, próbna brama, klient z repozytorium Code CLI) |

Punkt wejścia procesu: `services/remote/src/remote_server.py`. Pliki wdrożenia (jednostka systemd `danaco-code-mcp-remote.service`,
obraz kontenera `Containerfile`, przykładowa konfiguracja `remote.example.toml`) leżą w katalogu `deploy/remote` korzenia repozytorium.
Dokumentacja szczegółowa: `docs/architecture/remote-service.md`, `remote-configuration.md`, `remote-machines.md`, `remote-isolation.md`,
`remote-file-transfer.md` i `docs/runbooks/remote-operations.md`.

## Narzędzia dla użytkowników zdalnych

Programy: `SearchPrograms`, `ProgramsCatalog`, `ProgramsDescribe`, `ProgramsRun` i `Programs<Kategoria>`, o tych samych nazwach i schematach
wejścia co serwer sesji lokalnych. Maszyny: `VmCatalog` oraz `Vm<Pula><Operacja>` dla pul z pola `vm_pools` konfiguracji (pule dopuszczalne:
`linux`, `windows`, `windows-arm`, `android`, `design-studio`) i operacji `Info`, `Status`, `Start`, `Stop`, `Exec`, `Upload`, `Get`. Narzędzia plików, powłoki, git, agentów, zadań i inne nie są udostępniane.

## Uruchomienie

```bash
python3 services/remote/src/remote_server.py --config /etc/danaco-code-mcp/remote.toml --check
python3 services/remote/src/remote_server.py --config /etc/danaco-code-mcp/remote.toml
```

Opis konfiguracji, jednostki systemd i obrazu kontenera: `docs/architecture/remote-configuration.md` i `docs/runbooks/remote-operations.md`.

## Testy

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/remote/tests
```

Test klienta Danaco Code CLI wymaga środowiska Bun i pakietu `packages/engine` repozytorium Danaco Code CLI. Katalog pakietu wskazuje zmienna
`DANACO_CODE_MCP_CODE_CLI_ENGINE`; bez niej test szuka repozytorium `danaco-code-cli` obok katalogu projektu. Bez Bun albo pakietu test
jest pomijany.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
