<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/vm/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Vm

Program `vm` serwera MCP Danaco udostępnia maszyny wirtualne Danaco przez klienta `danaco-vm`. Zastępuje cztery dotychczasowe serwery pul
(`danaco-vm-windows`, `-android`, `-linux`, `-design-studio`, dawniej jeden proces na pulę) jednym programem z 51 narzędziami pul oraz
narzędziem `VmCatalog` przeniesionym z programu Programs; pula `windows-arm` (Windows 11 ARM64 w emulacji aarch64) ma te same operacje co
`windows` (`VmWindowsArm<Operacja>`, grupa `DanacoVmWindowsArm`). Manifest narzędzi: `program.md`.

## Układ

| Plik | Zawartość |
|---|---|
| `danaco_vm/program.py` | `program() -> ProgramInfo`: serwer programu i rejestracja zasobu wykazu maszyn |
| `danaco_vm/pools.py` | narzędzia pul `Vm<Pula><Operacja>`, budowa polecenia `danaco-vm`, opisy, instrukcje, zdarzenia podglądu |
| `danaco_vm/catalog.py` | `VmCatalog`, wykaz i szczegóły pul z `vms.json`, odnośniki do skilli, zasób `danaco://programs/vms` |
| `danaco_vm/legacy_names.py` | literały interfejsu zgodne z klientem `danaco-vm` i hookami konta (operacje, flagi, profile, katalogi skilli) |
| `tests/` | testy programu (serwer Danaco w osobnym procesie, mock `danaco-vm` w PATH) |

## Działanie

- Nazwa narzędzia składa się z rodziny `Vm`, puli i operacji (`VmDesignStudioScreenshot`); pola wejścia są niezmienione względem
  dotychczasowych serwerów pul, pole `job` wskazuje sesję (domyślnie 8 pierwszych znaków `DANACO_CODE_CLI_SESSION_ID`, a bez niej `CLAUDE_CODE_SESSION_ID`).
- Odczyt skilla maszyny (`VmCatalog` z polem `pool` albo `Vm<Pula>Info`) przed Start i każdą operacją poza Status jest wymogiem
  procedury; hook konta egzekwuje go dla polecenia `danaco-vm` w `Bash`, a nie dla narzędzi Vm.
- Przydział maszyn: sekcja `vms` pliku z `DANACO_CODE_MCP_ASSIGNMENT` (`{"zones": ["linux"], "all": false}`) ogranicza narzędzia pul, `VmCatalog`
  i wywołania (`danaco_vm/zones.py`); brak sekcji albo `all` równe true to wszystkie pule, plik nieczytelny zamyka wszystkie. Plik jest
  czytany przy każdym zapytaniu; powiadomienia o zmianie listy wysyła rdzeń.
- Sesja maszyny jest jednorazowa: wyniki pobiera się narzędziem Get przed Stop.
- Start, Stop, Status, Screenshot, Sheet i Preview zasilają panel maszyn podglądu operatora (zdarzenia rodzaju `vm`).
- `VmCatalog` czyta `vms.json` i skille z katalogu programów (`DANACO_CODE_MCP_CATALOG` albo `<katalog programów>/catalog`); w trybie remote korzysta z kopii
  odświeżanej przez program Programs, a przy wyłączonym Programs odświeża własną kopię `vms.json` i skilli w wątku tła.

## Uruchomienie i testy

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 services/server/src/mcp_server.py
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/vm/tests
python3 services/server/src/check_tool_names.py --list
```

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
