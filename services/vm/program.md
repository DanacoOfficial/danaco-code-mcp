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

| Lp | Nazwa w programie | Po build | Źródłowa | Podgląd | Status |
|---|---|---|---|---|---|
| 45 | Vm Catalog | `VmCatalog` | `danaco_vm_catalog` (serwer programów) | — | zbudowane — przeniesione z programu Programs |
| 46 | Vm Windows Info | `VmWindowsInfo` | `info` | — | zbudowane |
| 47 | Vm Windows Status | `VmWindowsStatus` | `status` | `vm` | zbudowane — rozszerzone o podgląd |
| 48 | Vm Windows Start | `VmWindowsStart` | `start` | `vm`: `running` na `ok`/`error` | zbudowane — rozszerzone o podgląd |
| 49 | Vm Windows Stop | `VmWindowsStop` | `stop` | `vm`: `stopped`/`error` | zbudowane — rozszerzone o podgląd |
| 50 | Vm Windows Exec | `VmWindowsExec` | `exec` | — | zbudowane |
| 51 | Vm Windows Upload | `VmWindowsUpload` | `upload` | — | zbudowane |
| 52 | Vm Windows Get | `VmWindowsGet` | `get` | — | zbudowane |
| 53 | Vm Windows Screenshot | `VmWindowsScreenshot` | `screenshot` | `vm` + `screenshot` (ścieżka PNG) | zbudowane — rozszerzone o podgląd |
| 54 | Vm Windows Input | `VmWindowsInput` | `input` | — | zbudowane |
| 54a | Vm Windows Arm Info | `VmWindowsArmInfo` | `info` | — | zbudowane (pula windows-arm) |
| 54b | Vm Windows Arm Status | `VmWindowsArmStatus` | `status` | `vm` | zbudowane (pula windows-arm) |
| 54c | Vm Windows Arm Start | `VmWindowsArmStart` | `start` | `vm`: `running` na `ok`/`error` | zbudowane (pula windows-arm) |
| 54d | Vm Windows Arm Stop | `VmWindowsArmStop` | `stop` | `vm`: `stopped`/`error` | zbudowane (pula windows-arm) |
| 54e | Vm Windows Arm Exec | `VmWindowsArmExec` | `exec` | — | zbudowane (pula windows-arm) |
| 54f | Vm Windows Arm Upload | `VmWindowsArmUpload` | `upload` | — | zbudowane (pula windows-arm) |
| 54g | Vm Windows Arm Get | `VmWindowsArmGet` | `get` | — | zbudowane (pula windows-arm) |
| 54h | Vm Windows Arm Screenshot | `VmWindowsArmScreenshot` | `screenshot` | `vm` + `screenshot` (ścieżka PNG) | zbudowane (pula windows-arm) |
| 54i | Vm Windows Arm Input | `VmWindowsArmInput` | `input` | — | zbudowane (pula windows-arm) |
| 55 | Vm Android Info | `VmAndroidInfo` | `info` | — | zbudowane |
| 56 | Vm Android Status | `VmAndroidStatus` | `status` | `vm` | zbudowane — rozszerzone o podgląd |
| 57 | Vm Android Start | `VmAndroidStart` | `start` | `vm`: `running` na `ok`/`error` | zbudowane — rozszerzone o podgląd |
| 58 | Vm Android Stop | `VmAndroidStop` | `stop` | `vm`: `stopped`/`error` | zbudowane — rozszerzone o podgląd |
| 59 | Vm Android Exec | `VmAndroidExec` | `exec` | — | zbudowane |
| 60 | Vm Android Upload | `VmAndroidUpload` | `upload` | — | zbudowane |
| 61 | Vm Android Get | `VmAndroidGet` | `get` | — | zbudowane |
| 62 | Vm Android Screenshot | `VmAndroidScreenshot` | `screenshot` | `vm` + `screenshot` (ścieżka PNG) | zbudowane — rozszerzone o podgląd |
| 63 | Vm Android Input | `VmAndroidInput` | `input` | — | zbudowane |
| 64 | Vm Android Install | `VmAndroidInstall` | `install` | — | zbudowane |
| 65 | Vm Android Run | `VmAndroidRun` | `run` | — | zbudowane |
| 66 | Vm Android Ui | `VmAndroidUi` | `ui` | — | zbudowane |
| 67 | Vm Android Logcat | `VmAndroidLogcat` | `logcat` | — | zbudowane |
| 68 | Vm Linux Info | `VmLinuxInfo` | `info` | — | zbudowane |
| 69 | Vm Linux Status | `VmLinuxStatus` | `status` | `vm` | zbudowane — rozszerzone o podgląd |
| 70 | Vm Linux Start | `VmLinuxStart` | `start` | `vm`: `running` na `ok`/`error` | zbudowane — rozszerzone o podgląd |
| 71 | Vm Linux Stop | `VmLinuxStop` | `stop` | `vm`: `stopped`/`error` | zbudowane — rozszerzone o podgląd |
| 72 | Vm Linux Exec | `VmLinuxExec` | `exec` | — | zbudowane |
| 73 | Vm Linux Upload | `VmLinuxUpload` | `upload` | — | zbudowane |
| 74 | Vm Linux Get | `VmLinuxGet` | `get` | — | zbudowane |
| 75 | Vm Design Studio Info | `VmDesignStudioInfo` | `info` | — | zbudowane |
| 76 | Vm Design Studio Status | `VmDesignStudioStatus` | `status` | `vm` | zbudowane — rozszerzone o podgląd |
| 77 | Vm Design Studio Start | `VmDesignStudioStart` | `start` | `vm`: `running` na `ok`/`error` | zbudowane — rozszerzone o podgląd |
| 78 | Vm Design Studio Stop | `VmDesignStudioStop` | `stop` | `vm`: `stopped`/`error` | zbudowane — rozszerzone o podgląd |
| 79 | Vm Design Studio Exec | `VmDesignStudioExec` | `exec` | — | zbudowane |
| 80 | Vm Design Studio Upload | `VmDesignStudioUpload` | `upload` | — | zbudowane |
| 81 | Vm Design Studio Get | `VmDesignStudioGet` | `get` | — | zbudowane |
| 82 | Vm Design Studio Screenshot | `VmDesignStudioScreenshot` | `screenshot` | `vm` + `screenshot` (ścieżka PNG) | zbudowane — rozszerzone o podgląd |
| 83 | Vm Design Studio Input | `VmDesignStudioInput` | `input` | — | zbudowane |
| 84 | Vm Design Studio Sheet | `VmDesignStudioSheet` | `sheet` | `vm` + `sheet` (cel zapisu arkusza) | zbudowane — rozszerzone o podgląd |
| 85 | Vm Design Studio Render | `VmDesignStudioRender` | `render` | — | zbudowane |
| 86 | Vm Design Studio Preview | `VmDesignStudioPreview` | `preview` | `vm` + `url` (adres noVNC) | zbudowane — rozszerzone o podgląd |
| 87 | Vm Design Studio Profile | `VmDesignStudioProfile` | `profile` | — | zbudowane |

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

`PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider vm/tests` — serwer Danaco w osobnym procesie z mockiem `danaco-vm` na początku
PATH. Pliki: `test_vm_server`, `test_vm_catalog_links`, `test_vm_preview`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
