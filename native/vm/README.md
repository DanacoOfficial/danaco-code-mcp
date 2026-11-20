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

W tej rewizji backendy obu form, stosy formy lokalnej linux, windows i android oraz klient VNC zgłaszają niedostępność z tekstem `not built into this revision`; pełne wykonanie dostarczają kolejne rewizje gałęzi `danacotools-vm`. Stos design-studio formy lokalnej jest zbudowany (sekcja „Stos design-studio formy lokalnej”).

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

Ustawienia środowiska kontenerów, zasobów i stosów formy lokalnej oraz punktów połączenia chmur (`DANACO_VM_CLOUD_*`) wprowadzają backendy tych form; stos design-studio czyta gałąź `DANACO_VM_LOCAL_STUDIO_*` opisaną niżej.

### Stos design-studio formy lokalnej (`DANACO_VM_LOCAL_STUDIO_*`)

Plik `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/studio.ts` (`STUDIO_STACK`, `createStudioStack(screen)`) z modułami `studio-settings.ts`, `studio-host.ts`, `studio-image.ts`, `studio-program.ts`, `studio-session.ts`, `studio-files.ts` i `studio-render.ts` w tym samym katalogu. Semantyka odpowiada sandboxowi studia maszyn Danaco (`vm_broker/pool_studio.py`, `studio_executor.py`, `studio_preview.py`, `studio_render.py`), wykonanie należy do środowiska kontenerów hosta Code CLI (`ContainerRuntime` backendu lokalnego: Docker albo Podman, wyłącznie przez `context.spawn`).

- **Obraz.** Obraz `<IMAGE>:<12 znaków skrótu SHA-256 pliku budowy>` powstaje lokalnie poleceniem `build -t <obraz> -f - <katalog stanu>/design-studio/build` z plikiem budowy na standardowym wejściu: system `BASE_IMAGE` (domyślnie Debian 13), pakiety `PACKAGES` instalowane poleceniem `PACKAGE_INSTALL` (Xvfb, openbox, x11vnc, websockify i noVNC, programy profili graphics, web, 3d, animation, video i narzędzia arkusza: Pillow, ImageMagick, librsvg, poppler, ffmpeg), pakiety `NPM_PACKAGES` (HyperFrames), konto sesji o uid i gid procesu Code CLI (`USER_SETUP`), program sesji `studio-sesja` (`PROGRAM_PATH`, Python 3) i narzędzie kompozycji `hyperframes-studio` (`COMPOSITION_TOOL_PATH`). Zmiana pakietów albo programu daje nowy znacznik i nową budowę przy najbliższym starcie; etapy budowy trafiają do zdarzeń stanu.
- **Rodzaje i gniazda.** `KINDS` dzieli profile publiczne na trzy rodzaje sandboxa jak w maszynach Danaco: `graphics` (graphics, web), `3d` (3d, animation), `video` (video); strefa w odpowiedziach nosi nazwę `design-studio-<rodzaj>`. Jedna sesja `vm_session` ma najwyżej jeden sandbox każdego rodzaju, a rodzaj ma `SLOTS` gniazd na hoście. Kolejki nie ma: brak wolnego gniazda daje od razu błąd z wykazem sesji rodzaju.
- **Kontener sesji.** `run -d` z etykietami `<LABEL>.stan` (skrót katalogu stanu), `<LABEL>.rola=sesja`, `<LABEL>.rodzaj`; `--init`, system tylko do odczytu (`READ_ONLY`), `TMP_DIR` i `HOME_DIR` w tmpfs (`TMPFS_MB`), `/dev/shm` `SHM_MB`, limity `CPUS` i `MEMORY_MB` (0 bez limitu), sieć `NETWORK` (puste: sieć domyślna środowiska kontenerów; `none`: bez sieci, ale też bez ekranu i podglądu). Projekt jest montowany tylko do odczytu w `PROJECT_DIR`, katalog pracy sesji w `WORK_DIR` (jedyne miejsce zapisu na dysku), katalog wymiany w `EXCHANGE_DIR`, ustawienia i hasło VNC (plik o prawach 0600) tylko do odczytu w `SETTINGS_DIR`. Porty VNC (`VNC_PORT`) i noVNC (`PREVIEW_PORT`) są publikowane wyłącznie na `BIND_ADDRESS` hosta z portem przydzielonym przez środowisko kontenerów. Użytkownik procesów: `USER`, a puste — uid:gid Code CLI; Podman bez uprawnień administratora dostaje `--userns=<PODMAN_USERNS>`, a Docker bez uprawnień administratora (`info` z `rootless`) pracuje jako `0:0` kontenera, czyli konto Code CLI na hoście.
- **Program sesji.** `studio-sesja start` stawia magistralę D-Bus, Xvfb (`DISPLAY`, `RESOLUTION`), menedżer okien (`WINDOW_MANAGER`), x11vnc z hasłem sesji, websockify z noVNC (`NOVNC_DIR`) i narzędzie główne profilu (`TOOL_<PROFIL>`; Blender i Kdenlive wczytują najnowszy plik `WORK_EXTENSIONS` z projektu, HyperFrames Studio kopię kompozycji do `COMPOSITION_COPY_MAX_MB`). Gotowość potwierdza `studio-sesja gotowosc <START_S>`; nieudany rozruch usuwa kontener i pliki sesji, a błąd zawiera koniec dziennika kontenera (`LOG_LINES` wierszy).
- **Operacje.** `exec`: `exec -w <WORK_DIR> -e DANACO_STUDIO_PROFIL=<profil> <kontener> <EXEC_TIMEOUT_PROGRAM> --kill-after=<EXEC_KILL_AFTER_S> <limit> <EXEC_INTERPRETER> <polecenie>`; kod `EXEC_TIMEOUT_EXIT` po upływie limitu daje `timedOut` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. `upload`: archiwum tar.gz z `packDirectory` zapisane w katalogu wymiany (plik o losowej nazwie, flaga `wx`) i rozpakowane przez `studio-sesja przeslij` w katalogu pracy (zwykłe pliki i katalogi; `replace` czyści katalog pracy poza `.podglad`). `download`: `studio-sesja pobierz` pakuje w sandboxie wskazane ścieżki bez dowiązań, plików specjalnych, `__pycache__` i `*.pyc`; host czyta archiwum z `O_NOFOLLOW` i `O_NONBLOCK`, wyłącznie zwykły plik do `RESULTS_MAX_MB`, i rozpakowuje je `unpackArchive`. `screenshot` i `pointer`: klient VNC formy lokalnej (`local/vnc.ts`) na `BIND_ADDRESS` i port VNC hosta z hasłem sesji. `preview`: adres `PREVIEW_URL` (`{host}`, `{port}`, `{password}`) prowadzi wprost do noVNC sandboxa. `profile`: `studio-sesja narzedzie` zamyka narzędzie poprzedniego profilu i uruchamia narzędzie nowego w obrębie rodzaju. `sheet`: `studio-sesja arkusz` buduje arkusz pliku `file` albo najnowszego pliku bieżącej pracy właściwego dla profilu (do `SHEET_DEPTH` poziomów, po ustabilizowaniu pliku przez `SHEET_SETTLE_S`, najdłużej `SHEET_SETTLE_MAX_S`): miniatury obrazu, SVG, PDF (`SHEET_DOCUMENT_PAGES`), strony w szerokościach `SHEET_PAGE_SIZES`, klatek wideo (`SHEET_VIDEO_FRAMES`), sceny `.blend` w Workbench (`SHEET_BLEND_PERCENT`), klatek montażu melt (`SHEET_EDIT_FRAMES`); PNG i opis JSON w `<WORK_DIR>/.podglad` (ostatnie `SHEET_KEEP`), niezmieniony plik daje ten sam `arkusz_id`. Pole `uzupelnienie` jest puste (bez Lighthouse i oceny estetyki).
- **Render.** Wejście z katalogu pracy (pakowane jak `download`, do `RENDER_INPUT_MAX_MB`) trafia do rejestru `<katalog stanu>/design-studio/renders/<id>`; rodzaj, punkt wejścia i ustawienia (`probki`, `rozdzielczosc`, `klatki`, `format`, `jakosc`, `fps`, `crf` w zakresach `RENDER_*_MAX`) rozpoznaje host jak maszyny Danaco. Render wykonuje osobny kontener (`<LABEL>.rola=render`, bez sieci, `--cpu-shares RENDER_CPU_SHARES`, `RENDER_CPUS`, prefiks `RENDER_PRIORITY`, limit `RENDER_MAX_S`), a blokada pliku w katalogu `.blokada` rejestru pozwala na jeden render naraz na hoście; aktywnych renderów jest najwyżej `RENDER_MAX_ACTIVE`. Blender (`-t RENDER_THREADS`) z sekwencji PNG składa MP4 (`RENDER_FPS`, `RENDER_VIDEO_CRF`), HyperFrames renderuje kompozycję (`RENDER_COMPOSITION_WORKERS`), melt projekt `.kdenlive` albo `.mlt` (`RENDER_MELT_CRF`). Każde wywołanie `Render` i `Status` odświeża rejestr: postęp z końca dziennika kontenera, a po końcu kopia wyników do `<projekt>/<RENDER_DIRECTORY>/render-<id>` (kontrola zapisu strażnicy Code CLI); gdy zapis się nie uda, wyniki czekają na odbiór `fetch_id` przez `RENDER_KEEP_S`. Zakończone wpisy znikają z wykazu po `RENDER_HIDE_S`, z rejestru po `RENDER_RETENTION_S`.
- **Pliki hosta.** `<katalog stanu formy lokalnej>/design-studio/`: `sessions/<rodzaj>-<sesja>-<skrót>/` (`sesja.json` 0600, `praca/`, `wymiana/`, `studio/`), `renders/<id>/` (`zadanie.json`, `zlecenie.json`, `wejscie/`, `wyniki/`, `stan/`), `build/` (pusty kontekst budowy), `trash/`. Zatrzymanie i porządek przenoszą katalogi do `trash/`, a opróżnia go kontener porządkowy obrazu studia (`run --rm --network none … rm -rf`), bo pliki należą do użytkownika kontenera.

Wartość `-` ustawienia listowego (`NPM_PACKAGES`, `HOST_PROGRAMS`, `WINDOW_MANAGER`, `RENDER_PRIORITY`, `PODMAN_USERNS`) oznacza listę pustą; wartość pusta daje wartość domyślną.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_STUDIO_MIN_CPUS` | 2 | wymaganie stosu: najmniejsza liczba procesorów hosta |
| `DANACO_VM_LOCAL_STUDIO_MIN_MEMORY_MB` | 4096 | wymaganie stosu: najmniejsza pamięć hosta w MB |
| `DANACO_VM_LOCAL_STUDIO_MIN_DISK_GB` | 20 | wymaganie stosu: najmniejsze wolne miejsce katalogu stanu w GB |
| `DANACO_VM_LOCAL_STUDIO_HOST_PROGRAMS` | puste | programy hosta wymagane poza środowiskiem kontenerów (lista) |
| `DANACO_VM_LOCAL_STUDIO_BASE_IMAGE` | debian:13 | obraz bazowy pliku budowy |
| `DANACO_VM_LOCAL_STUDIO_PACKAGES` | xvfb openbox x11vnc novnc websockify dbus python3 python3-pil xdotool x11-utils imagemagick librsvg2-bin poppler-utils ffmpeg inkscape chromium blender kdenlive melt nodejs npm fonts-dejavu-core fonts-noto-core ca-certificates procps util-linux coreutils tar gzip | pakiety systemowe obrazu (ekran, programy profili, narzędzia arkusza) |
| `DANACO_VM_LOCAL_STUDIO_NPM_PACKAGES` | hyperframes | pakiety npm instalowane globalnie w obrazie (lista; `-` bez npm) |
| `DANACO_VM_LOCAL_STUDIO_PACKAGE_INSTALL` | `apt-get update && apt-get install -y --no-install-recommends {packages} && apt-get clean && rm -rf /var/lib/apt/lists/*` | polecenie instalacji pakietów systemowych (`{packages}`) |
| `DANACO_VM_LOCAL_STUDIO_NPM_INSTALL` | `npm install -g {packages}` | polecenie instalacji pakietów npm (`{packages}`) |
| `DANACO_VM_LOCAL_STUDIO_USER_SETUP` | `(getent group {gid} \|\| groupadd -g {gid} studio) && (getent passwd {uid} \|\| useradd -M -N -u {uid} -g {gid} -d {home} studio)` | polecenie zakładające konto sesji w obrazie (`{uid}`, `{gid}`, `{home}`); pomijane, gdy Code CLI działa jako root |
| `DANACO_VM_LOCAL_STUDIO_IMAGE` | danaco-vm-studio | nazwa obrazu sandboxa (znacznik: skrót pliku budowy) |
| `DANACO_VM_LOCAL_STUDIO_BUILD_TIMEOUT_S` | 7200 | limit czasu budowy obrazu w sekundach |
| `DANACO_VM_LOCAL_STUDIO_RUNTIME_TIMEOUT_S` | 120 | limit czasu krótkiego polecenia środowiska kontenerów (stan, porty, usunięcie) |
| `DANACO_VM_LOCAL_STUDIO_NAME_PREFIX` | danaco-studio | przedrostek nazw kontenerów sesji i renderów |
| `DANACO_VM_LOCAL_STUDIO_LABEL` | danaco.vm.studio | przedrostek etykiet kontenerów (`.stan`, `.rola`, `.rodzaj`, `.render`) |
| `DANACO_VM_LOCAL_STUDIO_USER` | puste | użytkownik procesów kontenera `uid:gid`; puste — uid:gid Code CLI (Docker bez uprawnień administratora: `0:0`) |
| `DANACO_VM_LOCAL_STUDIO_PODMAN_USERNS` | keep-id | tryb przestrzeni użytkowników Podmana bez uprawnień administratora (`-` bez opcji) |
| `DANACO_VM_LOCAL_STUDIO_INIT` | włączona | proces init kontenera (`--init`) zbierający procesy narzędzi |
| `DANACO_VM_LOCAL_STUDIO_READ_ONLY` | włączona | system kontenera tylko do odczytu (`--read-only`) |
| `DANACO_VM_LOCAL_STUDIO_NETWORK` | puste | sieć kontenera sesji; puste — sieć domyślna środowiska kontenerów, `none` — bez sieci, ekranu i podglądu |
| `DANACO_VM_LOCAL_STUDIO_BIND_ADDRESS` | 127.0.0.1 | adres IPv4 hosta, na którym są publikowane porty VNC i noVNC |
| `DANACO_VM_LOCAL_STUDIO_CPUS` | 0 | limit procesorów kontenera sesji (0 bez limitu) |
| `DANACO_VM_LOCAL_STUDIO_MEMORY_MB` | 0 | limit pamięci kontenerów sesji i renderu w MB (0 bez limitu) |
| `DANACO_VM_LOCAL_STUDIO_SHM_MB` | 2048 | rozmiar `/dev/shm` kontenera sesji w MB (przeglądarka) |
| `DANACO_VM_LOCAL_STUDIO_TMPFS_MB` | 8192 | rozmiar tmpfs katalogu tymczasowego i domowego w MB |
| `DANACO_VM_LOCAL_STUDIO_SLOTS` | 2 | liczba gniazd każdego rodzaju sandboxa na hoście |
| `DANACO_VM_LOCAL_STUDIO_KINDS` | graphics=graphics,web;3d=3d,animation;video=video | rodzaje sandboxa i ich profile publiczne |
| `DANACO_VM_LOCAL_STUDIO_TOOL_GRAPHICS` | inkscape | narzędzie główne profilu graphics (polecenie i argumenty) |
| `DANACO_VM_LOCAL_STUDIO_TOOL_WEB` | chromium --no-sandbox --no-first-run --no-default-browser-check --user-data-dir=/home/studio/.chromium about:blank | narzędzie główne profilu web |
| `DANACO_VM_LOCAL_STUDIO_TOOL_3D` | blender | narzędzie główne profilu 3d |
| `DANACO_VM_LOCAL_STUDIO_TOOL_ANIMATION` | hyperframes-studio --no-sandbox --no-first-run --no-default-browser-check --user-data-dir=/home/studio/.chromium | narzędzie główne profilu animation (przeglądarka z HyperFrames Studio) |
| `DANACO_VM_LOCAL_STUDIO_TOOL_VIDEO` | kdenlive | narzędzie główne profilu video |
| `DANACO_VM_LOCAL_STUDIO_WORK_EXTENSIONS` | blender=.blend;kdenlive=.kdenlive | narzędzie → rozszerzenie pliku projektu wczytywanego do katalogu pracy przy starcie narzędzia |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_TOOL` | hyperframes-studio | narzędzie, dla którego kompozycja HyperFrames projektu jest kopiowana do katalogu pracy |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_PORT` | 3002 | port podglądu `hyperframes preview` w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_COPY_MAX_MB` | 1024 | największa kompozycja kopiowana z projektu w MB |
| `DANACO_VM_LOCAL_STUDIO_BROWSER` | chromium | przeglądarka narzędzia kompozycji i zrzutów stron arkusza |
| `DANACO_VM_LOCAL_STUDIO_RESOLUTION` | 1920x1080x24 | rozdzielczość ekranu Xvfb |
| `DANACO_VM_LOCAL_STUDIO_DISPLAY` | :1 | numer ekranu X sesji |
| `DANACO_VM_LOCAL_STUDIO_WINDOW_MANAGER` | openbox --sm-disable | menedżer okien ekranu (`-` bez menedżera) |
| `DANACO_VM_LOCAL_STUDIO_VNC_PORT` | 5900 | port x11vnc w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_PREVIEW_PORT` | 6080 | port websockify z noVNC w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_NOVNC_DIR` | /usr/share/novnc | katalog stron noVNC w obrazie |
| `DANACO_VM_LOCAL_STUDIO_VNC_PASSWORD_CHARS` | 8 | długość losowego hasła VNC sesji |
| `DANACO_VM_LOCAL_STUDIO_PREVIEW_URL` | `http://{host}:{port}/vnc.html?autoconnect=1&resize=scale&password={password}` | wzorzec adresu podglądu |
| `DANACO_VM_LOCAL_STUDIO_START_S` | 90 | limit gotowości ekranu i narzędzia po starcie kontenera w sekundach |
| `DANACO_VM_LOCAL_STUDIO_LOG_LINES` | 40 | liczba wierszy końca dziennika kontenera w błędzie startu, renderu i postępie |
| `DANACO_VM_LOCAL_STUDIO_TMP_DIR` | /tmp | katalog tymczasowy kontenerów (tmpfs) |
| `DANACO_VM_LOCAL_STUDIO_EXEC_TIMEOUT_EXIT` | 124 | kod wyjścia programu limitu oznaczający przekroczenie czasu polecenia |
| `DANACO_VM_LOCAL_STUDIO_WORK_DIR` | /praca | katalog pracy w kontenerze (jedyne miejsce zapisu) |
| `DANACO_VM_LOCAL_STUDIO_PROJECT_DIR` | /projekt | katalog projektu tylko do odczytu w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_HOME_DIR` | /home/studio | katalog domowy konta sesji (tmpfs) |
| `DANACO_VM_LOCAL_STUDIO_SETTINGS_DIR` | /run/studio | katalog ustawień i hasła VNC sesji (tylko do odczytu) |
| `DANACO_VM_LOCAL_STUDIO_EXCHANGE_DIR` | /run/wymiana | katalog wymiany archiwów i obrazów z hostem |
| `DANACO_VM_LOCAL_STUDIO_RUN_STATE_DIR` | /tmp/studio | katalog stanu programu sesji (dzienniki, D-Bus, gotowość) |
| `DANACO_VM_LOCAL_STUDIO_PROGRAM_PATH` | /usr/local/bin/studio-sesja | ścieżka programu sesji w obrazie |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_TOOL_PATH` | /usr/local/bin/hyperframes-studio | ścieżka narzędzia kompozycji w obrazie |
| `DANACO_VM_LOCAL_STUDIO_LANG` | C.UTF-8 | język i kodowanie procesów kontenera |
| `DANACO_VM_LOCAL_STUDIO_EXEC_TIMEOUT_PROGRAM` | timeout | program limitu czasu polecenia w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_EXEC_KILL_AFTER_S` | 10 | czas od sygnału TERM do KILL po limicie polecenia w sekundach |
| `DANACO_VM_LOCAL_STUDIO_EXEC_INTERPRETER` | bash -lc | interpreter polecenia `exec` |
| `DANACO_VM_LOCAL_STUDIO_ERROR_CODE` | 1 | kod wyniku operacji odrzuconej przez stos (brak sesji, błąd środowiska kontenerów) |
| `DANACO_VM_LOCAL_STUDIO_UPLOAD_MAX_MB` | 4096 | limit wysyłki do katalogu pracy w MB |
| `DANACO_VM_LOCAL_STUDIO_RESULTS_MAX_MB` | 16384 | limit pobrania wyników w MB |
| `DANACO_VM_LOCAL_STUDIO_RESULTS_MAX_FILES` | 200000 | limit liczby plików pobrania i wyników renderu |
| `DANACO_VM_LOCAL_STUDIO_PATHS_MAX` | 50 | największa liczba ścieżek jednego pobrania |
| `DANACO_VM_LOCAL_STUDIO_SKIPPED_MAX` | 50 | liczba pozycji wykazu pominiętych plików w odpowiedzi |
| `DANACO_VM_LOCAL_STUDIO_SHEET_SETTLE_S` | 0.7 | czas bez zmiany pliku, po którym arkusz powstaje |
| `DANACO_VM_LOCAL_STUDIO_SHEET_SETTLE_MAX_S` | 120 | najdłuższe oczekiwanie na ustabilizowanie pliku arkusza w sekundach |
| `DANACO_VM_LOCAL_STUDIO_SHEET_MAX_MB` | 32 | największy obraz arkusza przyjmowany przez hosta w MB |
| `DANACO_VM_LOCAL_STUDIO_SHEET_TILE` | 480x300 | rozmiar miniatury arkusza |
| `DANACO_VM_LOCAL_STUDIO_SHEET_COLUMNS` | 3 | liczba kolumn arkusza |
| `DANACO_VM_LOCAL_STUDIO_SHEET_PAGE_SIZES` | 1440x900,768x1024,390x844 | rozmiary okna przeglądarki dla stron i kompozycji |
| `DANACO_VM_LOCAL_STUDIO_SHEET_VIDEO_FRAMES` | 4 | liczba klatek wideo w arkuszu |
| `DANACO_VM_LOCAL_STUDIO_SHEET_DOCUMENT_PAGES` | 4 | liczba stron PDF w arkuszu |
| `DANACO_VM_LOCAL_STUDIO_SHEET_EDIT_FRAMES` | 0,50,100,200 | klatki projektu montażu renderowane przez melt do arkusza |
| `DANACO_VM_LOCAL_STUDIO_SHEET_BLEND_PERCENT` | 25 | procent rozdzielczości podglądu sceny `.blend` (Workbench) |
| `DANACO_VM_LOCAL_STUDIO_SHEET_KEEP` | 15 | liczba arkuszy zachowywanych w katalogu `.podglad` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_DEPTH` | 8 | głębokość szukania bieżącej pracy w katalogu pracy |
| `DANACO_VM_LOCAL_STUDIO_SHEET_TOOL_TIMEOUT_S` | 120 | limit czasu jednego programu miniatury w sekundach |
| `DANACO_VM_LOCAL_STUDIO_RENDER_DIRECTORY` | renders | katalog wyników renderu w projekcie |
| `DANACO_VM_LOCAL_STUDIO_RENDER_INPUT_DIR` | /wejscie | katalog wejścia renderu w kontenerze (tylko do odczytu) |
| `DANACO_VM_LOCAL_STUDIO_RENDER_OUTPUT_DIR` | /wyniki | katalog wyników renderu w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_RENDER_STATE_DIR` | /stan | katalog stanu renderu w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_RENDER_ORDER_FILE` | /zlecenie.json | plik zlecenia renderu w kontenerze (tylko do odczytu) |
| `DANACO_VM_LOCAL_STUDIO_RENDER_LOCK_DIR` | /run/blokada | katalog blokady jednego renderu naraz w kontenerze |
| `DANACO_VM_LOCAL_STUDIO_RENDER_THREADS` | 8 | limit wątków renderu (Blender, melt, ffmpeg) |
| `DANACO_VM_LOCAL_STUDIO_RENDER_MAX_ACTIVE` | 4 | najwięcej renderów w kolejce i w toku na hoście |
| `DANACO_VM_LOCAL_STUDIO_RENDER_MAX_S` | 28800 | limit czasu jednego renderu w sekundach |
| `DANACO_VM_LOCAL_STUDIO_RENDER_INPUT_MAX_MB` | 8192 | limit wejścia renderu w MB |
| `DANACO_VM_LOCAL_STUDIO_RENDER_RESULTS_MAX_MB` | 32768 | limit wyników renderu w MB |
| `DANACO_VM_LOCAL_STUDIO_RENDER_HIDE_S` | 3600 | czas widoczności zakończonego renderu w wykazie bez `all` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_KEEP_S` | 259200 | czas przechowania wyników czekających na odbiór |
| `DANACO_VM_LOCAL_STUDIO_RENDER_RETENTION_S` | 172800 | czas przechowania wpisu zakończonego renderu w rejestrze |
| `DANACO_VM_LOCAL_STUDIO_RENDER_PRIORITY` | nice -n 19 ionice -c 3 | prefiks polecenia renderu obniżający priorytet procesora i dysku (`-` bez prefiksu) |
| `DANACO_VM_LOCAL_STUDIO_RENDER_CPU_SHARES` | 2 | udział procesora kontenera renderu (`--cpu-shares`) |
| `DANACO_VM_LOCAL_STUDIO_RENDER_CPUS` | 0 | limit procesorów kontenera renderu (0 bez limitu) |
| `DANACO_VM_LOCAL_STUDIO_RENDER_FPS` | 24 | klatki na sekundę składania MP4, gdy scena ich nie podaje |
| `DANACO_VM_LOCAL_STUDIO_RENDER_VIDEO_CRF` | 16 | CRF składania MP4 z sekwencji Blendera |
| `DANACO_VM_LOCAL_STUDIO_RENDER_MELT_CRF` | 18 | CRF renderu melt bez ustawienia `crf` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_SAMPLES_MAX` | 8192 | największa liczba próbek renderu |
| `DANACO_VM_LOCAL_STUDIO_RENDER_SIZE_MIN` | 16 | najmniejszy wymiar rozdzielczości renderu |
| `DANACO_VM_LOCAL_STUDIO_RENDER_SIZE_MAX` | 8192 | największy wymiar rozdzielczości renderu |
| `DANACO_VM_LOCAL_STUDIO_RENDER_FRAME_MAX` | 1000000 | największy numer klatki zakresu renderu |
| `DANACO_VM_LOCAL_STUDIO_RENDER_FPS_MAX` | 240 | największa liczba klatek na sekundę renderu |
| `DANACO_VM_LOCAL_STUDIO_RENDER_CRF_MAX` | 51 | największy CRF renderu |
| `DANACO_VM_LOCAL_STUDIO_RENDER_COMPOSITION_WORKERS` | 4 | najwięcej procesów renderu HyperFrames (nie więcej niż `RENDER_THREADS`) |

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

Testy używają backendów zastępczych obu form (`tests/helpers.ts`, klasa `StubBackend` podłączana jako `vm_backends`) i nie uruchamiają maszyn, kontenerów ani połączeń sieciowych. Wybór formy, rejestr sesji i ścieżkę formy niedostępnej sprawdza `tests/forms.test.ts`, archiwa `tests/archive.test.ts`, szkielety backendów, stosów i klienta VNC `tests/contract.test.ts`, a udaną kopię katalogu wzorców skrypt `tests/fixtures/rsync` (źródło pod korzeniem `DANACO_TEST_CATALOG_ROOT`).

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
