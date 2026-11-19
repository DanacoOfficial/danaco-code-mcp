# Plugin vm — Maszyny wirtualne

Sesje maszyn Linux, Windows, Android i Design Studio: start, polecenia, pliki, ekran i zatrzymanie.

| | |
|---|---|
| **Nazwa** | `vm` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Vm` |
| **Programy** | `vm` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `VmAndroidExec` | `vm` | — | — |
| `VmAndroidGet` | `vm` | — | — |
| `VmAndroidInfo` | `vm` | — | — |
| `VmAndroidInput` | `vm` | — | — |
| `VmAndroidInstall` | `vm` | — | — |
| `VmAndroidLogcat` | `vm` | — | — |
| `VmAndroidRun` | `vm` | — | — |
| `VmAndroidScreenshot` | `vm` | — | — |
| `VmAndroidStart` | `vm` | — | — |
| `VmAndroidStatus` | `vm` | — | — |
| `VmAndroidStop` | `vm` | — | — |
| `VmAndroidUi` | `vm` | — | — |
| `VmAndroidUpload` | `vm` | — | — |
| `VmCatalog` | `vm` | — | — |
| `VmDesignStudioExec` | `vm` | — | — |
| `VmDesignStudioGet` | `vm` | — | — |
| `VmDesignStudioInfo` | `vm` | — | — |
| `VmDesignStudioInput` | `vm` | — | — |
| `VmDesignStudioPreview` | `vm` | — | — |
| `VmDesignStudioProfile` | `vm` | — | — |
| `VmDesignStudioRender` | `vm` | — | — |
| `VmDesignStudioScreenshot` | `vm` | — | — |
| `VmDesignStudioSheet` | `vm` | — | — |
| `VmDesignStudioStart` | `vm` | — | — |
| `VmDesignStudioStatus` | `vm` | — | — |
| `VmDesignStudioStop` | `vm` | — | — |
| `VmDesignStudioUpload` | `vm` | — | — |
| `VmLinuxExec` | `vm` | — | — |
| `VmLinuxGet` | `vm` | — | — |
| `VmLinuxInfo` | `vm` | — | — |
| `VmLinuxStart` | `vm` | — | — |
| `VmLinuxStatus` | `vm` | — | — |
| `VmLinuxStop` | `vm` | — | — |
| `VmLinuxUpload` | `vm` | — | — |
| `VmWindowsExec` | `vm` | — | — |
| `VmWindowsGet` | `vm` | — | — |
| `VmWindowsInfo` | `vm` | — | — |
| `VmWindowsInput` | `vm` | — | — |
| `VmWindowsScreenshot` | `vm` | — | — |
| `VmWindowsStart` | `vm` | — | — |
| `VmWindowsStatus` | `vm` | — | — |
| `VmWindowsStop` | `vm` | — | — |
| `VmWindowsUpload` | `vm` | — | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_VM_CAPTURE_CHARS` | 2000000 | długość domyślnej sesji, bufor wyjścia klienta, odświeżanie kopii katalogu | `vm/README.md` |
| `DANACO_TOOLS_VM_CATALOG_DIR` | katalog nexusa | położenie `vms.json` i skilli; tryb `remote` odświeża kopię poleceniem `rsync` po zgodzie bramki uprawnień | `vm/README.md` |
| `DANACO_TOOLS_VM_CATALOG_MODE` | katalog nexusa | położenie `vms.json` i skilli; tryb `remote` odświeża kopię poleceniem `rsync` po zgodzie bramki uprawnień | `vm/README.md` |
| `DANACO_TOOLS_VM_CLIENT` | danaco-vm | polecenie klienta maszyn | `vm/README.md` |
| `DANACO_TOOLS_VM_CLIENT_MARGIN_S` | 60 | limity poleceń | `vm/README.md` |
| `DANACO_TOOLS_VM_EXEC_TIMEOUT_DEFAULT_S` | 1800 | limity poleceń | `vm/README.md` |
| `DANACO_TOOLS_VM_EXEC_TIMEOUT_MAX_S` | 7200 | limity poleceń | `vm/README.md` |
| `DANACO_TOOLS_VM_IMAGE_LIMIT_BYTES` | 3000000 | największy obraz dołączany przy `attach=true` | `vm/README.md` |
| `DANACO_TOOLS_VM_INPUT_PAUSE_MAX_S` | 1 | najdłuższa akcja `pause` | `vm/README.md` |
| `DANACO_TOOLS_VM_INSTALL_TIMEOUT_S` | 900 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_LISTING_MAX_FILES` | 5000 | limity liczby plików wysyłki i wykazu planu zatrzymania | `vm/README.md` |
| `DANACO_TOOLS_VM_MAX_SESSIONS` | 4 | najwyższa liczba sesji maszyn jednej sesji Code CLI | `vm/README.md` |
| `DANACO_TOOLS_VM_MAX_TTL_MIN` | 240 | górna granica `ttl_min` | `vm/README.md` |
| `DANACO_TOOLS_VM_NEXUS_CATALOG` | katalog nexusa | położenie `vms.json` i skilli; tryb `remote` odświeża kopię poleceniem `rsync` po zgodzie bramki uprawnień | `vm/README.md` |
| `DANACO_TOOLS_VM_NEXUS_HOST` | katalog nexusa | położenie `vms.json` i skilli; tryb `remote` odświeża kopię poleceniem `rsync` po zgodzie bramki uprawnień | `vm/README.md` |
| `DANACO_TOOLS_VM_RENDER_TIMEOUT_S` | 600 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_RUN_TIMEOUT_S` | 300 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SESSION_CHARS` | 8 | długość domyślnej sesji, bufor wyjścia klienta, odświeżanie kopii katalogu | `vm/README.md` |
| `DANACO_TOOLS_VM_SHEET_TIMEOUT_S` | 210 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SHORT_TIMEOUT_S` | 120 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SKILL_GUARD` | włączona | wymóg odczytu skilla przed `Start` i `Exec` | `vm/README.md` |
| `DANACO_TOOLS_VM_START_QUEUE_S` | 21600 | czas w kolejce i margines startu | `vm/README.md` |
| `DANACO_TOOLS_VM_START_TIMEOUT_S` | 300 | czas w kolejce i margines startu | `vm/README.md` |
| `DANACO_TOOLS_VM_STATUS_TIMEOUT_S` | 60 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_STOP_TIMEOUT_S` | 120 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SYNC_INTERVAL_S` | 600 | długość domyślnej sesji, bufor wyjścia klienta, odświeżanie kopii katalogu | `vm/README.md` |
| `DANACO_TOOLS_VM_SYNC_TIMEOUT_S` | 300 | długość domyślnej sesji, bufor wyjścia klienta, odświeżanie kopii katalogu | `vm/README.md` |
| `DANACO_TOOLS_VM_TOUCH_TIMEOUT_S` | 60 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_TRANSFER_TIMEOUT_S` | 1800 | limity czasu klienta w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_UPLOAD_MAX_FILES` | 20000 | limity liczby plików wysyłki i wykazu planu zatrzymania | `vm/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
