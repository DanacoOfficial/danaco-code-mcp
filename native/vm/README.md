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

W tej rewizji forma lokalna ma rdzeń (wykrycie środowiska kontenerów i zasobów hosta, katalog stanu, gniazda, etykiety, porty, SSH) oraz stosy `linux` i `windows` (rozdział „Forma lokalna”). Stosy `android` i `design-studio`, klient VNC i backend chmury zgłaszają niedostępność z tekstem `not built into this revision`; ich wykonanie dostarczają kolejne rewizje.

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

Ustawienia rdzenia i stosów formy lokalnej opisuje rozdział „Forma lokalna”. Punkty połączenia chmur (`DANACO_VM_CLOUD_*`) wprowadza backend chmury; w tej rewizji zgłasza on niedostępność i nie czyta innych zmiennych.

## Forma lokalna

Backend `local` (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/backend.ts`) buduje maszynę jako kontener na hoście, na którym działa Code CLI, z zasobów tego hosta i według stosu maszyn Danaco: QEMU/KVM w kontenerze, wzorzec tylko do odczytu i jednorazowa warstwa różnicowa qcow2 sesji. Procesy (środowisko kontenerów, `ssh`, `ssh-keygen`) uruchamia wyłącznie `context.spawn`, a odstępy oczekiwania odmierza `context.clock`. Forma działa na każdym hoście z Code CLI, który ma środowisko kontenerów, KVM i zasoby wymagane przez stos; host bez nich zgłasza powody i wskazuje formę `cloud`.

### Zdolność hosta

`capability` (wynik w `Vm<Pula>Info`, w `VmCatalog` i w odmowie formy) sprawdza kolejno:

| Warunek | Źródło | Powód niedostępności (przykład) |
|---|---|---|
| środowisko kontenerów | `DANACO_VM_LOCAL_RUNTIME` (`auto`, `docker`, `podman`) i kolejność `DANACO_VM_LOCAL_RUNTIME_ORDER`; program szukany na `PATH` wywołania i sprawdzany poleceniem `<program> info` | `środowisko kontenerów docker: brak programu na PATH`; `środowisko kontenerów docker (/usr/bin/docker info): Cannot connect to the Docker daemon …` |
| KVM | odczyt i zapis `DANACO_VM_LOCAL_KVM_DEVICE`, gdy stos wymaga KVM | `wirtualizacja KVM niedostępna: brak urządzenia /dev/kvm`; `… brak dostępu do /dev/kvm (odczyt i zapis, EACCES)` |
| procesor | liczba wątków hosta wobec `<STOS>_MIN_CPUS` | `za mało wątków procesora: host 2, wymagane 4` |
| pamięć | pamięć całkowita hosta wobec `<STOS>_MIN_MEMORY_MB` | `za mało pamięci: host 2048 MB, wymagane 4096 MB` |
| dysk | wolne miejsce systemu plików katalogu stanu wobec `<STOS>_MIN_DISK_GB` | `za mało wolnego miejsca w /home/a/.local/share/danaco-code/vm/windows: 12.5 GB, wymagane 64 GB` |
| programy hosta | `DANACO_VM_LOCAL_SSH_PROGRAM` i `DANACO_VM_LOCAL_SSH_KEYGEN_PROGRAM` na `PATH` wywołania | `brak programów hosta na PATH: ssh, ssh-keygen` |

Udana próba `info` obowiązuje przez `DANACO_VM_LOCAL_RUNTIME_PROBE_TTL_S` sekund i jest wspólna dla równoległych sprawdzeń; nieudana jest powtarzana przy następnym sprawdzeniu. Host bez zdolności nie wykonuje operacji: wynik ma kod `DANACO_TOOLS_VM_UNAVAILABLE_CODE`, powody i stan formy `cloud`, a przy `DANACO_TOOLS_VM_FORM_DEFAULT=auto` wywołanie bez pola `form` trafia do chmury. Pole `details` dostępnej formy: `host`, `runtime` (rodzaj i ścieżka programu), `cpus`, `memory_mb`, `disk_free_gb`, `state_dir`.

### Maszyna, gniazda i stan

| Element | Zasada |
|---|---|
| katalog stanu | `DANACO_VM_LOCAL_STORAGE_DIR`, a pusty: `$XDG_DATA_HOME/danaco-code/vm`, bez `XDG_DATA_HOME`: `$HOME/.local/share/danaco-code/vm`; podkatalog na środowisko (`linux`, `windows`, `android`, `design-studio`) z `template/` (wzorzec i `WZORZEC.json`), `sessions/<nazwa kontenera>/` (warstwa sesji, `session.json` z gniazdem, portami i czasami, `known_hosts`) i `template-build/` (budowa wzorca, zarazem blokada przed drugą budową) |
| klucz SSH hosta | `<katalog stanu>/<DANACO_VM_LOCAL_SSH_KEY_FILE>`, ed25519 tworzony przez `ssh-keygen` przy pierwszym użyciu, prawa 0600 przywracane przy każdym użyciu; klucz publiczny trafia do wzorca, a wzorzec zbudowany dla innego klucza jest budowany ponownie |
| nazwa kontenera | `<CONTAINER_PREFIX>-<środowisko>-<sesja>[-<profil>]`, np. `danaco-vm-linux-abcd1234`; znaki spoza `[a-z0-9-]` zamieniane na `-`, a nazwa zmieniona przez ten zapis dostaje 6 znaków skrótu SHA-256 sesji; kontener budowy wzorca: `<CONTAINER_PREFIX>-<środowisko>-template` |
| etykiety | `<LABEL_PREFIX>.form=local`, `.environment`, `.session` (dokładna wartość `vm_session`), `.profile`, `.slot`, `.started` (ms), `.account`, `.kind` (`session` albo `template`), `.state` (katalog sesji) |
| porty | publikowane wyłącznie na `DANACO_VM_LOCAL_BIND_ADDRESS` pod portami efemerycznymi hosta (`-p 127.0.0.1::22`); port hosta odczytuje `<program> port` i zapisuje `session.json` |
| gniazda | najwyżej `DANACO_VM_LOCAL_SLOTS` działających sesji środowiska na hoście (0 działa jak 1); start bez wolnego gniazda kończy się błędem `brak wolnego gniazda puli <pula> na tym hoście (zajęte N/N: <sesje>)`; forma lokalna nie ma kolejki (`kolejka: []`) |
| przydział zasobów | vCPU: `DANACO_VM_LOCAL_CPU_SHARE_PCT` % wątków hosta, pamięć: `DANACO_VM_LOCAL_MEMORY_SHARE_PCT` % pamięci hosta, oba w granicach `<STOS>_MIN_*` i `<STOS>_MAX_*`; odpowiedź startu podaje pole `przydzial` |
| stan puli | `Status` i `VmCatalog` z `occupancy=true` czytają sesje z etykiet kontenerów (`<program> ps` i `inspect`), więc widzą maszyny wszystkich sesji Code CLI tego konta na hoście; `wolne_gb` i `wolumen_gb` dotyczą systemu plików katalogu stanu, pole `wzorzec` opisuje wzorzec środowiska |
| sesja trwająca | `Start` sesji, której kontener działa i jest gotowy, zwraca `juz_trwala: true` bez ponownego startu; kontener zatrzymany albo niegotowy jest usuwany i sesja startuje od nowa |
| koniec | `Stop` usuwa kontener (`rm -f`) i katalog sesji; pliki zapisane w kontenerze przez konto `root` usuwa jednorazowy kontener z `DANACO_VM_LOCAL_PURGE_COMMAND`; brak sesji daje odpowiedź `{"sesja": null}` |
| limit czasu | po `timeoutS` żądania backend przerywa procesy operacji i zwraca `timedOut: true` z kodem `DANACO_TOOLS_VM_TIMEOUT_CODE`; nieudany albo przerwany start usuwa kontener i katalog sesji |
| błąd operacji | kod `DANACO_VM_LOCAL_ERROR_CODE` z opisem w `stderr` (odpowiednik ramki `koniec` z `ok=false` maszyn Danaco) |
| obrazy i sieć | brakujący obraz kontenera jest pobierany (`pull`) po zgodzie bramki uprawnień (`sideEffects: network`, cel: nazwa obrazu); pobranie obrazu Debiana (cel: `DANACO_VM_LOCAL_LINUX_SOURCE_URL`) i instalacja Windows z sieci (cel: obraz stosu) również wymagają zgody |

### Stos linux

Odpowiednik maszyny Linux Danaco: QEMU/KVM w kontenerze z obrazu `DANACO_VM_LOCAL_LINUX_IMAGE` (obraz z QEMU i `qemu-img`), Debian 13 z kontem `danaco` (sudo bez hasła), katalogi `/home/danaco/praca` i `/home/danaco/programy`, sieć SLIRP wewnątrz kontenera (adres `10.0.2.2` w maszynie to pętla zwrotna kontenera), bez ekranu.

1. Wzorzec przy pierwszym starcie albo po zmianie klucza SSH hosta: plik sum `SOURCE_CHECKSUMS` i obraz chmurowy `SOURCE_IMAGE` spod `SOURCE_URL` w `installed-software/` (obraz z niezgodnym skrótem SHA-512 jest usuwany), kopia powiększona do `DISK_GB` GB (dysk cienki), pierwszy start z cloud-init (dane NoCloud z serwera `SEED_COMMAND` w kontenerze, adres w `SEED_SMBIOS`: konto z kluczem hosta, pakiety `PACKAGES`, `TIMEZONE`, `LOCALE`, katalogi pracy, wyłączenie), zapis `qemu-img convert` do `template/dysk.qcow2` z `WZORZEC.json`. Konsola maszyny bez śladu cloud-init przerywa budowę; postęp (minuty cloud-init) trafia do notatek zadania.
2. Sesja: warstwa `sessions/<nazwa>/dysk.qcow2` (`qemu-img create -b /wzorzec/dysk.qcow2`), kontener na koncie z `DANACO_VM_LOCAL_DOCKER_HOST_ID` albo `DANACO_VM_LOCAL_PODMAN_HOST_ID`, z dostępem do KVM i argumentami `RUN_ARGS`, port `FORWARD_PORT` kontenera przekierowany do SSH maszyny; gotowość to odpowiedź `echo gotowe` przez SSH w czasie `START_S`, po niej odpowiedź startu z polami `system`, `vcpu`, `ram_gb`, `katalog_pracy`, `programy`.
3. `Exec`: `bash -lc` w katalogu pracy przez `setsid` i `timeout -s KILL` (limit polecenia plus `KILL_MARGIN_S`); po przekroczeniu limitu polecenia cała grupa procesów w maszynie dostaje `KILL`, wynik ma `timedOut: true` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. Polecenie ma od 1 do `COMMAND_MAX_CHARS` znaków.
4. `Upload` i `Get`: tar.gz w Base64 przez SSH (`base64 -d | tar -xzf -` w maszynie; `tar --hard-dereference -chzf - | base64 -w 0` z maszyny); `replace=true` czyści katalog pracy przed wysyłką; ścieżki pobrania (najwyżej `DANACO_VM_LOCAL_DOWNLOAD_MAX_PATHS`) bez `..`, bez ścieżek bezwzględnych i bez znaków powłoki; archiwum sprawdza `archive.ts` (bez dowiązań, limity `DANACO_VM_LOCAL_UPLOAD_MAX_MB`, `DANACO_VM_LOCAL_RESULTS_MAX_MB`, `DANACO_VM_LOCAL_ARCHIVE_MAX_FILES`).

### Stos windows

Odpowiednik maszyny Windows Danaco (`dockurr/windows`, QEMU/KVM): Windows 11 z kontem `danaco`, OpenSSH z PowerShell jako powłoką, katalog pracy `C:\praca`, ekran VNC na porcie 5900 kontenera, podgląd w przeglądarce na porcie 8006 i RDP na porcie 3389.

1. Wzorzec przy pierwszym starcie albo po zmianie klucza SSH hosta: plik konta `<katalog stanu>/windows/account.env` (`USERNAME` i losowe `PASSWORD` z `PASSWORD_BYTES` bajtów, prawa 0600, przekazywany kontenerowi przez `--env-file`, nigdy w argumentach ani w środowisku Code CLI), skrypt `oem/install.bat` (OpenSSH, klucz hosta w `administrators_authorized_keys`, PowerShell jako powłoka SSH, bez uśpienia i blokady ekranu), instalacja dockur do `template-build/` z notatką postępu co `TEMPLATE_POLL_S` i adresem podglądu instalacji, gotowość po odpowiedzi SSH (do `TEMPLATE_TIMEOUT_S`), zamknięcie ACPI (`stop -t STOP_GRACE_S`), oddanie plików kontu Code CLI (`DANACO_VM_LOCAL_CHOWN_COMMAND`) i zapis `template/` z `WZORZEC.json`.
2. Sesja: pliki stanu dockur `STATE_FILES` skopiowane z wzorca, warstwa `storage/data.qcow2` nad `/wzorzec/data.qcow2`, katalog wymiany `shared/` widoczny w Windows jako `SHARE` (`wejscie` i `wyjscie`), zmienne dockur `ENV` i `RESOURCE_ENV` z przydziału zasobów (`RAM_SIZE`, `CPU_CORES`, `BALLOONING_MIN_MEM`), porty SSH, VNC, podglądu i RDP; gotowość po SSH (do `START_S`) i po starcie pulpitu (`explorer`, do `DESKTOP_WAIT_S`). Odpowiedź startu podaje `podglad` (adres podglądu w przeglądarce) i `vnc` (adres serwera VNC).
3. `Exec`: skrypt PowerShell (`-EncodedCommand`, kod programu przez `exit $LASTEXITCODE`) w `C:\praca`; `desktop=true` uruchamia program z oknem zadaniem harmonogramu w sesji pulpitu i zwraca plik dziennika `.srodowisko\okno-<id>.log`; po limicie czasu procesy uruchomione z katalogu pracy są kończone. Polecenie ma od 1 do `COMMAND_MAX_CHARS` znaków.
4. `Upload` i `Get`: pliki przez katalog wymiany i `robocopy` (`replace=true` jako `/MIR`, bez katalogu `.srodowisko`); ścieżki pobrania bez `..`, liter dysków i znaków niedozwolonych w nazwach Windows; katalog wymiany jest czyszczony po każdym przesyle.
5. `Screenshot` i `Input`: klient VNC (`local/vnc.ts`) na porcie hosta publikującym port 5900 (limit `VNC_TIMEOUT_S`); akcje: od 1 do `MAX_ACTIONS`, współrzędne od 0 do `SCREEN_MAX_PX`, `type` do `TYPE_MAX_CHARS` znaków bez znaków sterujących, `key` w zapisie `ctrl-s` (do czterech członów), `pause` do `PAUSE_MAX_S` s; `paste` (jedna na wywołanie, do `PASTE_MAX_CHARS` znaków) przechodzi przez schowek pulpitu i `ctrl-v`, bo wpisywanie przez VNC gubi znaki.

### Ustawienia rdzenia formy lokalnej (`DANACO_VM_LOCAL_*`)

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_RUNTIME` | auto | środowisko kontenerów: `auto`, `docker` albo `podman`; inna wartość działa jak `auto` |
| `DANACO_VM_LOCAL_RUNTIME_ORDER` | docker podman | kolejność prób przy `auto`, rodzaje rozdzielone odstępem |
| `DANACO_VM_LOCAL_RUNTIME_PROBE_TIMEOUT_S` | 15 | limit czasu próby `<program> info` w sekundach |
| `DANACO_VM_LOCAL_RUNTIME_PROBE_TTL_S` | 300 | czas ważności udanej próby `info` w sekundach |
| `DANACO_VM_LOCAL_DOCKER_HOST_ID` | {uid}:{gid} | konto procesów kontenera linux i kontenerów pomocniczych w docker, pod którym pliki w katalogach hosta należą do konta Code CLI |
| `DANACO_VM_LOCAL_PODMAN_HOST_ID` | 0:0 | to samo dla podman bez uprawnień administratora (konto `root` kontenera to konto Code CLI) |
| `DANACO_VM_LOCAL_DOCKER_KVM_ARGS` | --group-add {kvm_gid} | argumenty dostępu do KVM w docker; `{kvm_gid}` to grupa urządzenia KVM |
| `DANACO_VM_LOCAL_PODMAN_KVM_ARGS` | --group-add keep-groups | argumenty dostępu do KVM w podman |
| `DANACO_VM_LOCAL_KVM_DEVICE` | /dev/kvm | urządzenie KVM sprawdzane do odczytu i zapisu i przekazywane kontenerom |
| `DANACO_VM_LOCAL_STORAGE_DIR` | puste | katalog stanu; puste oznacza `$XDG_DATA_HOME/danaco-code/vm` (bez `XDG_DATA_HOME`: `$HOME/.local/share/danaco-code/vm`) |
| `DANACO_VM_LOCAL_CPU_SHARE_PCT` | 75 | udział wątków hosta przydzielany maszynie, w procentach |
| `DANACO_VM_LOCAL_MEMORY_SHARE_PCT` | 50 | udział pamięci hosta przydzielany maszynie, w procentach |
| `DANACO_VM_LOCAL_SLOTS` | 2 | najwyższa liczba działających sesji jednego środowiska na hoście |
| `DANACO_VM_LOCAL_CONTAINER_PREFIX` | danaco-vm | przedrostek nazw kontenerów |
| `DANACO_VM_LOCAL_LABEL_PREFIX` | pl.danaco.vm | przedrostek etykiet kontenerów |
| `DANACO_VM_LOCAL_NAME_MAX_CHARS` | 40 | najdłuższa część nazwy kontenera z sesji i z profilu |
| `DANACO_VM_LOCAL_BIND_ADDRESS` | 127.0.0.1 | adres hosta publikowanych portów |
| `DANACO_VM_LOCAL_COMMAND_TIMEOUT_S` | 60 | limit czasu krótkich poleceń środowiska kontenerów i SSH w sekundach |
| `DANACO_VM_LOCAL_PULL_TIMEOUT_S` | 1800 | limit czasu pobrania obrazu kontenera w sekundach |
| `DANACO_VM_LOCAL_READY_INTERVAL_S` | 2 | odstęp prób gotowości maszyny w sekundach |
| `DANACO_VM_LOCAL_HELPER_MOUNT` | /cel | punkt podpięcia katalogu hosta w kontenerach pomocniczych |
| `DANACO_VM_LOCAL_PURGE_COMMAND` | find {mount} -mindepth 1 -delete | polecenie kontenera pomocniczego usuwające pliki zapisane przez konto `root` |
| `DANACO_VM_LOCAL_CHOWN_COMMAND` | chown -R {id} {mount} | polecenie kontenera pomocniczego oddające pliki kontu Code CLI |
| `DANACO_VM_LOCAL_ERROR_CODE` | 1 | kod wyjścia operacji odrzuconej przez stos |
| `DANACO_VM_LOCAL_ERROR_TAIL_CHARS` | 300 | długość końca komunikatu procesu w opisie błędu |
| `DANACO_VM_LOCAL_SSH_PROGRAM` | ssh | program SSH hosta |
| `DANACO_VM_LOCAL_SSH_KEYGEN_PROGRAM` | ssh-keygen | program tworzący klucz hosta |
| `DANACO_VM_LOCAL_SSH_KEY_FILE` | ssh/id_ed25519 | plik klucza hosta względem katalogu stanu |
| `DANACO_VM_LOCAL_SSH_KEY_COMMENT` | danaco-code@{host} | komentarz klucza; `{host}` to nazwa hosta |
| `DANACO_VM_LOCAL_SSH_CONNECT_TIMEOUT_S` | 10 | `ConnectTimeout` SSH w sekundach |
| `DANACO_VM_LOCAL_SSH_ALIVE_INTERVAL_S` | 30 | `ServerAliveInterval` SSH w sekundach |
| `DANACO_VM_LOCAL_SSH_PROBE_TIMEOUT_S` | 15 | limit jednej próby gotowości SSH w sekundach |
| `DANACO_VM_LOCAL_UPLOAD_MAX_MB` | 2048 | największy łączny rozmiar plików `Upload` |
| `DANACO_VM_LOCAL_RESULTS_MAX_MB` | 2048 | największy łączny rozmiar plików `Get` |
| `DANACO_VM_LOCAL_ARCHIVE_MAX_FILES` | 20000 | najwyższa liczba plików jednego przesyłu |
| `DANACO_VM_LOCAL_DOWNLOAD_MAX_PATHS` | 50 | najwyższa liczba ścieżek jednego `Get` |

### Ustawienia stosu linux (`DANACO_VM_LOCAL_LINUX_*`)

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_LINUX_IMAGE` | docker.io/dockurr/windows:latest | obraz kontenera z QEMU i `qemu-img` (ten sam obraz co maszyny Windows Danaco) |
| `DANACO_VM_LOCAL_LINUX_RUN_ARGS` | --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 | dodatkowe argumenty kontenera maszyny i budowy wzorca |
| `DANACO_VM_LOCAL_LINUX_QEMU_PROGRAM` | qemu-system-x86_64 | program QEMU w obrazie |
| `DANACO_VM_LOCAL_LINUX_QEMU_ARGS` | -machine q35,accel=kvm -cpu host -smp {cpus} -m {memory_mb}M -device virtio-balloon-pci,free-page-reporting=on -drive file={disk},if=virtio,discard=unmap,detect-zeroes=unmap -nic user,model=virtio-net-pci{network} -object rng-random,id=los,filename=/dev/urandom -device virtio-rng-pci,rng=los -display none -monitor none -serial file:{console} | argumenty QEMU; pola: przydział, dysk, przekierowanie SSH, plik konsoli |
| `DANACO_VM_LOCAL_LINUX_QEMU_IMG_PROGRAM` | qemu-img | program `qemu-img` w obrazie |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_MOUNT` | /wzorzec | punkt podpięcia wzorca w kontenerze |
| `DANACO_VM_LOCAL_LINUX_SESSION_MOUNT` | /sesja | punkt podpięcia katalogu sesji w kontenerze |
| `DANACO_VM_LOCAL_LINUX_DISK_FILE` | dysk.qcow2 | plik dysku wzorca i warstwy sesji |
| `DANACO_VM_LOCAL_LINUX_CONSOLE_FILE` | konsola.log | plik konsoli szeregowej maszyny w katalogu sesji |
| `DANACO_VM_LOCAL_LINUX_FORWARD_PORT` | 2222 | port kontenera przekierowany do SSH maszyny |
| `DANACO_VM_LOCAL_LINUX_GUEST_SSH_PORT` | 22 | port SSH w maszynie |
| `DANACO_VM_LOCAL_LINUX_USER` | danaco | konto w maszynie |
| `DANACO_VM_LOCAL_LINUX_WORK_DIR` | /home/danaco/praca | katalog pracy maszyny |
| `DANACO_VM_LOCAL_LINUX_PROGRAMS_DIR` | /home/danaco/programy | katalog programów maszyny |
| `DANACO_VM_LOCAL_LINUX_PID_FILE` | /tmp/.danaco-exec-{id}.pid | plik numeru grupy procesów polecenia w maszynie |
| `DANACO_VM_LOCAL_LINUX_KILL_MARGIN_S` | 5 | zapas `timeout -s KILL` w maszynie ponad limit polecenia |
| `DANACO_VM_LOCAL_LINUX_START_S` | 180 | najdłuższy czas do odpowiedzi SSH po starcie |
| `DANACO_VM_LOCAL_LINUX_MIN_CPUS`, `DANACO_VM_LOCAL_LINUX_MAX_CPUS` | 2, 16 | wymagane wątki hosta i sufit vCPU maszyny |
| `DANACO_VM_LOCAL_LINUX_MIN_MEMORY_MB`, `DANACO_VM_LOCAL_LINUX_MAX_MEMORY_MB` | 2048, 16384 | wymagana pamięć hosta i sufit pamięci maszyny |
| `DANACO_VM_LOCAL_LINUX_MIN_DISK_GB` | 20 | wymagane wolne miejsce katalogu stanu |
| `DANACO_VM_LOCAL_LINUX_DISK_GB` | 40 | rozmiar dysku wzorca (cienki) |
| `DANACO_VM_LOCAL_LINUX_COMMAND_MAX_CHARS` | 64000 | najdłuższe polecenie `Exec` |
| `DANACO_VM_LOCAL_LINUX_SOURCE_URL` | https://cloud.debian.org/images/cloud/trixie/latest/ | adres obrazów chmurowych Debiana 13 |
| `DANACO_VM_LOCAL_LINUX_SOURCE_IMAGE` | debian-13-genericcloud-amd64.qcow2 | plik obrazu chmurowego |
| `DANACO_VM_LOCAL_LINUX_SOURCE_CHECKSUMS` | SHA512SUMS | plik sum SHA-512 obrazów |
| `DANACO_VM_LOCAL_LINUX_DOWNLOAD_TIMEOUT_S` | 3600 | limit czasu pobrania pliku sum i obrazu |
| `DANACO_VM_LOCAL_LINUX_SEED_COMMAND` | python3 -m http.server {port} --bind 127.0.0.1 | serwer danych cloud-init NoCloud w kontenerze budowy |
| `DANACO_VM_LOCAL_LINUX_SEED_PORT` | 8123 | port serwera danych cloud-init |
| `DANACO_VM_LOCAL_LINUX_SEED_SMBIOS` | type=1,serial=ds=nocloud;s=http://10.0.2.2:{port}/ | wpis SMBIOS wskazujący dane cloud-init |
| `DANACO_VM_LOCAL_LINUX_HOSTNAME` | srodowisko-linux | nazwa hosta maszyny |
| `DANACO_VM_LOCAL_LINUX_TIMEZONE` | Europe/Warsaw | strefa czasowa maszyny |
| `DANACO_VM_LOCAL_LINUX_LOCALE` | pl_PL.UTF-8 | ustawienia regionalne maszyny |
| `DANACO_VM_LOCAL_LINUX_PACKAGES` | build-essential git curl wget ca-certificates python3 python3-venv python3-pip pipx unzip zip xz-utils zstd file rsync pkg-config cmake ninja-build jq patch quilt devscripts debhelper fakeroot strace gdb locales clang libgtk-3-dev libgtk-4-dev libglib2.0-dev qt6-base-dev qt6-base-dev-tools desktop-file-utils librsvg2-bin imagemagick dh-make lintian flatpak flatpak-builder appstream podman buildah uidmap slirp4netns fuse-overlayfs fuse3 libfuse2t64 libssl-dev zlib1g-dev sqlite3 libsqlite3-dev nodejs npm rustc cargo openjdk-21-jdk-headless maven golang-go | pakiety wzorca rozdzielone odstępem: narzędzia budowy, biblioteki GTK i Qt, pakowanie deb i Flatpak, kontenery bez demona, Node, Rust, JDK, Go |
| `DANACO_VM_LOCAL_LINUX_POWEROFF_TIMEOUT_S` | 120 | limit wyłączenia maszyny wzorca po cloud-init |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_TIMEOUT_S` | 1800 | najdłuższa budowa wzorca |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_POLL_S` | 5 | odstęp sprawdzania końca cloud-init |

### Ustawienia stosu windows (`DANACO_VM_LOCAL_WINDOWS_*`)

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_WINDOWS_IMAGE` | docker.io/dockurr/windows:latest | obraz dockur z Windows i `qemu-img` |
| `DANACO_VM_LOCAL_WINDOWS_ENV` | VERSION=11e REGION=pl-PL KEYBOARD=pl-PL RAM_CHECK=N DISK_FMT=qcow2 USER_PORTS=22 BALLOONING=Y BALLOONING_RAM_THRESHOLD=70 BALLOONING_RAM_THRESHOLD_HARD=85 | zmienne dockur rozdzielone odstępem |
| `DANACO_VM_LOCAL_WINDOWS_RESOURCE_ENV` | RAM_SIZE={memory_gb}G CPU_CORES={cpus} BALLOONING_MIN_MEM={balloon_gb}G | zmienne dockur z przydziału zasobów |
| `DANACO_VM_LOCAL_WINDOWS_RUN_ARGS` | --device /dev/net/tun --cap-add NET_ADMIN --stop-timeout 120 | dodatkowe argumenty kontenera |
| `DANACO_VM_LOCAL_WINDOWS_USER` | danaco | konto Windows (pole `USERNAME` pliku konta i konto SSH) |
| `DANACO_VM_LOCAL_WINDOWS_WORK_DIR` | C:\praca | katalog pracy maszyny |
| `DANACO_VM_LOCAL_WINDOWS_SHARE` | \\host.lan\Data | udział katalogu wymiany widziany w Windows |
| `DANACO_VM_LOCAL_WINDOWS_STORAGE_MOUNT` | /storage | punkt podpięcia dysku sesji w kontenerze dockur |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_MOUNT` | /wzorzec | punkt podpięcia wzorca |
| `DANACO_VM_LOCAL_WINDOWS_OEM_MOUNT` | /oem | punkt podpięcia skryptu pierwszego logowania |
| `DANACO_VM_LOCAL_WINDOWS_SHARED_MOUNT` | /shared | punkt podpięcia katalogu wymiany |
| `DANACO_VM_LOCAL_WINDOWS_DISK_FILE` | data.qcow2 | plik dysku wzorca i warstwy sesji |
| `DANACO_VM_LOCAL_WINDOWS_STATE_FILES` | windows.base windows.boot windows.mac windows.rom windows.vars windows.ver | pliki stanu dockur kopiowane z wzorca do sesji |
| `DANACO_VM_LOCAL_WINDOWS_QEMU_IMG_PROGRAM` | qemu-img | program `qemu-img` w obrazie |
| `DANACO_VM_LOCAL_WINDOWS_SSH_PORT`, `DANACO_VM_LOCAL_WINDOWS_VNC_PORT`, `DANACO_VM_LOCAL_WINDOWS_WEB_PORT`, `DANACO_VM_LOCAL_WINDOWS_RDP_PORT` | 22, 5900, 8006, 3389 | porty kontenera: SSH, VNC, podgląd w przeglądarce, RDP |
| `DANACO_VM_LOCAL_WINDOWS_MIN_CPUS`, `DANACO_VM_LOCAL_WINDOWS_MAX_CPUS` | 2, 16 | wymagane wątki hosta i sufit vCPU maszyny |
| `DANACO_VM_LOCAL_WINDOWS_MIN_MEMORY_MB`, `DANACO_VM_LOCAL_WINDOWS_MAX_MEMORY_MB` | 4096, 32768 | wymagana pamięć hosta i sufit pamięci maszyny |
| `DANACO_VM_LOCAL_WINDOWS_BALLOON_MIN_MB` | 4096 | najmniejsza pamięć Windows przy ściskaniu balonem |
| `DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB` | 64 | wymagane wolne miejsce katalogu stanu |
| `DANACO_VM_LOCAL_WINDOWS_START_S` | 300 | najdłuższy czas do odpowiedzi SSH po starcie |
| `DANACO_VM_LOCAL_WINDOWS_DESKTOP_WAIT_S` | 90 | najdłuższe oczekiwanie na pulpit po odpowiedzi SSH |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_TIMEOUT_S` | 7200 | najdłuższa instalacja wzorca |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_POLL_S` | 30 | odstęp sprawdzania końca instalacji i notatek postępu |
| `DANACO_VM_LOCAL_WINDOWS_STOP_GRACE_S` | 180 | czas zamknięcia ACPI po instalacji wzorca |
| `DANACO_VM_LOCAL_WINDOWS_PASSWORD_BYTES` | 18 | liczba losowych bajtów hasła konta |
| `DANACO_VM_LOCAL_WINDOWS_COMMAND_MAX_CHARS` | 16000 | najdłuższe polecenie `Exec` |
| `DANACO_VM_LOCAL_WINDOWS_OUTPUT_WIDTH` | 4096 | szerokość wierszy wyjścia PowerShell |
| `DANACO_VM_LOCAL_WINDOWS_VNC_TIMEOUT_S` | 60 | limit czasu połączenia VNC |
| `DANACO_VM_LOCAL_WINDOWS_CLIPBOARD_WAIT_S` | 10 | najdłuższe oczekiwanie na schowek pulpitu przed wklejeniem |
| `DANACO_VM_LOCAL_WINDOWS_MAX_ACTIONS` | 100 | najwyższa liczba akcji jednego `Input` |
| `DANACO_VM_LOCAL_WINDOWS_TYPE_MAX_CHARS`, `DANACO_VM_LOCAL_WINDOWS_PASTE_MAX_CHARS` | 500, 20000 | najdłuższy tekst akcji `type` i `paste` |
| `DANACO_VM_LOCAL_WINDOWS_PAUSE_MAX_S` | 30 | najdłuższa akcja `pause` przyjmowana przez stos |
| `DANACO_VM_LOCAL_WINDOWS_SCREEN_MAX_PX` | 8192 | największa współrzędna akcji ekranu |

Przydział maszyn profilu (`DANACO_ASSIGNMENT`, sekcja `vms`) ogranicza wykaz i narzędzia; pula spoza przydziału daje `ERR pool_not_assigned`.

## Kontrakt backendów form

Narzędzia składają żądania niezależne od formy, a wykonanie należy do backendu formy wybranej dla wywołania. Integrator albo test podłącza backendy obu form interfejsem `vm_backends` (`context.service`, wartość `{ local: VmBackend, cloud: VmBackend }`); bez niego działają backendy wbudowane (`createBackends`).

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/requests.ts` | `VmRequest { environment, vmSession, profile, timeoutS, operation }`, unia `VmOperation`, akcje `PointerAction` (VNC) i `TouchAction` (dotyk), `RenderRequest`, `RenderOptions` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/backend.ts` | `VmBackend { form, capability(environment, context, settings), execute(call) }`, `FormCapability { form, environment, available, reasons, details }`, `BackendCall { request, context, settings, progress, output? }`, `VmResult { code, stdout, stderr, timedOut, durationMs }`, `resolveBackends`, `BACKENDS_SERVICE` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/forms.ts` | pole `form`, rejestr sesji, wybór formy, odmowa formy niedostępnej, stan form w `Info` i `VmCatalog` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/archive.ts` | `packDirectory`, `unpackArchive`, `relativeParts`, `ArchiveError`: tar.gz zgodny z archiwami maszyn Danaco (bez dowiązań, bez wyjścia poza katalog, limity) |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/branches.ts` | przedrostki gałęzi `DANACO_TOOLS_VM_`, `DANACO_VM_LOCAL_`, `DANACO_VM_CLOUD_` i odczyt gałęzi `readBranch` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/backend.ts`, `cloud/backend.ts` | backendy formy lokalnej (`createLocalBackend(stacks?)`) i chmury |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/stack.ts`, `local/stacks.ts` | kontrakt stosu formy lokalnej (`LocalStack`, `StackRequirements`, `HostResources`, `ContainerRuntime`, `LocalContext { call, runtime, host, stateDir, signal?, settings? }`; backend podaje oba pola opcjonalne, a ich brak uzupełniają `signalOf` i `settingsOf` z `local/settings.ts`) i stosy czterech środowisk |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/settings.ts` | gałąź `DANACO_VM_LOCAL_*`: katalog wzorców (`CATALOG`), rdzeń (`LOCAL`, `readLocalSettings`), katalog stanu (`storageRoot`), limity przesyłu (`transferLimits`), pola wartości (`filled`, `argumentsOf`) |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/runtime.ts`, `host.ts`, `containers.ts`, `machine.ts`, `ssh.ts` | rdzeń formy lokalnej: wybór i próba środowiska kontenerów (`chooseRuntime`, `createRuntime`, `runChecked`, `StackError`), zasoby hosta i przydział (`measureHost`, `requirementReasons`, `allocate`), nazwy, etykiety, porty i wykaz kontenerów (`containerName`, `labelMap`, `publishArguments`, `listContainers`, `publishedPort`, `ensureImage`), cykl życia sesji (`startMachine`, `stopMachine`, `activeSession`, `poolDescription`, `waitUntil`, `runHelper`, `purgeDirectory`), SSH (`ensureSshKey`, `sshRun`, `sshAnswers`, `sendArchive`, `receiveArchive`) |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/linux.ts`, `linux-settings.ts`, `linux-template.ts`, `windows.ts`, `windows-settings.ts`, `windows-template.ts`, `android.ts`, `studio.ts` | stosy środowisk formy lokalnej (ustawienia, budowa wzorca, operacje) |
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

Testy używają backendów zastępczych obu form (`tests/helpers.ts`, klasa `StubBackend` podłączana jako `vm_backends`) i nie uruchamiają maszyn, kontenerów ani połączeń sieciowych. Backend formy lokalnej testują `tests/local-core.test.ts`, `tests/local-linux.test.ts` i `tests/local-windows.test.ts` przez narzędzie testowe z prawdziwym kontekstem wykonawcy (`tests/local-helpers.ts`): programy zastępcze `tests/fixtures/docker` (także jako `podman`; kontenery jako pliki JSON pod `DANACO_TEST_VM_ROOT`), `ssh` (maszyna linux wykonuje polecenia w bash w katalogu maszyny zastępczej, maszyna windows odpowiada na skrypty PowerShell), `ssh-keygen` i `qemu-img` w katalogu tymczasowym na początku `PATH`, urządzenie KVM jako plik, obraz Debiana z serwera `Bun.serve` na 127.0.0.1 i klient VNC zastępczy; host bez wirtualizacji (pusty `PATH`, brak KVM) sprawdza powody i automatyczny wybór chmury. Wybór formy, rejestr sesji i ścieżkę formy niedostępnej sprawdza `tests/forms.test.ts`, archiwa `tests/archive.test.ts`, szkielety backendów, stosów i klienta VNC `tests/contract.test.ts`, a udaną kopię katalogu wzorców skrypt `tests/fixtures/rsync` (źródło pod korzeniem `DANACO_TEST_CATALOG_ROOT`).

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
- Forma lokalna nie ma kolejki: start bez wolnego gniazda hosta kończy się błędem z wykazem zajmujących sesji. Pierwszy start środowiska buduje wzorzec na hoście (Debian 13: pobranie obrazu i cloud-init, zwykle kilka minut; Windows 11: instalacja dockur z sieci, do `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_TIMEOUT_S`), dlatego `START_QUEUE_S` i `START_TIMEOUT_S` muszą obejmować czas budowy.
- Testy formy lokalnej działają na programach zastępczych; prawdziwy przebieg na środowisku kontenerów hosta nie jest częścią testów automatycznych.
- Nazwa pakietu po `Install` pochodzi z odpowiedzi klienta (pole `pakiet`); gdy jej brak, `run=true` wymaga pola `package`.
