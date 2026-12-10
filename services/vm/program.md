<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/vm/program.md -->
<!-- Responsibility:   Documents program.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program vm

Manifest programu Danaco Vm: maszyny wirtualne Danaco (pule `windows`, `windows-arm`, `android`, `linux`, `design-studio`) obsługiwane przez
klienta `danaco-vm`. Klucz programu: `vm`, pakiet `danaco_vm`, deklaracja `danaco_vm.program:program`. Jeden program wystawia narzędzia wszystkich
pięciu pul w jednym procesie. Wyłączenie programu: `DANACO_CODE_MCP_VM_ENABLED=0`. Operacje realizuje polecenie
`danaco-vm [--zadanie ID] <pula> <operacja>`; sesja jest jednorazowa, po `Stop` dane znikają.

## Narzędzia (52)

Kolumna „źródłowa” podaje operację dotychczasowego serwera puli (`danaco-vm-<pula>`). W kolumnie „podgląd” `vm` oznacza zdarzenie panelu
maszyn (`preview.emit("vm", …)`); `—` brak zdarzenia.

| Nazwa w programie | Nazwa narzędzia | Podgląd |
|---|---|---|
| Vm Catalog | `VmCatalog` | — |
| Vm Windows Info | `VmWindowsInfo` | — |
| Vm Windows Status | `VmWindowsStatus` | `vm` |
| Vm Windows Start | `VmWindowsStart` | `vm`: `running` na `ok`/`error` |
| Vm Windows Stop | `VmWindowsStop` | `vm`: `stopped`/`error` |
| Vm Windows Exec | `VmWindowsExec` | — |
| Vm Windows Upload | `VmWindowsUpload` | — |
| Vm Windows Get | `VmWindowsGet` | — |
| Vm Windows Screenshot | `VmWindowsScreenshot` | `vm` + `screenshot` (ścieżka PNG) |
| Vm Windows Input | `VmWindowsInput` | — |
| Vm Windows Arm Info | `VmWindowsArmInfo` | — |
| Vm Windows Arm Status | `VmWindowsArmStatus` | `vm` |
| Vm Windows Arm Start | `VmWindowsArmStart` | `vm`: `running` na `ok`/`error` |
| Vm Windows Arm Stop | `VmWindowsArmStop` | `vm`: `stopped`/`error` |
| Vm Windows Arm Exec | `VmWindowsArmExec` | — |
| Vm Windows Arm Upload | `VmWindowsArmUpload` | — |
| Vm Windows Arm Get | `VmWindowsArmGet` | — |
| Vm Windows Arm Screenshot | `VmWindowsArmScreenshot` | `vm` + `screenshot` (ścieżka PNG) |
| Vm Windows Arm Input | `VmWindowsArmInput` | — |
| Vm Android Info | `VmAndroidInfo` | — |
| Vm Android Status | `VmAndroidStatus` | `vm` |
| Vm Android Start | `VmAndroidStart` | `vm`: `running` na `ok`/`error` |
| Vm Android Stop | `VmAndroidStop` | `vm`: `stopped`/`error` |
| Vm Android Exec | `VmAndroidExec` | — |
| Vm Android Upload | `VmAndroidUpload` | — |
| Vm Android Get | `VmAndroidGet` | — |
| Vm Android Screenshot | `VmAndroidScreenshot` | `vm` + `screenshot` (ścieżka PNG) |
| Vm Android Input | `VmAndroidInput` | — |
| Vm Android Install | `VmAndroidInstall` | — |
| Vm Android Run | `VmAndroidRun` | — |
| Vm Android Ui | `VmAndroidUi` | — |
| Vm Android Logcat | `VmAndroidLogcat` | — |
| Vm Linux Info | `VmLinuxInfo` | — |
| Vm Linux Status | `VmLinuxStatus` | `vm` |
| Vm Linux Start | `VmLinuxStart` | `vm`: `running` na `ok`/`error` |
| Vm Linux Stop | `VmLinuxStop` | `vm`: `stopped`/`error` |
| Vm Linux Exec | `VmLinuxExec` | — |
| Vm Linux Upload | `VmLinuxUpload` | — |
| Vm Linux Get | `VmLinuxGet` | — |
| Vm Design Studio Info | `VmDesignStudioInfo` | — |
| Vm Design Studio Status | `VmDesignStudioStatus` | `vm` |
| Vm Design Studio Start | `VmDesignStudioStart` | `vm`: `running` na `ok`/`error` |
| Vm Design Studio Stop | `VmDesignStudioStop` | `vm`: `stopped`/`error` |
| Vm Design Studio Exec | `VmDesignStudioExec` | — |
| Vm Design Studio Upload | `VmDesignStudioUpload` | — |
| Vm Design Studio Get | `VmDesignStudioGet` | — |
| Vm Design Studio Screenshot | `VmDesignStudioScreenshot` | `vm` + `screenshot` (ścieżka PNG) |
| Vm Design Studio Input | `VmDesignStudioInput` | — |
| Vm Design Studio Sheet | `VmDesignStudioSheet` | `vm` + `sheet` (cel zapisu arkusza) |
| Vm Design Studio Render | `VmDesignStudioRender` | — |
| Vm Design Studio Preview | `VmDesignStudioPreview` | `vm` + `url` (adres noVNC) |
| Vm Design Studio Profile | `VmDesignStudioProfile` | — |

## Zasoby

`danaco://programs/vms` — wykaz maszyn wirtualnych (ten sam tekst co `VmCatalog` bez pola `pool`). Adres zasobu zachowuje przestrzeń
`danaco://programs/`, ponieważ skille maszyn pozostają zasobami programu Programs (`danaco://programs/skill/{nazwa}`).

## Zmienne środowiska

| Zmienna | Znaczenie |
|---|---|
| `DANACO_CODE_MCP_CATALOG` | położenie katalogu programów z `vms.json` i skillami maszyn (tylko próby) |
| `DANACO_CODE_MCP_PROGRAMS_MODE` | `local` albo `remote`; w trybie remote program czyta kopię katalogu odświeżaną przez program Programs |
| `CLAUDE_CODE_SESSION_ID` | 8 pierwszych znaków jest domyślnym `job` (`--zadanie`) |
| `DANACO_CODE_MCP_CORE_PREVIEW_ENABLED` | wyłączenie kanału podglądu operatora (rdzeń) |

## Podgląd operatora

Zdarzenia rodzaju `vm` mają `tool` (nazwa po zbudowaniu), `target` w postaci `pula/zadanie`, `summary` (do 160 znaków wyjścia klienta) oraz
`state`: `ok`, `error`, `stopped` (po udanym Stop) i `running` (Start, od uruchomienia do odpowiedzi klienta). Pola dodatkowe: `screenshot`
(ścieżka PNG, Screenshot), `sheet` (cel zapisu arkusza, Sheet), `url` (pierwszy adres http w wyjściu, Preview). Błędy argumentów nie emitują
zdarzeń.

## Testy

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/vm/tests` — serwer Danaco w osobnym procesie z mockiem `danaco-vm` na początku
PATH. Pliki: `test_vm_server`, `test_vm_catalog_links`, `test_vm_preview`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
