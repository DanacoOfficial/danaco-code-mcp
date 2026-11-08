# Program Vm

Program `vm` serwera MCP Danaco udostępnia maszyny wirtualne Danaco przez klienta `danaco-vm`. Zastępuje cztery dotychczasowe serwery pul
(`danaco-vm-windows`, `-android`, `-linux`, `-design-studio`, dawniej jeden proces na pulę) jednym programem z 42 narzędziami pul oraz
narzędziem `VmCatalog` przeniesionym z programu Programs. Manifest narzędzi: `PROGRAM.md`.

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
  dotychczasowych serwerów pul, pole `job` wskazuje sesję (domyślnie 8 pierwszych znaków `CLAUDE_CODE_SESSION_ID`).
- Hooki konta wymagają odczytu skilla maszyny (`VmCatalog` z polem `pool` albo `Vm<Pula>Info`) przed Start i każdą operacją poza Status.
- Sesja maszyny jest jednorazowa: wyniki pobiera się narzędziem Get przed Stop.
- Start, Stop, Status, Screenshot, Sheet i Preview zasilają panel maszyn podglądu operatora (zdarzenia rodzaju `vm`).
- `VmCatalog` czyta `vms.json` i skille z katalogu programów (`DANACO_CATALOG` albo katalog nexusa); w trybie remote korzysta z kopii
  odświeżanej przez program Programs.

## Uruchomienie i testy

```
printf '%s\n' '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' '{"jsonrpc":"2.0","id":2,"method":"tools/list"}' | python3 build/danaco_mcp.py
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider vm/tests
python3 build/naming_check.py --list
```
