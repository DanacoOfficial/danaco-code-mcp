# Maszyny wirtualne (`native/vm`)

Natywne narzędzia Danaco Code CLI do pracy na maszynach wirtualnych Danaco: Linux (Debian 13), Windows 11, Android 15 i sandbox projektowy. Program zastępuje serwer MCP `vm`; każde wywołanie działa w tle, a wynik (także gotowość maszyny po starcie) rdzeń doręcza sam. Żadne narzędzie nie ma parametru oczekiwania.

Katalog: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm`. Eksport: `tools` z `index.ts` (43 narzędzia). Program importuje wyłącznie `native/core` i `native/safety`.

## Formy pracy

Każde z czterech środowisk (`linux`, `windows`, `android`, `design-studio`) działa w dwóch niezależnych, współistniejących formach, razem osiem trybów:

| Forma | Pole `form` | Znaczenie |
|---|---|---|
| lokalna | `local` | Kontener-maszyna budowany na hoście, na którym działa Code CLI, z jego zasobów, według tego samego stosu co maszyny Danaco. |
| chmura | `cloud` | Gotowa maszyna Danaco w osobnej chmurze każdego środowiska, osiągana zdalnie protokołem maszyn Danaco. |

Wybór formy w każdym wywołaniu narzędzia `Vm<Pula><Operacja>` (kolejno): pole `form`; forma, w której wystartowała sesja maszyny z tym samym `vm_session` (rejestr sesji `$DANACO_SESSION/native/vm/sessions.json`, nazwa pliku z `DANACO_TOOLS_VM_SESSIONS_FILE`); wartość `DANACO_TOOLS_VM_FORM_DEFAULT` (`auto`, `local`, `cloud`; `auto` wybiera `local`, gdy host obsłuży środowisko, w przeciwnym razie `cloud`). Nie istnieje przełącznik wyłączający jedną z form; sesje obu form działają jednocześnie, a sesja w chmurze może wewnątrz używać formy lokalnej.

Forma niedostępna na tym hoście (brak środowiska kontenerów, `/dev/kvm`, CPU, pamięci, dysku albo programów hosta; brak połączenia albo tokenu chmury) daje wynik błędu bez wykonania operacji: powody niedostępności, stan drugiej formy i kod wyjścia `DANACO_TOOLS_VM_UNAVAILABLE_CODE` (domyślnie 69). `Vm<Pula>Info` i `VmCatalog` podają stan obu form dla każdego środowiska.

Start tej samej maszyny (`vm_session`, w studiu także profil) w drugiej formie zastępuje wpis rejestru; zatrzymanie wywołane w formie innej niż wpis rejestru nie usuwa stanu sesji drugiej formy.

W tej rewizji backendy obu form, stosy formy lokalnej poza stosem android i klient VNC zgłaszają niedostępność z tekstem `not built into this revision`; pełne wykonanie dostarczają kolejne rewizje gałęzi `danacotools-vm`. Stos android formy lokalnej jest wbudowany (sekcja „Stos android formy lokalnej”).

## Narzędzia

`VmCatalog` oraz `Vm<Pula><Operacja>` dla pul `Linux`, `Windows`, `Android`, `DesignStudio`.

| Operacja | Pule | Parametry (poza `max_chars`, `form` i `vm_session`; `VmCatalog` nie ma `form` ani `vm_session`, `Info` nie ma `vm_session`) | Wynik |
|---|---|---|---|
| `VmCatalog` | — | `pool`, `pools`, `include_skill` (true), `section`, `occupancy` (false) | wiersz na pulę: system, liczba gniazd, znacznik odczytu skilla; wiersz `formy <środowisko>` ze stanem obu form; z `occupancy=true` wolne gniazda i kolejka w każdej dostępnej formie; z `pool` skrót opisu i ścieżka pliku z pełnym opisem i skillem |
| `Info` | wszystkie | `include_skill` (true), `section` | skrót opisu puli; skill w pliku sesji; odczyt zapisany w stanie sesji; wiersze `formy pracy` i `forma wywołania` (bez `section`) |
| `Status` | wszystkie | `unchanged_since` | 3 wiersze: gniazda z etagiem, kolejka, sesja własna (stan, gniazdo, czas, bezczynność od minuty, czas do samoczynnego zatrzymania); przy braku własnej nazwy innych sesji konta |
| `Start` | wszystkie | `upload_dir`, `ttl_min`, `get_on_stop`, `target_dir`; Android: `profile` (phone, tablet); DesignStudio: `profile`, `project` | `gotowa: pula/sesja po czasie`, wiersz z gniazdem i katalogiem pracy z odpowiedzi klienta (sesja już działająca jest oznaczona, zachowuje znaczniki przesyłów, a bez nowego `ttl_min` także dotychczasowy limit bezczynności z `get_on_stop` i `target_dir`), ostrzeżenia klienta |
| `Stop` | wszystkie | `plan_id`, `get_paths`, `target_dir`, `replace`, `idle_stop` | bez `plan_id` plan z niepobranymi plikami; z `plan_id` potwierdzenie z czasem pracy |
| `Exec` | wszystkie | `command` albo `commands`, `timeout_s` (1800), `cwd`, `env`, `stdin`, `output` (auto), `output_filter`, `quiet_on_success`, `progress_regex`; Windows: `desktop` | wiersz stanu `OK`/`EXIT`/`TIMEOUT kod czas` i koniec wyjścia |
| `Upload` | wszystkie | `source_dir`*, `replace`, `include`, `exclude`, `gitignore` | liczba plików, rozmiar, czas, ścieżka wykazu |
| `Get` | wszystkie | `paths`*, `target_dir`*, `replace`, `newer_only` | pliki z rozmiarem i skrótem |
| `Screenshot` | Windows, Android, DesignStudio | `path`, `attach`, `diff_since`, `region`, `scale` | ścieżka, wymiary, skrót, opcjonalnie procent i prostokąt zmian |
| `Input` | Windows, Android, DesignStudio | `actions`*, `screenshot_after`, parametry obrazu | `N/N akcji`, opcjonalnie wiersz zrzutu |
| `Install` | Android | `file`*, `run`, `package`, `activity`, `logcat_lines` | odpowiedź instalacji, po `run` potwierdzenie startu |
| `Run` | Android | `package`*, `activity`, `logcat_lines` | potwierdzenie startu albo dziennik pakietu po błędzie |
| `Ui` | Android | `find` | `tekst\|id-zasobu x,y` dla elementów klikalnych i z tekstem |
| `Logcat` | Android | `package`, `lines`, `filter`, `level` (W), `since_start` | dziennik bez powtórzeń, ślady stosu skrócone |
| `Sheet` | DesignStudio | `target`, `state`, `file`, parametry obrazu | identyfikator i ocena arkusza, opcjonalnie plik PNG |
| `Render` | DesignStudio | `path` albo `list` (`all`) albo `cancel_id` albo `fetch_id` z `target_dir`; `samples`, `resolution`, `frames`, `format`, `quality`, `fps`, `crf` | zwięzła odpowiedź zlecenia |
| `Preview` | DesignStudio | — | polecenie tunelu i adres podglądu |
| `Profile` | DesignStudio | `new_profile`* | potwierdzenie zmiany i gotowości sesji |

`*` oznacza parametr wymagany. Narzędzia puli `DesignStudio` mają dodatkowo `profile` (`graphics`, `web`, `3d`, `animation`, `video`). `vm_session` domyślnie równa się 8 pierwszym znakom identyfikatora sesji Code CLI.

Akcje `Input`: Windows i DesignStudio — `move {x, y}`, `click {x, y, button}` (bez współrzędnych klika w miejscu ostatniego `move` tej samej serii; bez `move` jest błędem), `type` (do 500 znaków, bez znaków sterujących), `paste` (raz na serię), `key`, `key_combo` (klawisze łączone zapisem klienta, np. `ctrl-s`), `pause` (najwyżej `DANACO_TOOLS_VM_INPUT_PAUSE_MAX_S`, domyślnie 1 s; dłuższa daje `ERR waiting_command`); Android — `tap`, `swipe`, `drag`, `scroll`, `type`, `key`.

## Zasady działania

- **Skill przed pracą.** `Start` i `Exec` zwracają `ERR skill_required`, dopóki w sesji nie wywołano `Vm<Pula>Info` albo `VmCatalog` z `pool` (wyłącznik Operatora: `DANACO_TOOLS_VM_SKILL_GUARD=0`).
- **Polecenia czekające.** `Exec` odrzuca `sleep`, `wait`, `watch`, `tail -f`, `read -t`, `Start-Sleep`, `Wait-Process`, `inotifywait` i pętle odpytujące (`ERR waiting_command`).
- **Zatrzymanie w dwóch krokach.** `Stop` bez `plan_id` niczego nie zatrzymuje: zwraca plan z wykazem plików katalogu pracy niepobranych od ostatniego `Get`. Plik jest pobrany, gdy zgadza się rozmiar i skrót treści SHA-256 policzony w maszynie (`sha256sum`, w puli Windows `Get-FileHash`); plik bez skrótu z maszyny jest wykazywany jako niepobrany. `Stop` z `plan_id` sprawdza, czy wykaz (ścieżki, rozmiary, czasy modyfikacji) się nie zmienił (`ERR plan_stale`), opcjonalnie pobiera `get_paths` do `target_dir` (błąd pobrania wstrzymuje zatrzymanie) i kończy sesję.
- **Pobranie bez cichego nadpisania.** `Get` pobiera do katalogu sesji i porównuje z `target_dir`. Istniejący plik o innej treści wstrzymuje cały zapis alarmem `!!! ALARM` z wykazem; `replace=true` nadpisuje transakcją `native/safety` z migawką (`op-N`), którą cofa `Undo`. Pliki chronione nie są zapisywane ani wysyłane.
- **Wysyłka przyrostowa.** `Upload` pamięta skróty plików wysłanych w sesji maszyny i wysyła tylko zmienione; `replace=true` wysyła wszystkie wybrane pliki jako kopię lustrzaną.
- **Samoczynne zatrzymanie.** `Start` z `ttl_min` ustawia zadanie odroczone rdzenia (`context.deferred`, nazwa `vm-ttl-<pula>-<skrót sesji>`), które w chwili upływu limitu bezczynności wywołuje `Vm<Pula>Stop` z `idle_stop=true` — bez udziału kolejnego wywołania narzędzia. Każda operacja na maszynie poza `Info` i `Status` przesuwa termin; operacja trwająca dłużej niż limit odracza zatrzymanie o pełny limit. Zatrzymanie poprzedza pobranie `get_on_stop` do `target_dir` (nieudane zostawia maszynę i daje wynik błędu), wynik przychodzi zdarzeniem `result` (`data.reason = "idle"`), a dziennik audytu dostaje zdarzenie `vm_idle_stop`. `idle_stop=true` przed upływem limitu niczego nie zatrzymuje i podaje pozostały czas. Tor zapasowy: gdy zadania odroczonego nie da się ustawić (limit `DANACO_TOOLS_CORE_DEFERRED_MAX`), wynik operacji kończy wiersz uwagi, a sesję po limicie zatrzymuje najbliższe wywołanie narzędzia maszyn.
- **Pliki.** Stan (`state.json`), rejestr sesji form (`sessions.json`), opisy pul (`pools/`), zrzuty (`screens/`), wykazy wysyłek (`uploads/`), drzewa interfejsu (`ui/`) leżą w `$DANACO_SESSION/native/vm/`.

## Ustawienia Operatora wspólne dla obu form (`DANACO_TOOLS_VM_<NAZWA>`)

Żadna zmienna nie wyłącza formy pracy. Wartość pusta albo nieczytelna (liczba ujemna, tekst w miejscu liczby) daje wartość domyślną.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `FORM_DEFAULT` | auto | forma wywołania bez pola `form` i bez sesji w rejestrze: `auto`, `local` albo `cloud`; inna wartość działa jak `auto` |
| `SESSIONS_FILE` | sessions.json | plik rejestru sesji form w `$DANACO_SESSION/native/vm/` |
| `UNAVAILABLE_CODE` | 69 | kod wyjścia wyniku formy niedostępnej i operacji odrzuconej przez backend bez zdolności |
| `TIMEOUT_CODE` | 124 | kod wyjścia operacji przerwanej po limicie czasu przez backend |
| `SKILL_GUARD` | włączona | wymóg odczytu skilla przed `Start` i `Exec` |
| `MAX_SESSIONS` | 4 | najwyższa liczba sesji maszyn jednej sesji Code CLI |
| `MAX_TTL_MIN` | 240 | górna granica `ttl_min` |
| `INPUT_PAUSE_MAX_S` | 1 | najdłuższa akcja `pause` |
| `START_QUEUE_S`, `START_TIMEOUT_S` | 21600, 300 | czas w kolejce i margines startu |
| `EXEC_TIMEOUT_DEFAULT_S`, `EXEC_TIMEOUT_MAX_S`, `CLIENT_MARGIN_S` | 1800, 7200, 60 | limity poleceń i margines limitu operacji ponad limit polecenia |
| `STATUS_TIMEOUT_S`, `STOP_TIMEOUT_S`, `TRANSFER_TIMEOUT_S`, `INSTALL_TIMEOUT_S`, `RUN_TIMEOUT_S`, `SHORT_TIMEOUT_S`, `TOUCH_TIMEOUT_S`, `RENDER_TIMEOUT_S`, `SHEET_TIMEOUT_S` | 60, 120, 1800, 900, 300, 120, 60, 600, 210 | limity czasu operacji w sekundach (`timeoutS` żądania) |
| `IMAGE_LIMIT_BYTES` | 3000000 | największy obraz dołączany przy `attach=true` |
| `UPLOAD_MAX_FILES`, `LISTING_MAX_FILES` | 20000, 5000 | limity liczby plików wysyłki i wykazu planu zatrzymania |
| `SESSION_CHARS`, `CAPTURE_CHARS` | 8, 2000000 | długość domyślnej sesji maszyny, bufor wyjścia operacji |

## Ustawienia formy lokalnej (`DANACO_VM_LOCAL_*`)

Katalog wzorców (`vms.json` i skille maszyn) jest parametrem formy lokalnej, a nie założeniem o hoście: gdy `DANACO_VM_LOCAL_CATALOG_DIR` zawiera `vms.json` na hoście Code CLI, katalog jest czytany wprost; w przeciwnym razie narzędzie po zgodzie bramki uprawnień (`sideEffects: network`, cel `<host>:<katalog>/`) kopiuje wykaz i skille z `CATALOG_HOST` do katalogu kopii nie częściej niż co `CATALOG_SYNC_INTERVAL_S`. Opisy pul i skille obowiązują obie formy, bo obie budują maszyny według tego samego stosu.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_CATALOG_DIR` | /danaco-nexus/danaco-programs/catalog | katalog wzorców na hoście katalogu (i na hoście Code CLI, gdy tam leży) |
| `DANACO_VM_LOCAL_CATALOG_HOST` | danaco-nexus | host, z którego kopiowany jest katalog leżący poza hostem Code CLI |
| `DANACO_VM_LOCAL_CATALOG_CACHE_DIR` | puste | katalog kopii; puste oznacza `$XDG_CACHE_HOME/danaco-programs/catalog` (bez `XDG_CACHE_HOME`: `$HOME/.cache/danaco-programs/catalog`) |
| `DANACO_VM_LOCAL_CATALOG_SYNC_PROGRAM` | rsync | program kopii uruchamiany przez `context.spawn` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_SHELL` | ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 | powłoka zdalna programu kopii (opcja `-e`) |
| `DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S` | 600 | najkrótszy odstęp między kopiami w sekundach |
| `DANACO_VM_LOCAL_CATALOG_SYNC_TIMEOUT_S` | 300 | limit czasu kopii w sekundach |

Ustawienia środowiska kontenerów, zasobów i stosów formy lokalnej oraz punktów połączenia chmur (`DANACO_VM_CLOUD_*`) wprowadzają backendy tych form; w tej rewizji backendy zgłaszają niedostępność, więc nie czytają innych zmiennych. Stos android czyta własną gałąź `DANACO_VM_LOCAL_ANDROID_*` (sekcja niżej).

Przydział maszyn profilu (`DANACO_ASSIGNMENT`, sekcja `vms`) ogranicza wykaz i narzędzia; pula spoza przydziału daje `ERR pool_not_assigned`.

## Stos android formy lokalnej (`DANACO_VM_LOCAL_ANDROID_*`)

Stos `ANDROID_STACK` (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/android.ts`, pomocniki `local/android-device.ts`, `android-image.ts`, `android-template.ts`, `android-slots.ts`, `android-operations.ts`, `android-input.ts`, `android-ui.ts`, `android-settings.ts`) odtwarza pulę android maszyn Danaco (`vm_broker/pool_android.py`, `pools/android/Dockerfile`) na hoście Code CLI: emulator Androida bez okna z KVM w kontenerze, sesja na warstwach qcow2 nad wzorcem AVD, adb wewnątrz kontenera. Każdy proces uruchamia środowisko kontenerów podane przez backend formy lokalnej (`ContainerRuntime.run`, czyli `context.spawn`); backend wskazuje też katalog stanu stosu (dalej `<stan>`). Wymagania wobec hosta (`requirements`): `/dev/kvm`, `CPUS` procesorów, `MEMORY_MB` pamięci i `DISK_GB` wolnego dysku, bez programów hosta poza środowiskiem kontenerów.

| Etap | Działanie |
|---|---|
| obraz | Gdy środowisko kontenerów nie zna obrazu `IMAGE`, stos buduje go poleceniem `build -t <IMAGE> -f - <stan>/image-context`, a przepis podaje na wejściu: `BASE_IMAGE`, pakiety `SYSTEM_PACKAGES` i `JAVA_PACKAGE`, Android SDK w `CONTAINER_SDK_DIR` (`cmdline-tools` z `CMDLINE_TOOLS_URL`, przez `sdkmanager` pakiety `SDK_PACKAGES` i `SYSTEM_IMAGE` po akceptacji licencji) oraz bundletool z `BUNDLETOOL_URL` w `CONTAINER_BUNDLETOOL`. Budowa jest jednorazowa, wymaga sieci i trwa kilkanaście minut; kroki budowy trafiają do notatki zadania. `SDK_DIR` podpina SDK hosta tylko do odczytu w miejscu SDK obrazu. |
| wzorzec AVD | Pierwszy start (brak `<stan>/template/avd/danaco.avd/userdata-qemu.img`) zakłada AVD `danaco` z obrazu systemu (bez Sklepu Play, kamer i dźwięku, zimny start), uruchamia go, ustawia urządzenie (bez animacji, ekran nie gaśnie, instalacja z adb bez weryfikacji, strefa `TIMEZONE`, język `LOCALE`), zapisuje sieć Wi-Fi `AndroidWifi`, restartuje system, zamyka go czysto i spłaszcza warstwy qcow2 programem `qemu-img` z SDK obrazu. Opis wzorca: `<stan>/template/WZORZEC.json` (data, Android, API, język, wersja emulatora, obraz systemu, ustawienia). Start równoległy czeka na budowę innego procesu (blokada `<stan>/template.lock` z numerem procesu; blokada procesu, który nie działa, jest zdejmowana). Nowy wzorzec buduje start po usunięciu `<stan>/template`. |
| sesja | Gniazdo `<stan>/slots/<n>` z zapisem `session.json` oraz katalogami `sesja` (AVD z dowiązaniami do obrazów wzorca, katalog domowy, pliki tymczasowe, klucz debug) i `wymiana` (`wejscie`, `wyjscie`). Liczba gniazd: `SLOTS`, ograniczone do liczby emulatorów, które pomieszczą procesory i pamięć hosta (`CPUS`, `MEMORY_MB`), co najmniej 1. Kontener `<CONTAINER_PREFIX>-<skrót>-<n>` (`<skrót>`: 8 znaków SHA-256 ścieżki katalogu stanu, więc kontenery różnych kont i hostów na wspólnym środowisku kontenerów się nie zderzają) z etykietami `danaco.vm.form=local`, `danaco.vm.environment=android`, `danaco.vm.slot=<n>`, `danaco.vm.session=<vm_session>`, urządzeniem `KVM_DEVICE`, kontem i grupą pliku procesu Code CLI oraz grupą pliku urządzenia KVM (podman: `--userns=keep-id`, `--group-add keep-groups`), bez uprawnień (`--cap-drop ALL`, `no-new-privileges`, `--pids-limit PIDS_LIMIT`). Montowania: wzorzec tylko do odczytu w `MOUNT_TEMPLATE`, `sesja` w `MOUNT_SESSION`, `wymiana` w `MOUNT_EXCHANGE`, narzędzia urządzenia w `MOUNT_DEVICE_TOOLS` (gdy istnieje `DEVICE_TOOLS_DIR/bin`). Emulator: `-no-window -no-audio -no-boot-anim -gpu GPU_MODE -no-metrics -ports CONSOLE_PORT,CONSOLE_PORT+1 -no-snapshot`. Po starcie systemu (`BOOT_TIMEOUT_S`): pulpit (`LAUNCHER_WAIT_S`), `adb root` (`ROOT_ATTEMPTS` prób po `ROOT_WAIT_S`), Wi-Fi z próbą `ping NETWORK_PROBE_HOST` (`NETWORK_WAIT_S`; brak sieci nie przerywa startu, wynik podaje przyczynę), narzędzia urządzenia w `DEVICE_BIN_DIR`. `ADB_PUBLISH_PORT` większe od 0 publikuje serwer adb gniazda `n` na `127.0.0.1:<ADB_PUBLISH_PORT + n - 1>`. Profile `phone` (`telefon`, ekran `PHONE_SCREEN`) i `tablet` (ekran `TABLET_SCREEN`) różnią się tylko ekranem w `config.ini` sesji. |
| kolejka | Przy zajętych gniazdach start czeka najwyżej `DANACO_TOOLS_VM_START_QUEUE_S` w kolejce plików `<stan>/queue`; gniazdo zajmuje pierwszy wpis żywego procesu. Gniazda porzucone (start przerwany razem z procesem, gotowa sesja bez działającego kontenera) są zwalniane przy każdym przejściu. Ponowny start tej samej `vm_session` przy działającej sesji zwraca `juz_trwala`; start trwający w innym wywołaniu jest przeczekiwany. |
| zatrzymanie | Usunięcie kontenera i katalogu gniazda (warstwy sesji, przesłane i pobierane pliki). |

| Operacja | Wykonanie |
|---|---|
| `status`, `pools` | Pola operacji `stan` maszyn Danaco: `gniazda`, `sesje` (`zadanie`, `gniazdo`, `profil`, `gotowa`, `trwa_s`, `bezczynna_s`, `kontener`), `kolejka`, `wolne_gb` (wolne miejsce podane przez backend), `wzorzec`, `obraz`, `maszyny`; sesja bez działającego kontenera ma `gotowa: false`. |
| `exec` | `setsid sh -c` w kontenerze z `timeout -s KILL <limit polecenia + EXEC_KILL_MARGIN_S>` i powłoką urządzenia przez adb, polecenie do `COMMAND_MAX_CHARS` znaków, `PATH` urządzenia uzupełniony o `DEVICE_BIN_DIR`; po limicie albo zatrzymaniu zadania grupa procesów w kontenerze dostaje `SIGKILL`, a wynik ma `timedOut` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. |
| `upload` | Archiwum tar.gz zgodne z archiwami maszyn Danaco rozpakowane do `wymiana/wejscie` (`MOUNT_EXCHANGE/wejscie` w kontenerze); `replace` czyści katalog; limity `TRANSFER_MAX_MB` i `DANACO_TOOLS_VM_UPLOAD_MAX_FILES`; wynik wymienia pakiety `.apk` i `.aab`. |
| `get` | Od 1 do `DOWNLOAD_MAX_PATHS` ścieżek w katalogach `DOWNLOAD_PREFIXES` (ścieżka względna liczy się od `/sdcard/`, bez `..` i znaków powłoki), wzorce przez `ls -d` do `DOWNLOAD_MAX_MATCHES` trafień, `adb pull` do `wymiana/wyjscie`, potem archiwum do katalogu docelowego ze ścieżką urządzenia (`sdcard/Download/raport.txt`). |
| `screenshot` | `adb exec-out screencap -p` do pliku katalogu `sesja`, kontrola sygnatury PNG, zapis w pliku docelowym hosta. |
| `input` | Jeden gest na żądanie: `input tap`, `input swipe … SWIPE_MS`, `input text` (od 1 do `TYPE_MAX_CHARS` znaków ASCII, odstęp jako `%s`), `input keyevent` (nazwy `enter`, `wstecz`, `back`, `esc`, `home`, `start`, `tab`, `del`, `backspace`, `delete`, `menu`, `aplikacje`, `app_switch`, `power`, `gora`, `dol`, `lewo`, `prawo`, `spacja`, `szukaj`, `glosniej`, `ciszej`, zapis `KEYCODE_…` albo kod liczbowy); współrzędne od 0 do `MAX_COORDINATE`; błąd gestu przerywa serię `VmAndroidInput`. |
| `install` | Plik z `wejscie` bez dowiązań na ścieżce. APK: pakiet z `apkanalyzer manifest application-id` (`APK_ANALYZER` względem SDK), `adb install -r -t -g`. AAB: klucz debug sesji (`CONTAINER_KEYTOOL`, hasło `DEBUG_KEYSTORE_PASS`), `bundletool build-apks` i `extract-apks` (`CONTAINER_JAVA`) dla specyfikacji urządzenia (ABI z `SYSTEM_IMAGE`, `LOCALE`, gęstość i API odczytane z urządzenia), `adb install-multiple`; pakiet z `bundletool dump manifest`. |
| `run` | Aktywność podana albo startowa z `cmd package resolve-activity`, `am start -W`, czas startu z `TotalTime`. |
| `ui` | `uiautomator dump`: elementy z tekstem, opisem albo klikalne, ze środkiem (`srodek`) i granicami, najwyżej `UI_MAX_ELEMENTS`. |
| `logcat` | `logcat -d -v threadtime -t <linie>` (bez `lines` `LOGCAT_LINES`, zakres `LOGCAT_LINES_MIN`–`LOGCAT_LINES_MAX`), proces pakietu (`pidof`), filtr znaczników; po wierszu `--- bufor awarii ---` bufor `crash` (`CRASH_LINES` wierszy); limity tekstu `LOG_MAX_CHARS` i `CRASH_MAX_CHARS`. |

Błąd operacji wraca jako wynik z kodem 1 i opisem po polsku w `stderr`; upływ `timeoutS` żądania daje `timedOut` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. Różnice wobec puli android maszyn Danaco: brak przekazania portów hosta (`host_ports`) i trybu `wzorzec` z zatwierdzaniem (wzorzec buduje pierwszy start), Android SDK, Java i bundletool pochodzą z obrazu stosu, a nie z katalogu programów hosta.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_ANDROID_IMAGE` | danaco/vm-local-android:1 | obraz stosu budowany lokalnie przy pierwszym starcie |
| `DANACO_VM_LOCAL_ANDROID_BASE_IMAGE` | debian:bookworm-slim@sha256:3783cc01769c7b2b1b83a5c5ad96c815348e28ed7da68e2e3687004faa906251 | obraz bazowy przepisu |
| `DANACO_VM_LOCAL_ANDROID_SYSTEM_PACKAGES` | libx11-6 libx11-xcb1 libxext6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libnss3 libdrm2 libgbm1 libpulse0 ca-certificates socat curl unzip | pakiety Debiana: biblioteki emulatora bez okna i programy budowy |
| `DANACO_VM_LOCAL_ANDROID_JAVA_PACKAGE` | openjdk-17-jre-headless | Java dla `sdkmanager`, `apkanalyzer`, `keytool` i bundletool |
| `DANACO_VM_LOCAL_ANDROID_CMDLINE_TOOLS_URL` | https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip | archiwum Android SDK Command-line Tools |
| `DANACO_VM_LOCAL_ANDROID_SDK_PACKAGES` | platform-tools emulator | pakiety `sdkmanager` poza obrazem systemu, rozdzielone odstępami |
| `DANACO_VM_LOCAL_ANDROID_SYSTEM_IMAGE` | system-images;android-35;google_apis;x86_64 | pakiet obrazu systemu; wyznacza platformę, znacznik i ABI AVD |
| `DANACO_VM_LOCAL_ANDROID_BUNDLETOOL_URL` | https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar | plik JAR bundletool |
| `DANACO_VM_LOCAL_ANDROID_BUILD_TIMEOUT_S` | 3600 | limit budowy obrazu w sekundach |
| `DANACO_VM_LOCAL_ANDROID_SDK_DIR` | puste | SDK hosta podpinane tylko do odczytu w miejscu SDK obrazu; puste oznacza SDK obrazu |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_SDK_DIR` | /sdk | katalog Android SDK w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_BUNDLETOOL` | /opt/bundletool/bundletool.jar | bundletool w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_APK_ANALYZER` | cmdline-tools/latest/bin/apkanalyzer | `apkanalyzer` względem katalogu SDK |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_JAVA` | java | program Java w kontenerze (bundletool) |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_KEYTOOL` | keytool | program `keytool` w kontenerze (klucz debug) |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_PREFIX` | danaco-vm-local-android | przedrostek nazw kontenerów `<przedrostek>-<skrót katalogu stanu>-<gniazdo>` i `<przedrostek>-<skrót katalogu stanu>-template` |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_SESSION` | /sesja | katalog sesji w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_TEMPLATE` | /wzorzec | katalog wzorca w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_EXCHANGE` | /wymiana | katalog wymiany plików w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_DEVICE_TOOLS` | /urzadzenie | katalog narzędzi urządzenia w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_KVM_DEVICE` | /dev/kvm | urządzenie KVM przekazywane do kontenera |
| `DANACO_VM_LOCAL_ANDROID_PIDS_LIMIT` | 4096 | limit procesów kontenera |
| `DANACO_VM_LOCAL_ANDROID_ADB_SERVER_PORT` | 5037 | port serwera adb w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_CONSOLE_PORT` | 5554 | port konsoli emulatora (numer urządzenia `emulator-<port>`) |
| `DANACO_VM_LOCAL_ANDROID_ADB_PUBLISH_PORT` | 0 | pierwszy port publikacji serwera adb na `127.0.0.1` (gniazdo `n`: port + n − 1); 0 bez publikacji |
| `DANACO_VM_LOCAL_ANDROID_SLOTS` | 2 | najwyższa liczba sesji naraz przed ograniczeniem zasobami hosta |
| `DANACO_VM_LOCAL_ANDROID_CPUS` | 4 | procesory emulatora (`hw.cpu.ncore`) i wymaganie wobec hosta |
| `DANACO_VM_LOCAL_ANDROID_MEMORY_MB` | 4096 | pamięć emulatora (`hw.ramSize`) i wymaganie wobec hosta |
| `DANACO_VM_LOCAL_ANDROID_HEAP_MB` | 512 | sterta maszyny wirtualnej Androida (`vm.heapSize`) |
| `DANACO_VM_LOCAL_ANDROID_DISK_GB` | 24 | wolny dysk wymagany na obraz, wzorzec i sesje |
| `DANACO_VM_LOCAL_ANDROID_DATA_PARTITION` | 8G | partycja danych AVD (`disk.dataPartition.size`) |
| `DANACO_VM_LOCAL_ANDROID_GPU_MODE` | swiftshader_indirect | tryb grafiki emulatora |
| `DANACO_VM_LOCAL_ANDROID_PHONE_SCREEN` | 1080x2400@420 | ekran profilu `phone`: szerokość, wysokość, dpi |
| `DANACO_VM_LOCAL_ANDROID_TABLET_SCREEN` | 1600x2560@320 | ekran profilu `tablet` |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR` | /danaco-nexus/danaco-programs/code/android-emulator/urzadzenie | katalog hosta z podkatalogiem `bin` narzędzi urządzenia; brak podkatalogu pomija krok |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_BIN_DIR` | /data/local/tmp/bin | katalog narzędzi w urządzeniu, dopisywany do `PATH` poleceń |
| `DANACO_VM_LOCAL_ANDROID_LOCALE` | pl-PL | język urządzenia we wzorcu i w specyfikacji AAB |
| `DANACO_VM_LOCAL_ANDROID_TIMEZONE` | Europe/Warsaw | strefa czasu urządzenia we wzorcu |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_PROBE_HOST` | example.org | nazwa sprawdzana przez `ping` po połączeniu Wi-Fi |
| `DANACO_VM_LOCAL_ANDROID_RUN_TIMEOUT_S` | 120 | limit startu kontenera |
| `DANACO_VM_LOCAL_ANDROID_STEP_TIMEOUT_S` | 120 | limit jednego kroku adb albo środowiska kontenerów |
| `DANACO_VM_LOCAL_ANDROID_PROBE_TIMEOUT_S` | 15 | limit jednej próby stanu urządzenia |
| `DANACO_VM_LOCAL_ANDROID_BOOT_TIMEOUT_S` | 240 | limit startu systemu sesji |
| `DANACO_VM_LOCAL_ANDROID_TEMPLATE_BOOT_TIMEOUT_S` | 300 | limit startu systemu przy budowie wzorca |
| `DANACO_VM_LOCAL_ANDROID_LAUNCHER_WAIT_S` | 60 | najdłuższe oczekiwanie na pulpit po starcie systemu |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_WAIT_S` | 60 | najdłuższe oczekiwanie na internet w urządzeniu |
| `DANACO_VM_LOCAL_ANDROID_ROOT_ATTEMPTS` | 3 | liczba prób `adb root` |
| `DANACO_VM_LOCAL_ANDROID_ROOT_WAIT_S` | 30 | oczekiwanie na uid 0 po jednej próbie |
| `DANACO_VM_LOCAL_ANDROID_SHUTDOWN_WAIT_S` | 120 | oczekiwanie na koniec kontenera po wyłączeniu wzorca |
| `DANACO_VM_LOCAL_ANDROID_SETTLE_S` | 5 | pauza po `adb root` i restarcie systemu przy budowie wzorca |
| `DANACO_VM_LOCAL_ANDROID_CONVERT_TIMEOUT_S` | 1800 | limit spłaszczenia jednego obrazu dysku |
| `DANACO_VM_LOCAL_ANDROID_POLL_MS` | 1000 | odstęp prób stanu urządzenia i kolejki w milisekundach |
| `DANACO_VM_LOCAL_ANDROID_EXEC_KILL_MARGIN_S` | 5 | margines `timeout -s KILL` ponad limit polecenia |
| `DANACO_VM_LOCAL_ANDROID_COMMAND_MAX_CHARS` | 16000 | najdłuższe polecenie urządzenia |
| `DANACO_VM_LOCAL_ANDROID_TYPE_MAX_CHARS` | 500 | najdłuższy tekst akcji `type` |
| `DANACO_VM_LOCAL_ANDROID_SWIPE_MS` | 300 | czas gestu przesunięcia |
| `DANACO_VM_LOCAL_ANDROID_MAX_COORDINATE` | 8192 | największa współrzędna gestu |
| `DANACO_VM_LOCAL_ANDROID_LOGCAT_LINES` | 500 | liczba wierszy dziennika bez pola `lines` |
| `DANACO_VM_LOCAL_ANDROID_LOGCAT_LINES_MIN` | 10 | najmniejsza liczba wierszy dziennika |
| `DANACO_VM_LOCAL_ANDROID_LOGCAT_LINES_MAX` | 5000 | największa liczba wierszy dziennika |
| `DANACO_VM_LOCAL_ANDROID_CRASH_LINES` | 200 | liczba wierszy bufora awarii |
| `DANACO_VM_LOCAL_ANDROID_LOG_MAX_CHARS` | 400000 | limit znaków dziennika w wyniku |
| `DANACO_VM_LOCAL_ANDROID_CRASH_MAX_CHARS` | 50000 | limit znaków bufora awarii w wyniku |
| `DANACO_VM_LOCAL_ANDROID_UI_MAX_ELEMENTS` | 300 | najwyższa liczba elementów drzewa interfejsu |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_PREFIXES` | /sdcard/ /storage/emulated/0/ /data/local/tmp/ | katalogi urządzenia dozwolone dla pobrania, rozdzielone odstępami |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_MAX_PATHS` | 50 | najwyższa liczba ścieżek pobrania |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_MAX_MATCHES` | 200 | najwyższa liczba trafień wzorca jednej ścieżki |
| `DANACO_VM_LOCAL_ANDROID_TRANSFER_MAX_MB` | 2048 | limit wielkości wysyłki i pobrania |
| `DANACO_VM_LOCAL_ANDROID_DEBUG_KEYSTORE_PASS` | android | hasło klucza debug podpisującego APK z AAB (jawne jak w Android SDK) |

## Kontrakt backendów form

Narzędzia składają żądania niezależne od formy, a wykonanie należy do backendu formy wybranej dla wywołania. Integrator albo test podłącza backendy obu form interfejsem `vm_backends` (`context.service`, wartość `{ local: VmBackend, cloud: VmBackend }`); bez niego działają backendy wbudowane (`createBackends`).

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/requests.ts` | `VmRequest { environment, vmSession, profile, timeoutS, operation }`, unia `VmOperation`, akcje `PointerAction` (VNC) i `TouchAction` (dotyk), `RenderRequest`, `RenderOptions` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/backend.ts` | `VmBackend { form, capability(environment, context, settings), execute(call) }`, `FormCapability { form, environment, available, reasons, details }`, `BackendCall { request, context, settings, progress, output? }`, `VmResult { code, stdout, stderr, timedOut, durationMs }`, `resolveBackends`, `BACKENDS_SERVICE` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/forms.ts` | pole `form`, rejestr sesji, wybór formy, odmowa formy niedostępnej, stan form w `Info` i `VmCatalog` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/archive.ts` | `packDirectory`, `unpackArchive`, `relativeParts`, `ArchiveError`: tar.gz zgodny z archiwami maszyn Danaco (bez dowiązań, bez wyjścia poza katalog, limity) |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/branches.ts` | przedrostki gałęzi `DANACO_TOOLS_VM_`, `DANACO_VM_LOCAL_`, `DANACO_VM_CLOUD_` i odczyt gałęzi `readBranch` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/backend.ts`, `cloud/backend.ts` | backendy formy lokalnej i chmury |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/stack.ts`, `local/stacks.ts` | kontrakt stosu formy lokalnej (`LocalStack`, `StackRequirements`, `HostResources`, `ContainerRuntime`, `LocalContext`) i stosy czterech środowisk |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/linux.ts`, `windows.ts`, `android.ts`, `studio.ts` | stosy środowisk formy lokalnej |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/vnc.ts` | klient VNC formy lokalnej: `vncScreenshot(target)` (PNG), `vncInput(target, actions)` |

Zasady kontraktu:

1. `capability` nie rzuca wyjątków i trwa krótko; wyjątek jest traktowany jak niedostępność z treścią wyjątku jako powodem. Pola `details` opisują host (formy lokalnej) albo połączenie (chmury) w parach nazwa–wartość.
2. `execute` na hoście bez zdolności zwraca kod `UNAVAILABLE_CODE` z powodem w `stderr`; przekroczenie `timeoutS` daje `timedOut: true` i kod `TIMEOUT_CODE`; komunikaty postępu trafiają do `progress` (do 200 znaków), wiersze wyjścia polecenia do `output`.
3. `stdout` udanej operacji niesie dokument JSON pola `wynik` ramki `koniec` protokołu maszyn Danaco (nazwy pól tego protokołu: `sesje`, `kolejka`, `gniazda`, `zadanie`, `gotowa`, `gniazdo`, `trwa_s`, `bezczynna_s`, `profil`, `wolne_gb`, `juz_trwala`, `katalog_pracy`, `pakiet`, `arkusz_id`, `ocena`, `plik`, `pominiete`); operacje `exec` i `logcat` zwracają tekst wyjścia, a `exec` kod wyjścia polecenia.
4. Ścieżki `sourceDir`, `targetDir`, `targetFile` i `project` leżą na hoście Code CLI: `download` zapisuje pliki w `targetDir`, `screenshot` i `sheet` zapisują PNG w `targetFile` (pusty `targetFile` operacji `sheet` oznacza sam stan), odbiór renderu zapisuje wynik w `targetDir/render-<id>`.
5. Profile w żądaniu mają nazwy publiczne (`graphics`, `web`, `3d`, `animation`, `video`; urządzenie `phone`, `tablet`); nazwy profili maszyn Danaco podają `STUDIO_PROFILES` i `ANDROID_PROFILES` w `names.ts`.

## Ulepszenia względem MCP

| Obszar | MCP | Natywnie |
|---|---|---|
| Oczekiwanie | `wait_s` w `Start`, `Sheet`, `Render` | brak; gotowość doręcza rdzeń, etapy kolejki i rozruchu trafiają do zdarzeń stanu |
| Znaki | JSON z wcięciami, limit 10 000 znaków, skill w wyniku | zapis `klucz: wartość` bez pól pustych, limit 1000 znaków, skill i pełny opis w pliku sesji |
| Liczba wywołań | osobno `Start` i `Upload`; `Install` i `Run`; `Input` i `Screenshot`; `Get` i `Stop` | `upload_dir`, `run`, `screenshot_after`, `get_paths` łączą je w jedno wywołanie; `commands` wykonuje serię poleceń |
| Przesył | cały katalog przy każdej wysyłce | tylko pliki zmienione, wzorce `include` i `exclude`, `.gitignore`, pomijanie plików chronionych |
| Bezpieczeństwo danych | `Stop` usuwa maszynę od razu; `Get` nadpisuje pliki | plan z niepobranymi plikami; alarm przed nadpisaniem, migawka i `Undo` |
| Ekran | obraz zawsze w wyniku | ścieżka, wymiary, skrót; `diff_since`, `region`, `scale`, `attach` |
| Android | pełne drzewo interfejsu, cały dziennik | elementy klikalne z `find`, poziom `W`, skrócone ślady stosu, `since_start`, dziennik pakietu po nieudanym starcie |
| Sterowanie Operatora | brak | limit sesji, limit `ttl_min`, próg pauzy, wyłącznik strażnicy skilla |

## Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
bun test vm --coverage
```

Testy używają backendów zastępczych obu form (`tests/helpers.ts`, klasa `StubBackend` podłączana jako `vm_backends`) i nie uruchamiają maszyn, kontenerów ani połączeń sieciowych. Wybór formy, rejestr sesji i ścieżkę formy niedostępnej sprawdza `tests/forms.test.ts`, archiwa `tests/archive.test.ts`, szkielety backendów, stosów i klienta VNC `tests/contract.test.ts`, a udaną kopię katalogu wzorców skrypt `tests/fixtures/rsync` (źródło pod korzeniem `DANACO_TEST_CATALOG_ROOT`). Stos android formy lokalnej sprawdzają `tests/android-local.test.ts` (narzędzia `VmAndroid*` z formy `local` przez stos: budowa obrazu, wzorzec AVD, sesja, polecenia z limitem czasu, przesył, instalacja APK i AAB, gesty, drzewo interfejsu, dziennik, kolejka, nieudany start) i `tests/android-parts.test.ts` (ustawienia, przepis obrazu, konfiguracja AVD, gesty, drzewo interfejsu); mock dockera `tests/fixtures/docker` jest kopiowany do katalogu w `$TMPDIR` na początku `PATH`, trzyma stan w pliku `DANACO_TEST_DOCKER_STATE` (wywołania w `<stan>.log`) i nie uruchamia kontenerów ani emulatora; `DANACO_TEST_DOCKER_MODE` (`crash`, `build-fail`) wywołuje awarię emulatora albo budowy.

## Pomiar względem MCP

Pomiar `bun bench/run.ts` (mediana z 5 pomiarów, 2026-11-19, maszyny zatrzymane):

| Scenariusz | MCP | Natywnie przed poprawką | Natywnie po poprawce |
|---|---|---|---|
| `VmCatalog` (wykaz) | 2,6–4,7 ms, 2150 zn. | 130,5 ms, 844 zn. | 0,85 ms, 730 zn. |
| `VmCatalog` z zajętością (MCP: wykaz i cztery `Status`) | 346–360 ms, 5854 zn. | 127,2 ms, 845 zn. | 124,2 ms, 845 zn. (`occupancy=true`) |
| `VmLinuxInfo` | 2,4–2,5 ms, 10193 zn. | 0,49 ms, 875 zn. | 0,52 ms, 875 zn. |
| `VmLinuxStatus` | 78,6–81,7 ms, 617 zn. | 85,0 ms, 96 zn. | 68,8 ms, 96 zn. |

Pomiar dotyczy rewizji sprzed podziału na formy, w której czas `Status` i `VmCatalog` z zajętością wyznaczał start procesu klienta `danaco-vm` (60–80 ms); backendy form łączą się bez procesu pośrednika i wymagają nowego pomiaru po wbudowaniu. Operacje wymagające uruchomionej maszyny nie były mierzone (gniazda są wspólne dla wszystkich sesji serwera).

## Ograniczenia

- Zadanie odroczone żyje w procesie Code CLI: po zakończeniu procesu termin przejmuje następny wykonawca tej samej sesji; do tego czasu sesję ogranicza limit bezczynności samej puli.
- Akcje `drag` i `scroll` istnieją tylko w puli Android; ekran VNC maszyn przyjmuje wyłącznie `move`, `click`, `type`, `paste`, `key`, `pause` (`PointerAction`).
- Plan `Stop` puli Android nie zawiera wykazu niepobranych plików: urządzenie nie ma jednego katalogu pracy.
- `since_start` w `Logcat` porównuje wiersze z czasem urządzenia odczytanym przy `Run`; gdy urządzenie go nie poda, z zegarem serwera.
- Kształty odpowiedzi klienta (`strefy`, `stan`, `start`, `ui`, `instaluj`, `podglad`, akcje VNC) są zgodne z kodem usługi maszyn i z odpowiedziami `strefy` oraz `stan` działającej usługi; operacje na uruchomionej maszynie mają testy wyłącznie na mocku klienta.
- `region`, `scale` i `diff_since` obsługują PNG 8-bitowy bez przeplotu.
- Nazwa pakietu po `Install` pochodzi z odpowiedzi klienta (pole `pakiet`); gdy jej brak, `run=true` wymaga pola `package`.
