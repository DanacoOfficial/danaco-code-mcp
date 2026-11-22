<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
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

Forma niedostępna na tym hoście (brak środowiska kontenerów, `/dev/kvm`, CPU, pamięci, dysku albo programów hosta; brak połączenia albo tokenu chmury) daje wynik błędu bez wykonania operacji: powody niedostępności, stan drugiej formy i kod wyjścia `DANACO_TOOLS_VM_UNAVAILABLE_CODE` (domyślnie 69). `Vm<Pula>Info` i `VmCatalog` podają stan obu form dla każdego środowiska; wpis stanu w danych wyniku (`forms`, a w odmowie pola główne i `other`) zawiera `form`, `environment`, `available`, `reasons` i `details`.

Pola wejścia i ścieżki hosta (strażnica ścieżek chronionych, także `diff_since`, `target_dir` przed wykonaniem planu zatrzymania oraz `package` i `activity` przy `VmAndroidInstall` z `run=true`) są sprawdzane przed przekazaniem żądania backendowi formy; błędne wywołanie nie wykonuje żadnej operacji maszyny.

Start tej samej maszyny (`vm_session`, w studiu także profil) w drugiej formie, gdy rejestr ma jej wpis, kończy się `ERR form_conflict` bez wywołania backendu (rejestr i stan maszyn mają jeden wpis na maszynę, więc druga forma nadpisałaby śledzenie `ttl_min` i limit `DANACO_TOOLS_VM_MAX_SESSIONS`); zatrzymanie wywołane w formie innej niż wpis rejestru nie usuwa stanu sesji drugiej formy. W puli `design-studio` wywołanie bez `profile` trafia do formy sandboxów sesji; gdy sandboxy tej sesji działają w obu formach, narzędzie zwraca błąd `invalid_argument` z prośbą o pole `form` albo `profile` (`VmDesignStudioInfo` podaje wtedy formę domyślną).

Dokumentacja ośmiu trybów (środowisko × forma) leży w `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/guides/<środowisko>-<forma>.md` (rozdział „Dokumentacja środowisk”) i trafia do Code CLI razem z kodem programu. `Vm<Pula>Info` zapisuje ją w pliku sesji: dla formy z pola `form`, a bez pola dla obu form.

Obie formy są wbudowane dla czterech środowisk. Forma lokalna (rozdział „Forma lokalna”) ma rdzeń: wykrycie środowiska kontenerów i zasobów hosta, katalog stanu, gniazda, etykiety, porty, SSH i pomocników wspólnych stosów (nazwy, etykiety, konto procesów kontenera, dostęp do KVM, limity przesyłu, kontenery pomocnicze, kroki budowy obrazu). Na tym rdzeniu działają stosy `linux`, `windows`, `android` i `design-studio` oraz klient VNC (sekcja „Klient VNC formy lokalnej”), z którego korzystają ekrany stosów `windows` i `design-studio`. Forma chmury (sekcja „Forma chmury”) łączy się z czterema chmurami maszyn Danaco protokołem `vm_broker`.

## Narzędzia

`VmCatalog` oraz `Vm<Pula><Operacja>` dla pul `Linux`, `Windows`, `Android`, `DesignStudio`.

| Operacja | Pule | Parametry (poza `max_chars`, `form` i `vm_session`; `VmCatalog` nie ma `form` ani `vm_session`, `Info` nie ma `vm_session`) | Wynik |
|---|---|---|---|
| `VmCatalog` | — | `pool`, `pools`, `include_skill` (true), `section`, `occupancy` (false) | wiersz na pulę: system, liczba gniazd, znacznik odczytu skilla; wiersz `formy <środowisko>` ze stanem obu form; z `occupancy=true` wolne gniazda i kolejka w każdej dostępnej formie; z `pool` skrót opisu i ścieżka pliku z pełnym opisem i skillem; bez katalogu wzorców wiersz `katalog wzorców niedostępny: …` i wykaz wbudowany czterech środowisk (system, skill, stan obu form), a z `pool` dokumentacja środowiska obu form w pliku sesji z odczytem jak w `Info` |
| `Info` | wszystkie | `include_skill` (true), `section`; `form` wybiera dokumentację środowiska | skrót opisu puli; skill w pliku sesji; odczyt zapisany w stanie sesji; wiersz `dokumentacja środowiska <pula> (<formy>): <plik> (N zn.)` z dokumentacją formy z pola `form` albo obu form; wiersze `formy pracy` i `forma wywołania` (bez `section`); `section` zwraca sekcję skilla, a gdy skill jej nie ma albo katalog wzorców jest nieczytelny, rozdział dokumentacji środowiska |
| `Status` | wszystkie | `unchanged_since` | 3 wiersze: gniazda z etagiem, kolejka, sesja własna (stan, gniazdo, czas, bezczynność od minuty, czas do samoczynnego zatrzymania); przy braku własnej nazwy innych sesji konta; ostrzeżenia backendu (np. zwolnione gniazdo sesji utraconej we wszystkich czterech środowiskach formy lokalnej) w kolejnych wierszach, a wynik z ostrzeżeniem nie jest skracany przez `unchanged_since` |
| `Start` | wszystkie | `upload_dir`, `ttl_min`, `get_on_stop`, `target_dir`; Android: `profile` (phone, tablet); DesignStudio: `profile`, `project` | `gotowa: pula/sesja po czasie`, wiersz z gniazdem i katalogiem pracy z odpowiedzi klienta (sesja już działająca jest oznaczona, zachowuje znaczniki przesyłów, a bez nowego `ttl_min` także dotychczasowy limit bezczynności z `get_on_stop` i `target_dir`), wiersz `ttl_min: N obniżono do limitu Operatora M` albo `ttl_min: pominięto, samoczynne zatrzymanie wyłączone przez Operatora (limit 0)`, ostrzeżenia klienta |
| `Stop` | wszystkie | `plan_id`, `get_paths`, `target_dir`, `replace`, `idle_stop` | bez `plan_id` plan z niepobranymi plikami; z `plan_id` potwierdzenie z czasem pracy |
| `Exec` | wszystkie | `command` albo `commands`, `timeout_s` (1800), `cwd`, `env`, `stdin`, `output` (auto), `output_filter`, `quiet_on_success`, `progress_regex`; Windows: `desktop` | wiersz stanu `OK`/`EXIT`/`TIMEOUT kod czas` i koniec wyjścia; gdy `output`, `output_filter` albo `quiet_on_success` pominął część wyjścia, wiersz `pełne wyjście bez filtra (wierszy: N): <plik>` i pole `output_files` |
| `Upload` | wszystkie | `source_dir`*, `replace`, `include`, `exclude`, `gitignore` | liczba plików, rozmiar, czas, ścieżka wykazu |
| `Get` | wszystkie | `paths`*, `target_dir`*, `replace`, `newer_only` | pliki z rozmiarem i skrótem |
| `Screenshot` | Windows, Android, DesignStudio | `path`, `intended`, `attach`, `diff_since`, `region`, `scale` | ścieżka, wymiary, skrót, opcjonalnie procent i prostokąt zmian; istniejący plik pod `path` daje alarm `!!! ALARM` bez zapisu, a po potwierdzeniu w `intended` dopisek `nadpisano (op-N, cofnięcie: Undo)` |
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

- **Skill przed pracą.** `Start` i `Exec` zwracają `ERR skill_required`, dopóki w sesji nie wywołano `Vm<Pula>Info` albo `VmCatalog` z `pool` (wyłącznik Operatora: `DANACO_TOOLS_VM_SKILL_GUARD=0`). Na hoście bez katalogu wzorców odczytem skilla jest zapis dokumentacji środowiska przez oba narzędzia.
- **Limit `ttl_min`.** Wartość ponad `DANACO_TOOLS_VM_MAX_TTL_MIN` jest obniżana do limitu z uwagą w wyniku `Start` (pole `limits`), jak w `Status` i `Report`; schemat nie ma górnej granicy, więc limit Operatora wyższy niż 1440 działa. Limit 0 wyłącza samoczynne zatrzymanie: `ttl_min` i `get_on_stop` są pomijane z uwagą, a sesja trwa do `Stop`.
- **Pełne wyjście poleceń.** Gdy tryb `output` (`errors`, `stderr`, `none`), `output_filter` albo `quiet_on_success` pomija część wyjścia polecenia, całe wyjście bez filtra trafia do `$DANACO_SESSION/native/vm/output/work-N-<polecenie>.txt`, a wynik podaje ścieżkę (jak `stdout_path` w `Bash`).
- **Zrzut bez cichego nadpisania.** `Screenshot` z `path` wskazującym istniejący plik niczego nie zapisuje i nie woła maszyny: zwraca alarm `!!! ALARM` z ścieżką. Ponowienie z tą ścieżką w `intended` robi zrzut do katalogu sesji i zapisuje go transakcją `native/safety` z migawką poprzedniej treści (`op-N`), którą cofa `Undo`.
- **Polecenia czekające.** `Exec` odrzuca `sleep`, `wait`, `watch`, `tail -f`, `read -t`, `Start-Sleep`, `Wait-Process`, `inotifywait` i pętle odpytujące (`ERR waiting_command`).
- **Zatrzymanie w dwóch krokach.** `Stop` bez `plan_id` niczego nie zatrzymuje: zwraca plan z wykazem plików katalogu pracy niepobranych od ostatniego `Get`. Plik jest pobrany, gdy zgadza się rozmiar i skrót treści SHA-256 policzony w maszynie (`sha256sum`, w puli Windows `Get-FileHash`); plik bez skrótu z maszyny jest wykazywany jako niepobrany. `Stop` z `plan_id` sprawdza, czy wykaz (ścieżki, rozmiary, czasy modyfikacji) się nie zmienił (`ERR plan_stale`), opcjonalnie pobiera `get_paths` do `target_dir` (błąd pobrania wstrzymuje zatrzymanie) i kończy sesję.
- **Pobranie bez cichego nadpisania.** `Get` pobiera do katalogu sesji i porównuje z `target_dir`. Istniejący plik o innej treści wstrzymuje cały zapis alarmem `!!! ALARM` z wykazem; `replace=true` nadpisuje transakcją `native/safety` z migawką (`op-N`), którą cofa `Undo`. Pliki chronione nie są zapisywane ani wysyłane.
- **Wysyłka przyrostowa.** `Upload` pamięta skróty plików wysłanych w sesji maszyny i wysyła tylko zmienione; `replace=true` wysyła wszystkie wybrane pliki jako kopię lustrzaną.
- **Samoczynne zatrzymanie.** `Start` z `ttl_min` ustawia zadanie odroczone rdzenia (`context.deferred`, nazwa `vm-ttl-<pula>-<skrót sesji>`), które w chwili upływu limitu bezczynności wywołuje `Vm<Pula>Stop` z `idle_stop=true` — bez udziału kolejnego wywołania narzędzia. Każda operacja na maszynie poza `Info` i `Status` przesuwa termin; operacja trwająca dłużej niż limit odracza zatrzymanie o pełny limit. Zatrzymanie poprzedza pobranie `get_on_stop` do `target_dir` (nieudane zostawia maszynę i daje wynik błędu), wynik przychodzi zdarzeniem `result` (`data.reason = "idle"`), a dziennik audytu dostaje zdarzenie `vm_idle_stop`. `idle_stop=true` przed upływem limitu niczego nie zatrzymuje i podaje pozostały czas. Tor zapasowy: gdy zadania odroczonego nie da się ustawić (limit `DANACO_TOOLS_CORE_DEFERRED_MAX`), wynik operacji kończy wiersz uwagi, a sesję po limicie zatrzymuje najbliższe wywołanie narzędzia maszyn.
- **Pliki.** Stan (`state.json`), rejestr sesji form (`sessions.json`), opisy pul (`pools/`), dokumentacja środowisk zapisana przez `Info` (`guides/`), rozliczenie formy chmury (`cloud-billing.jsonl`), zrzuty (`screens/`), wykazy wysyłek (`uploads/`), drzewa interfejsu (`ui/`) leżą w `$DANACO_SESSION/native/vm/`.

## Ustawienia Operatora wspólne dla obu form (`DANACO_TOOLS_VM_<NAZWA>`)

Żadna zmienna nie wyłącza formy pracy. Wartość pusta albo nieczytelna (liczba ujemna, tekst w miejscu liczby) daje wartość domyślną.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `FORM_DEFAULT` | auto | forma wywołania bez pola `form` i bez sesji w rejestrze: `auto`, `local` albo `cloud`; inna wartość działa jak `auto` |
| `SESSIONS_FILE` | sessions.json | plik rejestru sesji form w `$DANACO_SESSION/native/vm/` |
| `UNAVAILABLE_CODE` | 69 | kod wyjścia wyniku formy niedostępnej i operacji odrzuconej przez backend bez zdolności |
| `TIMEOUT_CODE` | 124 | kod wyjścia operacji przerwanej po limicie czasu przez backend |
| `SKILL_GUARD` | włączona | wymóg odczytu skilla przed `Start` i `Exec` |
| `GUIDES_DIR` | puste | katalog dokumentacji środowisk czytanej przez `Vm<Pula>Info`; pusty oznacza katalog `guides` programu `vm` |
| `MAX_SESSIONS` | 4 | najwyższa liczba sesji maszyn jednej sesji Code CLI w obu formach łącznie |
| `MAX_TTL_MIN` | 240 | górna granica `ttl_min`; wartość wyższa jest obniżana do granicy z uwagą w wyniku Start, a 0 wyłącza samoczynne zatrzymanie (`ttl_min` i `get_on_stop` są wtedy pomijane z uwagą) |
| `INPUT_PAUSE_MAX_S` | 1 | najdłuższa akcja `pause` |
| `START_QUEUE_S` | 21600 | najdłuższy czas oczekiwania startu w kolejce puli (pole `czekaj_s` nagłówka startu) w sekundach |
| `START_TIMEOUT_S` | 300 | zapas limitu operacji startu ponad czas kolejki w sekundach |
| `EXEC_TIMEOUT_DEFAULT_S` | 1800 | limit jednego polecenia `Exec` bez pola `timeout_s` w sekundach |
| `EXEC_TIMEOUT_MAX_S` | 7200 | górna granica limitu jednego polecenia `Exec` w sekundach |
| `CLIENT_MARGIN_S` | 60 | zapas limitu operacji `Exec` ponad limit polecenia w sekundach |
| `STATUS_TIMEOUT_S` | 60 | limit operacji `Status`, zajętości `VmCatalog` i odczytu stanu po zmianie profilu studia w sekundach |
| `STOP_TIMEOUT_S` | 120 | limit operacji zatrzymania maszyny w sekundach |
| `TRANSFER_TIMEOUT_S` | 1800 | limit operacji `Upload` i `Get` w sekundach |
| `INSTALL_TIMEOUT_S` | 900 | limit operacji `VmAndroidInstall` w sekundach |
| `RUN_TIMEOUT_S` | 300 | limit operacji `VmAndroidRun`, `VmAndroidLogcat`, serii `Input` ekranu VNC i `VmDesignStudioProfile` w sekundach |
| `SHORT_TIMEOUT_S` | 120 | limit operacji `Screenshot`, `VmAndroidUi` i `VmDesignStudioPreview` w sekundach |
| `TOUCH_TIMEOUT_S` | 60 | limit jednego gestu `VmAndroidInput` w sekundach |
| `RENDER_TIMEOUT_S` | 600 | limit operacji `VmDesignStudioRender` w sekundach |
| `SHEET_TIMEOUT_S` | 210 | limit operacji `VmDesignStudioSheet` w sekundach |
| `IMAGE_LIMIT_BYTES` | 3000000 | największy obraz dołączany przy `attach=true` |
| `UPLOAD_MAX_FILES` | 20000 | najwyższa liczba plików jednej wysyłki `Upload` i jednego pobrania `Get` |
| `LISTING_MAX_FILES` | 5000 | najwyższa liczba plików wykazu planu zatrzymania |
| `LISTING_TIMEOUT_S` | 60 | limit czasu polecenia wykazu plików maszyny w planie zatrzymania (s) |
| `HASH_BATCH` | 100 | liczba plików w jednym poleceniu skrótów SHA-256 planu zatrzymania |
| `HASH_TIMEOUT_S` | 120 | limit czasu jednego polecenia skrótów SHA-256 planu zatrzymania (s) |
| `PLAN_SAMPLE` | 12 | liczba plików wymienianych w wyniku planu zatrzymania i odmowy projektu z plikami chronionymi |
| `START_LOG_LINES` | 3 | liczba końcowych wierszy dziennika startu w wyniku |
| `IDLE_SHOWN_S` | 60 | próg bezczynności sesji (s), od którego wiersz stanu ją podaje |
| `DESCRIPTION_CHARS` | 160 | najwyższa liczba znaków opisu puli w skrócie Info i VmCatalog |
| `CRASH_LINES` | 30 | liczba wierszy bufora awarii dołączanych po nieudanym starcie aplikacji Android |
| `FRAMES_KEPT` | 5 | liczba ramek stosu spoza pakietu zachowywanych w dzienniku Android bez wskazanego pakietu |
| `DEVICE_CLOCK_TIMEOUT_S` | 30 | limit czasu odczytu zegara urządzenia Android przed dziennikiem (s) |
| `SESSION_CHARS` | 8 | liczba pierwszych znaków identyfikatora sesji Code CLI w domyślnej wartości `vm_session` |
| `CAPTURE_CHARS` | 2000000 | długość zachowanego końca wyjścia operacji w znakach |

## Ustawienia formy lokalnej (`DANACO_VM_LOCAL_*`)

Katalog wzorców (`vms.json` i skille maszyn) jest parametrem formy lokalnej, a nie założeniem o hoście: gdy `DANACO_VM_LOCAL_CATALOG_DIR` zawiera `vms.json` na hoście Code CLI, katalog jest czytany wprost; w przeciwnym razie narzędzie po zgodzie bramki uprawnień (`sideEffects: network`, cel `<host>:<katalog>/`) kopiuje wykaz i skille z `CATALOG_HOST` do katalogu kopii nie częściej niż co `CATALOG_SYNC_INTERVAL_S`. Odmowa zgody albo nieudana kopia zapisuje znacznik porażki `.synced-vm-failed` z powodem, który na ten sam odstęp wstrzymuje kolejne prośby o zgodę. Opisy pul i skille obowiązują obie formy, bo obie budują maszyny według tego samego stosu.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_CATALOG_DIR` | /danaco-nexus/danaco-programs/catalog | katalog wzorców na hoście katalogu (i na hoście Code CLI, gdy tam leży) |
| `DANACO_VM_LOCAL_CATALOG_HOST` | danaco-nexus | host, z którego kopiowany jest katalog leżący poza hostem Code CLI |
| `DANACO_VM_LOCAL_CATALOG_CACHE_DIR` | puste | katalog kopii; puste oznacza `$XDG_CACHE_HOME/danaco-programs/catalog` (bez `XDG_CACHE_HOME`: `$HOME/.cache/danaco-programs/catalog`) |
| `DANACO_VM_LOCAL_CATALOG_SYNC_PROGRAM` | rsync | program kopii uruchamiany przez `context.spawn` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_SHELL` | ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 | powłoka zdalna programu kopii (opcja `-e`) |
| `DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S` | 600 | najkrótszy odstęp między kopiami w sekundach |
| `DANACO_VM_LOCAL_CATALOG_SYNC_TIMEOUT_S` | 300 | limit czasu kopii w sekundach |

Ustawienia rdzenia i stosów formy lokalnej opisuje rozdział „Forma lokalna”, ustawienia formy chmury sekcja „Forma chmury”.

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
| programy hosta | `DANACO_VM_LOCAL_SSH_PROGRAM`, `DANACO_VM_LOCAL_SSH_KEYGEN_PROGRAM` i (linux) `DANACO_VM_LOCAL_SCP_PROGRAM` na `PATH` wywołania | `brak programów hosta na PATH: ssh, ssh-keygen, scp` |

Udana próba `info` obowiązuje przez `DANACO_VM_LOCAL_RUNTIME_PROBE_TTL_S` sekund i jest wspólna dla równoległych sprawdzeń; nieudana jest powtarzana przy następnym sprawdzeniu. Host bez zdolności nie wykonuje operacji: wynik ma kod `DANACO_TOOLS_VM_UNAVAILABLE_CODE`, powody i stan formy `cloud`, a przy `DANACO_TOOLS_VM_FORM_DEFAULT=auto` wywołanie bez pola `form` trafia do chmury. Pole `details` dostępnej formy: `host`, `runtime` (rodzaj i ścieżka programu), `cpus`, `memory_mb`, `disk_free_gb`, `state_dir`.

### Maszyna, gniazda i stan

| Element | Zasada |
|---|---|
| katalog stanu | `DANACO_VM_LOCAL_STORAGE_DIR`, a pusty: `$XDG_DATA_HOME/danaco-code/vm`, bez `XDG_DATA_HOME`: `$HOME/.local/share/danaco-code/vm`; podkatalog na środowisko (`linux`, `windows`, `android`, `design-studio`) z `template/` (wzorzec i `WZORZEC.json`), `sessions/<nazwa kontenera>/` (warstwa sesji, `session.json` z gniazdem, portami, czasami, `vm_session`, gotowością i powodem utraty `lost`, `known_hosts`), `slots/<n>/` (rezerwacja gniazda linux i windows z plikiem `sesja`) i `template-build/` (budowa wzorca, zarazem blokada przed drugą budową) |
| klucz SSH hosta | `<katalog stanu>/<DANACO_VM_LOCAL_SSH_KEY_FILE>`, ed25519 tworzony przez `ssh-keygen` przy pierwszym użyciu, prawa 0600 przywracane przy każdym użyciu; klucz publiczny trafia do wzorca, a wzorzec zbudowany dla innego klucza jest budowany ponownie |
| nazwa kontenera | `<CONTAINER_PREFIX>-<środowisko>-<sesja>[-<profil>]`, np. `danaco-vm-linux-abcd1234`; znaki spoza `[a-z0-9-]` zamieniane na `-`, a nazwa zmieniona przez ten zapis dostaje 6 znaków skrótu SHA-256 sesji; kontener budowy wzorca: `<CONTAINER_PREFIX>-<środowisko>-template` |
| etykiety | `<LABEL_PREFIX>.form=local`, `.environment`, `.session` (dokładna wartość `vm_session`), `.profile`, `.slot`, `.started` (ms), `.account`, `.kind` (`session` albo `template`), `.state` (katalog sesji) |
| porty | publikowane wyłącznie na `DANACO_VM_LOCAL_BIND_ADDRESS` pod portami efemerycznymi hosta (`-p 127.0.0.1::22`); port hosta odczytuje `<program> port` i zapisuje `session.json` |
| gniazda | najwyżej `DANACO_VM_LOCAL_SLOTS` działających sesji środowiska na hoście (0 działa jak 1); start bez wolnego gniazda kończy się błędem `brak wolnego gniazda puli <pula> na tym hoście (zajęte N/N: <sesje>)`; forma lokalna nie ma kolejki (`kolejka: []`) |
| sesja utracona | linux i windows: gotowa sesja, której kontener przestał działać (zatrzymany albo usunięty poza Code CLI), choć katalog sesji został, traci gniazdo przy najbliższym `Status`, `Start` dowolnej sesji albo `VmCatalog` z `occupancy=true`: stan kontenera potwierdza `<program> inspect`, rezerwacja `slots/<n>` znika, `session.json` dostaje `ready: false` i powód `lost`, sesja wypada z `sesje`, a wynik `Status` i `Start` ma wiersz `gniazdo <n> zwolnione: maszyna sesji <vm_session> nie działa (kontener zatrzymany|kontener usunięty); katalog sesji zostaje do Stop albo ponownego Start tej sesji`; operacje tej sesji kończą się błędem `maszyna sesji <vm_session> nie działa (<powód>), gniazdo zwolnione — zakończ sesję (Stop) albo zacznij od nowa (Start)`; android: gniazdo `<stan>/slots/<n>` gotowej sesji z martwym kontenerem przechodzi do `<stan>/lost/<id>` (warstwy sesji zostają, `session.json` dostaje `gotowa: false` i powód `utrata`), wynik `Status`, `Start` dowolnej sesji i operacji tej sesji ma ten sam wiersz zwolnienia, a zatrzymany kontener gniazda usuwa start następnej sesji w tym gnieździe; design-studio: wpis `sesja.json` gotowego sandboxa z martwym kontenerem dostaje powód `utrata`, sandbox wypada z `sesje` puli `design-studio-<rodzaj>`, a `Status`, `Start` i wykaz pul mają wiersz `gniazdo <n> puli design-studio-<rodzaj> zwolnione: maszyna sesji <vm_session> nie działa (<powód>); katalog sesji zostaje do Stop albo ponownego Start tej sesji`; w obu operacje tej sesji kończą się tym samym błędem, a `Stop` albo `Start` tej sesji usuwa katalog sesji; android: usunięcie kontenera potwierdza wyłącznie komunikat `no such object` albo `no such container` z `inspect`, a niedostępny demon, brak uprawnień do gniazda albo przekroczony limit kroku kończą operację błędem `stan kontenera <nazwa> nieznany: <komunikat>` bez zwolnienia gniazda |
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
4. `Upload` i `Get`: tar.gz z pliku do pliku przez `scp` (`DANACO_VM_LOCAL_SCP_PROGRAM`) i plik tymczasowy maszyny `DANACO_VM_LOCAL_LINUX_TRANSFER_FILE` (`tar -xzf` w maszynie; `tar --hard-dereference -chzf` z maszyny, rozmiar archiwum sprawdzany przed kopią); pamięć Code CLI nie zależy od rozmiaru przesyłu; `replace=true` czyści katalog pracy przed wysyłką; ścieżki pobrania (najwyżej `DANACO_VM_LOCAL_DOWNLOAD_MAX_PATHS`) bez `..`, bez ścieżek bezwzględnych i bez znaków powłoki; archiwum sprawdza `archive.ts` (bez dowiązań, limity `DANACO_VM_LOCAL_UPLOAD_MAX_MB`, `DANACO_VM_LOCAL_RESULTS_MAX_MB`, `DANACO_VM_LOCAL_ARCHIVE_MAX_FILES`).

### Stos windows

Odpowiednik maszyny Windows Danaco (`dockurr/windows`, QEMU/KVM): Windows 11 z kontem `danaco`, OpenSSH z PowerShell jako powłoką, katalog pracy `C:\praca`, ekran VNC na porcie 5900 kontenera, podgląd w przeglądarce na porcie 8006 i RDP na porcie 3389.

1. Wzorzec przy pierwszym starcie albo po zmianie klucza SSH hosta: plik konta `<katalog stanu>/windows/account.env` (`USERNAME` i losowe `PASSWORD` z `PASSWORD_BYTES` bajtów, prawa 0600, przekazywany kontenerowi przez `--env-file`, nigdy w argumentach ani w środowisku Code CLI), skrypt `oem/install.bat` (OpenSSH, klucz hosta w `administrators_authorized_keys`, PowerShell jako powłoka SSH, bez uśpienia i blokady ekranu), instalacja dockur do `template-build/` z notatką postępu co `TEMPLATE_POLL_S` i adresem podglądu instalacji, gotowość po odpowiedzi SSH (do `TEMPLATE_TIMEOUT_S`), zamknięcie ACPI (`stop -t STOP_GRACE_S`), oddanie plików kontu Code CLI (`DANACO_VM_LOCAL_CHOWN_COMMAND`) i zapis `template/` z `WZORZEC.json`.
2. Sesja: pliki stanu dockur `STATE_FILES` skopiowane z wzorca, warstwa `storage/data.qcow2` nad `/wzorzec/data.qcow2`, katalog wymiany `shared/` widoczny w Windows jako `SHARE` (`wejscie` i `wyjscie`), zmienne dockur `ENV` i `RESOURCE_ENV` z przydziału zasobów (`RAM_SIZE`, `CPU_CORES`, `BALLOONING_MIN_MEM`), porty SSH, VNC, podglądu i RDP; przy `VNC_PASSWORD_CHARS` większym od 0 hasło VNC sesji (`VNC_PASSWORD_CHARS` losowych znaków w `storage/VNC_SECRET_FILE`, prawa 0600) przekazane QEMU zmiennymi dockur `DISPLAY` (`VNC_DISPLAY`) i `ARGUMENTS` (`VNC_ARGUMENTS`, obiekt `secret` czytany z pliku), więc port VNC i podgląd noVNC wymagają hasła; gotowość po SSH (do `START_S`) i po starcie pulpitu (`explorer`, do `DESKTOP_WAIT_S`). Odpowiedź startu podaje `podglad` (adres podglądu z `PREVIEW_URL` z hasłem), `vnc` (adres serwera VNC) i `haslo_vnc`. Wartość domyślna `VNC_PASSWORD_CHARS` to 0 (ekran bez hasła, odpowiedź bez `haslo_vnc`, podgląd bez hasła), dopóki próba na żywo z kontenerem dockur nie potwierdzi, że QEMU przyjmuje `password-secret` razem z `websocket=unix`, a port VNC i noVNC pytają o hasło; po udanej próbie Operator ustawia `DANACO_VM_LOCAL_WINDOWS_VNC_PASSWORD_CHARS=8`.
3. `Exec`: skrypt PowerShell (`-EncodedCommand`, kod programu przez `exit $LASTEXITCODE`) w `C:\praca`; `desktop=true` uruchamia program z oknem zadaniem harmonogramu w sesji pulpitu i zwraca plik dziennika `.srodowisko\okno-<id>.log`; po limicie czasu procesy uruchomione z katalogu pracy są kończone. Polecenie ma od 1 do `COMMAND_MAX_CHARS` znaków.
4. `Upload` i `Get`: pliki przez katalog wymiany i `robocopy` (`replace=true` jako `/MIR`, bez katalogu `.srodowisko`); ścieżki pobrania bez `..`, liter dysków i znaków niedozwolonych w nazwach Windows; katalog wymiany jest czyszczony po każdym przesyle.
5. `Screenshot` i `Input`: klient VNC formy lokalnej (`local/vnc.ts`, sekcja „Klient VNC formy lokalnej”) na porcie hosta publikującym port `VNC_PORT` (limit `VNC_TIMEOUT_S`, ustawienia klienta `DANACO_VM_LOCAL_VNC_*`). Serię akcji sprawdza klient VNC przed przygotowaniem maszyny: od 1 do `DANACO_VM_LOCAL_VNC_MAX_ACTIONS`, współrzędne do `DANACO_VM_LOCAL_VNC_COORDINATE_MAX`, `type` do `DANACO_VM_LOCAL_VNC_TYPE_MAX_CHARS` znaków bez znaków sterujących, `key` w zapisie `ctrl-s` albo `ctrl+s` (do `DANACO_VM_LOCAL_VNC_KEY_PARTS_MAX` członów), `pause` do `DANACO_VM_LOCAL_VNC_PAUSE_MAX_S` s; `paste` (jedna na wywołanie, do `DANACO_VM_LOCAL_VNC_PASTE_MAX_CHARS` znaków) przechodzi przez schowek pulpitu i `ctrl-v`, bo wpisywanie przez VNC gubi znaki. Powód błędu połączenia ma przedrostek klienta (`zrzut ekranu nie powiódł się: `, `sterowanie nie powiodło się: `), a przerwana seria podaje liczbę wykonanych akcji.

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
| `DANACO_VM_LOCAL_SCP_PROGRAM` | scp | program kopii plików między hostem a maszyną linux (archiwum przesyłu z pliku do pliku) |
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
| `DANACO_VM_LOCAL_LINUX_IMAGE` | docker.io/dockurr/windows@sha256:0cff9eb0e7aee9953e55bc682852ca4fdca233145a58ae1ec94f0b0c01a2ed30 | obraz kontenera z QEMU i `qemu-img` (ten sam obraz co maszyny Windows Danaco) |
| `DANACO_VM_LOCAL_LINUX_RUN_ARGS` | --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 | dodatkowe argumenty kontenera maszyny i budowy wzorca |
| `DANACO_VM_LOCAL_LINUX_QEMU_PROGRAM` | qemu-system-x86_64 | program QEMU w obrazie |
| `DANACO_VM_LOCAL_LINUX_QEMU_ARGS` | -machine q35,accel=kvm -cpu host -smp {cpus} -m {memory_mb}M -device virtio-balloon-pci,free-page-reporting=on -drive file={disk},if=virtio,discard=unmap,detect-zeroes=unmap -nic user,model=virtio-net-pci{network} -object rng-random,id=los,filename=/dev/urandom -device virtio-rng-pci,rng=los -display none -monitor none -serial file:{console} | argumenty QEMU; pola: przydział, dysk, przekierowanie SSH, plik konsoli |
| `DANACO_VM_LOCAL_LINUX_QEMU_IMG_PROGRAM` | qemu-img | program `qemu-img` w obrazie stosu linux |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_MOUNT` | /wzorzec | punkt podpięcia wzorca w kontenerze |
| `DANACO_VM_LOCAL_LINUX_SESSION_MOUNT` | /sesja | punkt podpięcia katalogu sesji w kontenerze |
| `DANACO_VM_LOCAL_LINUX_DISK_FILE` | dysk.qcow2 | plik dysku wzorca i warstwy sesji maszyny linux |
| `DANACO_VM_LOCAL_LINUX_CONSOLE_FILE` | konsola.log | plik konsoli szeregowej maszyny w katalogu sesji |
| `DANACO_VM_LOCAL_LINUX_FORWARD_PORT` | 2222 | port kontenera przekierowany do SSH maszyny |
| `DANACO_VM_LOCAL_LINUX_GUEST_SSH_PORT` | 22 | port SSH w maszynie |
| `DANACO_VM_LOCAL_LINUX_USER` | danaco | konto w maszynie |
| `DANACO_VM_LOCAL_LINUX_WORK_DIR` | /home/danaco/praca | katalog pracy maszyny linux |
| `DANACO_VM_LOCAL_LINUX_PROGRAMS_DIR` | /home/danaco/programy | katalog programów maszyny |
| `DANACO_VM_LOCAL_LINUX_PID_FILE` | /tmp/.danaco-exec-{id}.pid | plik numeru grupy procesów polecenia w maszynie |
| `DANACO_VM_LOCAL_LINUX_TRANSFER_FILE` | /tmp/.danaco-transfer-{id}.tar.gz | plik tymczasowy archiwum przesyłu w maszynie (wysyłka i pobranie przez scp) |
| `DANACO_VM_LOCAL_LINUX_DESCRIBE_COMMAND` | `. /etc/os-release; echo "$PRETTY_NAME"; nproc; free -g \| awk '/Mem/{print $2}'` | polecenie opisu systemu po starcie (nazwa, wątki, pamięć w GB) |
| `DANACO_VM_LOCAL_LINUX_KILL_MARGIN_S` | 5 | zapas `timeout -s KILL` w maszynie ponad limit polecenia |
| `DANACO_VM_LOCAL_LINUX_START_S` | 180 | najdłuższy czas do odpowiedzi SSH maszyny linux po starcie w sekundach |
| `DANACO_VM_LOCAL_LINUX_MIN_CPUS` | 2 | wymagana liczba wątków procesora hosta i najmniejszy przydział vCPU |
| `DANACO_VM_LOCAL_LINUX_MAX_CPUS` | 16 | najwyższy przydział vCPU maszyny linux |
| `DANACO_VM_LOCAL_LINUX_MIN_MEMORY_MB` | 2048 | wymagana pamięć hosta i najmniejszy przydział pamięci maszyny w MB |
| `DANACO_VM_LOCAL_LINUX_MAX_MEMORY_MB` | 16384 | najwyższy przydział pamięci maszyny linux w MB |
| `DANACO_VM_LOCAL_LINUX_MIN_DISK_GB` | 20 | wymagane wolne miejsce katalogu stanu w GB |
| `DANACO_VM_LOCAL_LINUX_DISK_GB` | 40 | rozmiar dysku wzorca (cienki) |
| `DANACO_VM_LOCAL_LINUX_COMMAND_MAX_CHARS` | 64000 | najdłuższe polecenie `VmLinuxExec` w znakach |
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
| `DANACO_VM_LOCAL_WINDOWS_IMAGE` | docker.io/dockurr/windows@sha256:0cff9eb0e7aee9953e55bc682852ca4fdca233145a58ae1ec94f0b0c01a2ed30 | obraz dockur z Windows i `qemu-img` |
| `DANACO_VM_LOCAL_WINDOWS_ENV` | VERSION=11e REGION=pl-PL KEYBOARD=pl-PL RAM_CHECK=N DISK_FMT=qcow2 USER_PORTS=22 BALLOONING=Y BALLOONING_RAM_THRESHOLD=70 BALLOONING_RAM_THRESHOLD_HARD=85 | zmienne dockur rozdzielone odstępem |
| `DANACO_VM_LOCAL_WINDOWS_RESOURCE_ENV` | RAM_SIZE={memory_gb}G CPU_CORES={cpus} BALLOONING_MIN_MEM={balloon_gb}G | zmienne dockur z przydziału zasobów |
| `DANACO_VM_LOCAL_WINDOWS_RUN_ARGS` | --device /dev/net/tun --cap-add NET_ADMIN --stop-timeout 120 | dodatkowe argumenty kontenera |
| `DANACO_VM_LOCAL_WINDOWS_USER` | danaco | konto Windows (pole `USERNAME` pliku konta i konto SSH) |
| `DANACO_VM_LOCAL_WINDOWS_WORK_DIR` | C:\praca | katalog pracy maszyny windows |
| `DANACO_VM_LOCAL_WINDOWS_SHARE` | \\host.lan\Data | udział katalogu wymiany widziany w Windows |
| `DANACO_VM_LOCAL_WINDOWS_STORAGE_MOUNT` | /storage | punkt podpięcia dysku sesji w kontenerze dockur |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_MOUNT` | /wzorzec | punkt podpięcia wzorca |
| `DANACO_VM_LOCAL_WINDOWS_OEM_MOUNT` | /oem | punkt podpięcia skryptu pierwszego logowania |
| `DANACO_VM_LOCAL_WINDOWS_SHARED_MOUNT` | /shared | punkt podpięcia katalogu wymiany |
| `DANACO_VM_LOCAL_WINDOWS_DISK_FILE` | data.qcow2 | plik dysku wzorca i warstwy sesji maszyny windows |
| `DANACO_VM_LOCAL_WINDOWS_STATE_FILES` | windows.base windows.boot windows.mac windows.rom windows.vars windows.ver | pliki stanu dockur kopiowane z wzorca do sesji |
| `DANACO_VM_LOCAL_WINDOWS_QEMU_IMG_PROGRAM` | qemu-img | program `qemu-img` w obrazie dockur |
| `DANACO_VM_LOCAL_WINDOWS_AUTHORIZED_KEYS_FILE` | C:\ProgramData\ssh\administrators_authorized_keys | plik kluczy administratorów OpenSSH wpisywany przez skrypt OEM |
| `DANACO_VM_LOCAL_WINDOWS_SSH_SHELL` | C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe | powłoka OpenSSH ustawiana przez skrypt OEM |
| `DANACO_VM_LOCAL_WINDOWS_TIMEOUT_CLEANUP_COMMAND` | `dotnet build-server shutdown 2>$null \| Out-Null` | polecenie dopisywane do sprzątania po przekroczeniu czasu polecenia |
| `DANACO_VM_LOCAL_WINDOWS_SSH_PORT` | 22 | port SSH kontenera |
| `DANACO_VM_LOCAL_WINDOWS_VNC_PORT` | 5900 | port ekranu VNC kontenera |
| `DANACO_VM_LOCAL_WINDOWS_WEB_PORT` | 8006 | port podglądu ekranu w przeglądarce |
| `DANACO_VM_LOCAL_WINDOWS_RDP_PORT` | 3389 | port RDP kontenera (TCP i UDP) |
| `DANACO_VM_LOCAL_WINDOWS_MIN_CPUS` | 2 | wymagana liczba wątków procesora hosta i najmniejszy przydział vCPU |
| `DANACO_VM_LOCAL_WINDOWS_MAX_CPUS` | 16 | najwyższy przydział vCPU maszyny windows |
| `DANACO_VM_LOCAL_WINDOWS_MIN_MEMORY_MB` | 4096 | wymagana pamięć hosta i najmniejszy przydział pamięci maszyny w MB |
| `DANACO_VM_LOCAL_WINDOWS_MAX_MEMORY_MB` | 32768 | najwyższy przydział pamięci maszyny windows w MB |
| `DANACO_VM_LOCAL_WINDOWS_BALLOON_MIN_MB` | 4096 | najmniejsza pamięć Windows przy ściskaniu balonem |
| `DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB` | 64 | wymagane wolne miejsce katalogu stanu w GB |
| `DANACO_VM_LOCAL_WINDOWS_START_S` | 300 | najdłuższy czas do odpowiedzi SSH maszyny windows po starcie w sekundach |
| `DANACO_VM_LOCAL_WINDOWS_DESKTOP_WAIT_S` | 90 | najdłuższe oczekiwanie na pulpit po odpowiedzi SSH |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_TIMEOUT_S` | 7200 | najdłuższa instalacja wzorca |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_POLL_S` | 30 | odstęp sprawdzania końca instalacji i notatek postępu |
| `DANACO_VM_LOCAL_WINDOWS_STOP_GRACE_S` | 180 | czas zamknięcia ACPI po instalacji wzorca |
| `DANACO_VM_LOCAL_WINDOWS_PASSWORD_BYTES` | 18 | liczba losowych bajtów hasła konta |
| `DANACO_VM_LOCAL_WINDOWS_VNC_PASSWORD_CHARS` | 0 | długość losowego hasła VNC sesji (uwierzytelnienie VNC typu 2 używa najwyżej 8 znaków); 0 wyłącza hasło; domyślnie 0 do próby na żywo z kontenerem dockur, po udanej próbie 8 |
| `DANACO_VM_LOCAL_WINDOWS_VNC_SECRET_FILE` | vnc.secret | plik hasła VNC (0600) w katalogu dysku sesji, w kontenerze pod `STORAGE_MOUNT` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_DISPLAY` | vnc=:0,websocket=unix:/run/shm/vnc-ws.sock,password-secret=danaco-vnc | zmienna `DISPLAY` dockur przy haśle VNC (gniazdo WebSocket podglądu `qemux/qemu` 7.48) |
| `DANACO_VM_LOCAL_WINDOWS_VNC_ARGUMENTS` | -object secret,id=danaco-vnc,file={file} | zmienna `ARGUMENTS` dockur przy haśle VNC; `{file}` to plik hasła w kontenerze |
| `DANACO_VM_LOCAL_WINDOWS_PREVIEW_URL` | http://{host}:{port}/?autoconnect=1&resize=scale&password={password} | adres podglądu noVNC z hasłem VNC sesji |
| `DANACO_VM_LOCAL_WINDOWS_COMMAND_MAX_CHARS` | 16000 | najdłuższe polecenie `VmWindowsExec` w znakach |
| `DANACO_VM_LOCAL_WINDOWS_OUTPUT_WIDTH` | 4096 | szerokość wierszy wyjścia PowerShell |
| `DANACO_VM_LOCAL_WINDOWS_VNC_TIMEOUT_S` | 60 | limit czasu połączenia VNC |
| `DANACO_VM_LOCAL_WINDOWS_CLIPBOARD_WAIT_S` | 10 | najdłuższe oczekiwanie na schowek pulpitu przed wklejeniem |

### Stos android formy lokalnej (`DANACO_VM_LOCAL_ANDROID_*`)

Stos `ANDROID_STACK` (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/android.ts`, pomocniki `local/android-device.ts`, `android-image.ts`, `android-template.ts`, `android-slots.ts`, `android-operations.ts`, `android-input.ts`, `android-ui.ts`, `android-settings.ts`) odtwarza pulę android maszyn Danaco (`vm_broker/pool_android.py`, `pools/android/Dockerfile`) na hoście Code CLI: emulator Androida bez okna z KVM w kontenerze, sesja na warstwach qcow2 nad wzorcem AVD, adb wewnątrz kontenera. Każdy proces uruchamia środowisko kontenerów podane przez backend formy lokalnej (`ContainerRuntime.run`, czyli `context.spawn`); backend wskazuje też katalog stanu stosu (dalej `<stan>`). Wymagania wobec hosta (`requirements`): `/dev/kvm`, `CPUS` procesorów, `MEMORY_MB` pamięci i `DISK_GB` wolnego dysku, bez programów hosta poza środowiskiem kontenerów.

| Etap | Działanie |
|---|---|
| obraz | Gdy środowisko kontenerów nie zna obrazu `IMAGE`, stos buduje go poleceniem `build -t <IMAGE> -f - <stan>/image-context`, a przepis podaje na wejściu: `BASE_IMAGE`, pakiety `SYSTEM_PACKAGES` i `JAVA_PACKAGE`, Android SDK w `CONTAINER_SDK_DIR` (`cmdline-tools` z `CMDLINE_TOOLS_URL`, przez `sdkmanager` pakiety `SDK_PACKAGES` i `SYSTEM_IMAGE` po akceptacji licencji) bundletool z `BUNDLETOOL_URL` w `CONTAINER_BUNDLETOOL` oraz narzędzia urządzenia w `CONTAINER_DEVICE_TOOLS/bin`: statyczny curl z `DEVICE_CURL_URL` po sprawdzeniu sumy `DEVICE_CURL_SHA256` (`curl-statyczny`) i wrapper `curl` rozwiązujący nazwy przez DNS over HTTPS (`DEVICE_DOH_URL`), bo statyczny curl nie korzysta z resolvera Androida. Budowa jest jednorazowa, wymaga sieci i trwa kilkanaście minut; kroki budowy trafiają do notatki zadania. `SDK_DIR` podpina SDK hosta tylko do odczytu w miejscu SDK obrazu. |
| wzorzec AVD | Pierwszy start (brak `<stan>/template/avd/danaco.avd/userdata-qemu.img`) zakłada AVD `danaco` z obrazu systemu (bez Sklepu Play, kamer i dźwięku, zimny start), uruchamia go, ustawia urządzenie (bez animacji, ekran nie gaśnie, instalacja z adb bez weryfikacji, strefa `TIMEZONE`, język `LOCALE`), zapisuje sieć Wi-Fi `AndroidWifi`, restartuje system, zamyka go czysto i spłaszcza warstwy qcow2 programem `qemu-img` z SDK obrazu. Opis wzorca: `<stan>/template/WZORZEC.json` (data, Android, API, język, wersja emulatora, obraz systemu, ustawienia). Start równoległy czeka na budowę innego procesu (blokada `<stan>/template.lock` z numerem procesu; blokada procesu, który nie działa, jest zdejmowana). Nowy wzorzec buduje start po usunięciu `<stan>/template`. |
| sesja | Gniazdo `<stan>/slots/<n>` z zapisem `session.json` oraz katalogami `sesja` (AVD z dowiązaniami do obrazów wzorca, katalog domowy, pliki tymczasowe, klucz debug) i `wymiana` (`wejscie`, `wyjscie`). Liczba gniazd: `SLOTS`, ograniczone do liczby emulatorów, które pomieszczą procesory i pamięć hosta (`CPUS`, `MEMORY_MB`), co najmniej 1. Kontener `<DANACO_VM_LOCAL_CONTAINER_PREFIX>-android-<skrót>-<n>` (`<skrót>`: 8 znaków SHA-256 ścieżki katalogu stanu, więc kontenery różnych kont i hostów na wspólnym środowisku kontenerów się nie zderzają) z etykietami rdzenia `<DANACO_VM_LOCAL_LABEL_PREFIX>.form=local`, `.environment=android`, `.kind=session`, `.slot=<n>`, `.session=<vm_session>`, `.profile=<profil>`, kontem procesów rdzenia (`--user` z `DANACO_VM_LOCAL_DOCKER_HOST_ID` albo `DANACO_VM_LOCAL_PODMAN_HOST_ID`) i dostępem do KVM rdzenia (`--device DANACO_VM_LOCAL_KVM_DEVICE` z `DANACO_VM_LOCAL_DOCKER_KVM_ARGS` albo `DANACO_VM_LOCAL_PODMAN_KVM_ARGS`), bez uprawnień (`--cap-drop ALL`, `no-new-privileges`, `--pids-limit PIDS_LIMIT`). Montowania: wzorzec tylko do odczytu w `MOUNT_TEMPLATE`, `sesja` w `MOUNT_SESSION`, `wymiana` w `MOUNT_EXCHANGE`, narzędzia dodatkowe w `MOUNT_DEVICE_TOOLS` (gdy istnieje `DEVICE_TOOLS_DIR/bin`). Emulator: `-no-window -no-audio -no-boot-anim -gpu GPU_MODE -no-metrics -ports CONSOLE_PORT,CONSOLE_PORT+1 -no-snapshot`. Po starcie systemu (`BOOT_TIMEOUT_S`): pulpit (`LAUNCHER_WAIT_S`), `adb root` (`ROOT_ATTEMPTS` prób po `ROOT_WAIT_S`), Wi-Fi z próbą `ping NETWORK_PROBE_HOST` (`NETWORK_WAIT_S`; brak sieci nie przerywa startu, wynik podaje przyczynę), narzędzia urządzenia w `DEVICE_BIN_DIR` (`adb push` curl z obrazu, potem plików `DEVICE_TOOLS_DIR/bin`; pole `narzedzia` wyniku startu). `ADB_PUBLISH_PORT` większe od 0 publikuje serwer adb gniazda `n` na `<DANACO_VM_LOCAL_BIND_ADDRESS>:<ADB_PUBLISH_PORT + n - 1>`. Profile `phone` (`telefon`, ekran `PHONE_SCREEN`) i `tablet` (ekran `TABLET_SCREEN`) różnią się tylko ekranem w `config.ini` sesji. |
| kolejka | Przy zajętych gniazdach start czeka najwyżej `DANACO_TOOLS_VM_START_QUEUE_S` w kolejce plików `<stan>/queue`; gniazdo zajmuje pierwszy wpis żywego procesu. Przy każdym przejściu gniazda porzucone (start przerwany razem z procesem) są zwalniane, a gniazda gotowych sesji bez działającego kontenera przechodzą do `<stan>/lost` z wierszem zwolnienia w wyniku startu. Ponowny start tej samej `vm_session` przy działającej sesji zwraca `juz_trwala`; start trwający w innym wywołaniu jest przeczekiwany. |
| zatrzymanie | Usunięcie kontenera i katalogu gniazda (warstwy sesji, przesłane i pobierane pliki). |

| Operacja | Wykonanie |
|---|---|
| `status`, `pools` | Pola operacji `stan` maszyn Danaco: `gniazda`, `sesje` (`zadanie`, `gniazdo`, `profil`, `gotowa`, `trwa_s`, `bezczynna_s`, `kontener`), `kolejka`, `wolne_gb` (wolne miejsce podane przez backend), `wzorzec`, `obraz`, `maszyny`; sesja bez działającego kontenera ma `gotowa: false`. |
| `exec` | `setsid sh -c` w kontenerze z `timeout -s KILL <limit polecenia + EXEC_KILL_MARGIN_S>` i powłoką urządzenia przez adb, polecenie do `COMMAND_MAX_CHARS` znaków, `PATH` urządzenia uzupełniony o `DEVICE_BIN_DIR`; po limicie albo zatrzymaniu zadania grupa procesów w kontenerze dostaje `SIGKILL`, a wynik ma `timedOut` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. |
| `upload` | Archiwum tar.gz zgodne z archiwami maszyn Danaco rozpakowane do `wymiana/wejscie` (`MOUNT_EXCHANGE/wejscie` w kontenerze); `replace` czyści katalog; limity rdzenia `DANACO_VM_LOCAL_UPLOAD_MAX_MB` i `DANACO_VM_LOCAL_ARCHIVE_MAX_FILES`; wynik wymienia pakiety `.apk` i `.aab`. |
| `get` | Od 1 do `DANACO_VM_LOCAL_DOWNLOAD_MAX_PATHS` ścieżek w katalogach `DOWNLOAD_PREFIXES` (ścieżka względna liczy się od `/sdcard/`, bez `..` i znaków powłoki), wzorce przez `ls -d` do `DOWNLOAD_MAX_MATCHES` trafień, `adb pull` do `wymiana/wyjscie`, potem archiwum do katalogu docelowego ze ścieżką urządzenia (`sdcard/Download/raport.txt`) w limitach `DANACO_VM_LOCAL_RESULTS_MAX_MB` i `DANACO_VM_LOCAL_ARCHIVE_MAX_FILES`. |
| `screenshot` | `adb exec-out screencap -p` do pliku katalogu `sesja`, kontrola sygnatury PNG, zapis w pliku docelowym hosta. |
| `input` | Jeden gest na żądanie: `input tap`, `input swipe … SWIPE_MS`, `input text` (od 1 do `TYPE_MAX_CHARS` znaków ASCII, odstęp jako `%s`), `input keyevent` (nazwy `enter`, `wstecz`, `back`, `esc`, `home`, `start`, `tab`, `del`, `backspace`, `delete`, `menu`, `aplikacje`, `app_switch`, `power`, `gora`, `dol`, `lewo`, `prawo`, `spacja`, `szukaj`, `glosniej`, `ciszej`, zapis `KEYCODE_…` albo kod liczbowy); współrzędne od 0 do `MAX_COORDINATE`; błąd gestu przerywa serię `VmAndroidInput`. |
| `install` | Plik z `wejscie` bez dowiązań na ścieżce. APK: pakiet z `apkanalyzer manifest application-id` (`APK_ANALYZER` względem SDK), `adb install -r -t -g`. AAB: klucz debug sesji (`CONTAINER_KEYTOOL`, hasło `DEBUG_KEYSTORE_PASS`), `bundletool build-apks` i `extract-apks` (`CONTAINER_JAVA`) dla specyfikacji urządzenia (ABI z `SYSTEM_IMAGE`, `LOCALE`, gęstość i API odczytane z urządzenia), `adb install-multiple`; pakiet z `bundletool dump manifest`. |
| `run` | Aktywność podana albo startowa z `cmd package resolve-activity`, `am start -W`, czas startu z `TotalTime`. |
| `ui` | `uiautomator dump`: elementy z tekstem, opisem albo klikalne, ze środkiem (`srodek`) i granicami, najwyżej `UI_MAX_ELEMENTS`. |
| `logcat` | `logcat -d -v threadtime -t <linie>` (bez `lines` `LOGCAT_LINES`, zakres `LOGCAT_LINES_MIN`–`LOGCAT_LINES_MAX`), proces pakietu (`pidof`), filtr znaczników; po wierszu `--- bufor awarii ---` bufor `crash` (`CRASH_LINES` wierszy); limity tekstu `LOG_MAX_CHARS` i `CRASH_MAX_CHARS`. |

Błąd operacji wraca jako wynik z kodem `DANACO_VM_LOCAL_ERROR_CODE` (domyślnie 1) i opisem po polsku w `stderr`; upływ `timeoutS` żądania daje `timedOut` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. Różnice wobec puli android maszyn Danaco: brak przekazania portów hosta (`host_ports`) i trybu `wzorzec` z zatwierdzaniem (wzorzec buduje pierwszy start), Android SDK, Java i bundletool pochodzą z obrazu stosu, a nie z katalogu programów hosta.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_ANDROID_IMAGE` | danaco/vm-local-android:2 | obraz stosu budowany lokalnie przy pierwszym starcie; zmiana przepisu wymaga nowego znacznika |
| `DANACO_VM_LOCAL_ANDROID_BASE_IMAGE` | docker.io/library/debian:bookworm-slim@sha256:3783cc01769c7b2b1b83a5c5ad96c815348e28ed7da68e2e3687004faa906251 | obraz bazowy przepisu z pełną nazwą rejestru i skrótem |
| `DANACO_VM_LOCAL_ANDROID_SYSTEM_PACKAGES` | libx11-6 libx11-xcb1 libxext6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libnss3 libdrm2 libgbm1 libpulse0 ca-certificates socat curl unzip xz-utils | pakiety Debiana: biblioteki emulatora bez okna i programy budowy |
| `DANACO_VM_LOCAL_ANDROID_JAVA_PACKAGE` | openjdk-17-jre-headless | Java dla `sdkmanager`, `apkanalyzer`, `keytool` i bundletool |
| `DANACO_VM_LOCAL_ANDROID_CMDLINE_TOOLS_URL` | https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip | archiwum Android SDK Command-line Tools |
| `DANACO_VM_LOCAL_ANDROID_SDK_PACKAGES` | platform-tools emulator | pakiety `sdkmanager` poza obrazem systemu, rozdzielone odstępami |
| `DANACO_VM_LOCAL_ANDROID_SYSTEM_IMAGE` | system-images;android-35;google_apis;x86_64 | pakiet obrazu systemu; wyznacza platformę, znacznik i ABI AVD |
| `DANACO_VM_LOCAL_ANDROID_BUNDLETOOL_URL` | https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar | plik JAR bundletool |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_CURL_URL` | https://github.com/stunnel/static-curl/releases/download/8.23.0/curl-linux-x86_64-musl-8.23.0.tar.xz | archiwum statycznego curl 8.23.0 (musl, x86_64) wbudowanego w obraz dla urządzenia |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_CURL_SHA256` | 049f982cb7db34e745cc0be0bdce2246b51fbf7ef17fc95ce37980f711ca91bb | suma SHA-256 archiwum curl; niezgodność przerywa budowę obrazu |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_DOH_URL` | https://1.1.1.1/dns-query | serwer DNS over HTTPS wrappera `curl` w urządzeniu |
| `DANACO_VM_LOCAL_ANDROID_BUILD_TIMEOUT_S` | 3600 | limit budowy obrazu w sekundach |
| `DANACO_VM_LOCAL_ANDROID_SDK_DIR` | puste | SDK hosta podpinane tylko do odczytu w miejscu SDK obrazu; puste oznacza SDK obrazu |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_SDK_DIR` | /sdk | katalog Android SDK w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_BUNDLETOOL` | /opt/bundletool/bundletool.jar | bundletool w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_DEVICE_TOOLS` | /opt/urzadzenie | katalog narzędzi urządzenia w obrazie (`bin/curl`, `bin/curl-statyczny`) |
| `DANACO_VM_LOCAL_ANDROID_APK_ANALYZER` | cmdline-tools/latest/bin/apkanalyzer | `apkanalyzer` względem katalogu SDK |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_JAVA` | java | program Java w kontenerze (bundletool) |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_KEYTOOL` | keytool | program `keytool` w kontenerze (klucz debug) |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_SESSION` | /sesja | katalog sesji w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_TEMPLATE` | /wzorzec | katalog wzorca w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_EXCHANGE` | /wymiana | katalog wymiany plików w kontenerze |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_DEVICE_TOOLS` | /urzadzenie | katalog narzędzi urządzenia w kontenerze |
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
| `DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR` | (pusta) | katalog hosta z podkatalogiem `bin` narzędzi dodatkowych, wgrywanych do urządzenia osobnym `adb push` po curl z obrazu (ta sama nazwa zastępuje program z obrazu); obraz bez `/opt/urzadzenie/bin` nie blokuje narzędzi hosta, a brak curl daje uwagę w wyniku startu; pusta wartość albo brak podkatalogu pomija narzędzia dodatkowe |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_BIN_DIR` | /data/local/tmp/bin | katalog narzędzi w urządzeniu, dopisywany do `PATH` poleceń |
| `DANACO_VM_LOCAL_ANDROID_LOCALE` | pl-PL | język urządzenia we wzorcu i w specyfikacji AAB |
| `DANACO_VM_LOCAL_ANDROID_TIMEZONE` | Europe/Warsaw | strefa czasu urządzenia we wzorcu |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_PROBE_HOST` | example.org | nazwa sprawdzana przez `ping` po połączeniu Wi-Fi |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_PROBE_COMMAND` | ping -c 1 -W 3 {host} | próba sieci urządzenia; `{host}` to `NETWORK_PROBE_HOST` |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_WIFI_COMMAND` | svc wifi enable; cmd wifi connect-network AndroidWifi open | włączenie Wi-Fi emulatora przed próbą sieci |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_BASE` | /sdcard/ | katalog, od którego liczą się względne ścieżki pobrania |
| `DANACO_VM_LOCAL_ANDROID_RUN_TIMEOUT_S` | 120 | limit startu kontenera |
| `DANACO_VM_LOCAL_ANDROID_STEP_TIMEOUT_S` | 120 | limit jednego kroku adb albo środowiska kontenerów |
| `DANACO_VM_LOCAL_ANDROID_PROBE_TIMEOUT_S` | 15 | limit jednej próby stanu urządzenia |
| `DANACO_VM_LOCAL_ANDROID_BOOT_TIMEOUT_S` | 240 | limit startu systemu sesji |
| `DANACO_VM_LOCAL_ANDROID_TEMPLATE_BOOT_TIMEOUT_S` | 300 | limit startu systemu przy budowie wzorca |
| `DANACO_VM_LOCAL_ANDROID_LAUNCHER_WAIT_S` | 60 | najdłuższe oczekiwanie na pulpit po starcie systemu |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_WAIT_S` | 60 | najdłuższe oczekiwanie na internet w urządzeniu |
| `DANACO_VM_LOCAL_ANDROID_ROOT_ATTEMPTS` | 3 | liczba prób `adb root` |
| `DANACO_VM_LOCAL_ANDROID_ROOT_WAIT_S` | 30 | oczekiwanie na uid 0 po jednej próbie |
| `DANACO_VM_LOCAL_ANDROID_LOG_LINES` | 15 | liczba wierszy końca dziennika kontenera w błędzie startu emulatora |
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
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_MAX_MATCHES` | 200 | najwyższa liczba trafień wzorca jednej ścieżki |
| `DANACO_VM_LOCAL_ANDROID_LISTED_MAX` | 50 | najwięcej pozycji wykazów w odpowiedzi `upload` i `get` (pakiety, ścieżki, pominięte pliki) |
| `DANACO_VM_LOCAL_ANDROID_DEBUG_KEYSTORE_PASS` | android | hasło klucza debug podpisującego APK z AAB (jawne jak w Android SDK) |

### Stos design-studio formy lokalnej (`DANACO_VM_LOCAL_STUDIO_*`)

Plik `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/studio.ts` (`STUDIO_STACK`, `createStudioStack(screen)`) z modułami `studio-settings.ts`, `studio-host.ts`, `studio-image.ts`, `studio-program.ts`, `studio-session.ts`, `studio-files.ts` i `studio-render.ts` w tym samym katalogu. Semantyka odpowiada sandboxowi studia maszyn Danaco (`vm_broker/pool_studio.py`, `studio_executor.py`, `studio_preview.py`, `studio_render.py`), wykonanie należy do środowiska kontenerów hosta Code CLI (`ContainerRuntime` backendu lokalnego: Docker albo Podman, wyłącznie przez `context.spawn`).

- **Obraz.** Obraz `<IMAGE>:<12 znaków skrótu SHA-256 pliku budowy>` powstaje lokalnie poleceniem `build -t <obraz> -f - <katalog stanu>/design-studio/build` z plikiem budowy na standardowym wejściu: system `BASE_IMAGE` (domyślnie Debian 13), pakiety `PACKAGES` instalowane poleceniem `PACKAGE_INSTALL` (Xvfb, openbox, x11vnc, websockify i noVNC, programy profili graphics, web, 3d, animation, video i narzędzia arkusza: Pillow, ImageMagick, librsvg, poppler, ffmpeg), pakiety `NPM_PACKAGES` (HyperFrames), konto sesji o uid i gid procesu Code CLI (`USER_SETUP`), program sesji `studio-sesja` (`PROGRAM_PATH`, Python 3) i narzędzie kompozycji `hyperframes-studio` (`COMPOSITION_TOOL_PATH`). Zmiana pakietów albo programu daje nowy znacznik i nową budowę przy najbliższym starcie; etapy budowy trafiają do zdarzeń stanu.
- **Rodzaje i gniazda.** `KINDS` dzieli profile publiczne na trzy rodzaje sandboxa jak w maszynach Danaco: `graphics` (graphics, web), `3d` (3d, animation), `video` (video); strefa w odpowiedziach nosi nazwę `design-studio-<rodzaj>`. Jedna sesja `vm_session` ma najwyżej jeden sandbox każdego rodzaju, a rodzaj ma `SLOTS` gniazd na hoście. Kolejki nie ma: brak wolnego gniazda daje od razu błąd z wykazem sesji rodzaju.
- **Kontener sesji.** `run -d` z etykietami `<LABEL>.stan` (skrót katalogu stanu), `<LABEL>.rola=sesja`, `<LABEL>.rodzaj`; `--init`, system tylko do odczytu (`READ_ONLY`), `TMP_DIR` i `HOME_DIR` w tmpfs (`TMPFS_MB`), `/dev/shm` `SHM_MB`, limity `CPUS` i `MEMORY_MB` (0 bez limitu), sieć `NETWORK` (puste: sieć domyślna środowiska kontenerów; `none`: bez sieci, ale też bez ekranu i podglądu). Projekt jest montowany tylko do odczytu w `PROJECT_DIR`, katalog pracy sesji w `WORK_DIR` (jedyne miejsce zapisu na dysku), katalog wymiany w `EXCHANGE_DIR`, ustawienia i hasło VNC (plik o prawach 0600) tylko do odczytu w `SETTINGS_DIR`. Porty VNC (`VNC_PORT`) i noVNC (`PREVIEW_PORT`) są publikowane wyłącznie na `DANACO_VM_LOCAL_BIND_ADDRESS` hosta z portem przydzielonym przez środowisko kontenerów. Użytkownik procesów: `USER`, a puste — uid:gid Code CLI; Podman bez uprawnień administratora dostaje `--userns=<PODMAN_USERNS>`, a Docker bez uprawnień administratora (`info` z `rootless`) pracuje jako `0:0` kontenera, czyli konto Code CLI na hoście.
- **Program sesji.** `studio-sesja start` stawia magistralę D-Bus, Xvfb (`DISPLAY`, `RESOLUTION`), menedżer okien (`WINDOW_MANAGER`), x11vnc z hasłem sesji, websockify z noVNC (`NOVNC_DIR`) i narzędzie główne profilu (`TOOL_<PROFIL>`; Blender i Kdenlive wczytują najnowszy plik `WORK_EXTENSIONS` z projektu, HyperFrames Studio kopię kompozycji do `COMPOSITION_COPY_MAX_MB`). Gotowość potwierdza `studio-sesja gotowosc <START_S>`; nieudany rozruch usuwa kontener i pliki sesji, a błąd zawiera koniec dziennika kontenera (`LOG_LINES` wierszy).
- **Operacje.** `exec`: `exec -w <WORK_DIR> -e DANACO_STUDIO_PROFIL=<profil> <kontener> <EXEC_TIMEOUT_PROGRAM> --kill-after=<EXEC_KILL_AFTER_S> <limit> <EXEC_INTERPRETER> <polecenie>`; kod `EXEC_TIMEOUT_EXIT` po upływie limitu daje `timedOut` i kod `DANACO_TOOLS_VM_TIMEOUT_CODE`. `upload`: archiwum tar.gz z `packDirectory` zapisane w katalogu wymiany (plik o losowej nazwie, flaga `wx`) i rozpakowane przez `studio-sesja przeslij` w katalogu pracy (zwykłe pliki i katalogi; `replace` czyści katalog pracy poza `.podglad`). `download`: `studio-sesja pobierz` pakuje w sandboxie wskazane ścieżki bez dowiązań, plików specjalnych, `__pycache__` i `*.pyc`; host czyta archiwum z `O_NOFOLLOW` i `O_NONBLOCK`, wyłącznie zwykły plik do `RESULTS_MAX_MB`, i rozpakowuje je `unpackArchive`. `screenshot` i `pointer`: klient VNC formy lokalnej (`local/vnc.ts`) na `DANACO_VM_LOCAL_BIND_ADDRESS` i port VNC hosta z hasłem sesji. `preview`: adres `PREVIEW_URL` (`{host}`, `{port}`, `{password}`) prowadzi wprost do noVNC sandboxa. `profile`: `studio-sesja narzedzie` zamyka narzędzie poprzedniego profilu i uruchamia narzędzie nowego w obrębie rodzaju. `sheet`: `studio-sesja arkusz` buduje arkusz pliku `file` albo najnowszego pliku bieżącej pracy właściwego dla profilu (do `SHEET_DEPTH` poziomów, po ustabilizowaniu pliku przez `SHEET_SETTLE_S`, najdłużej `SHEET_SETTLE_MAX_S`): miniatury obrazu, SVG, PDF (`SHEET_DOCUMENT_PAGES`), strony w szerokościach `SHEET_PAGE_SIZES`, klatek wideo (`SHEET_VIDEO_FRAMES`), sceny `.blend` w Workbench (`SHEET_BLEND_PERCENT`), klatek montażu melt (`SHEET_EDIT_FRAMES`); PNG i opis JSON w `<WORK_DIR>/.podglad` (ostatnie `SHEET_KEEP`), niezmieniony plik daje ten sam `arkusz_id`. Pole `uzupelnienie` jest puste (bez Lighthouse i oceny estetyki).
- **Render.** Wejście z katalogu pracy (pakowane jak `download`, do `RENDER_INPUT_MAX_MB`) trafia do rejestru `<katalog stanu>/design-studio/renders/<id>`; rodzaj, punkt wejścia i ustawienia (`probki`, `rozdzielczosc`, `klatki`, `format`, `jakosc`, `fps`, `crf` w zakresach `RENDER_*_MAX`) rozpoznaje host jak maszyny Danaco. Render wykonuje osobny kontener (`<LABEL>.rola=render`, bez sieci, `--cpu-shares RENDER_CPU_SHARES`, `RENDER_CPUS`, prefiks `RENDER_PRIORITY`, limit `RENDER_MAX_S`), a blokada pliku w katalogu `.blokada` rejestru pozwala na jeden render naraz na hoście; aktywnych renderów jest najwyżej `RENDER_MAX_ACTIVE`. Blender (`-t RENDER_THREADS`) z sekwencji PNG składa MP4 (`RENDER_FPS`, `RENDER_VIDEO_CRF`), HyperFrames renderuje kompozycję (`RENDER_COMPOSITION_WORKERS`), melt projekt `.kdenlive` albo `.mlt` (`RENDER_MELT_CRF`). Każde wywołanie `Render` i `Status` odświeża rejestr: postęp z końca dziennika kontenera, a po końcu kopia wyników do `<projekt>/<RENDER_DIRECTORY>/render-<id>` (kontrola zapisu strażnicy Code CLI); gdy zapis się nie uda, wyniki czekają na odbiór `fetch_id` przez `RENDER_KEEP_S`. Zakończone wpisy znikają z wykazu po `RENDER_HIDE_S`, z rejestru po `RENDER_RETENTION_S`.
- **Pliki hosta.** `<katalog stanu formy lokalnej>/design-studio/`: `sessions/<rodzaj>-<sesja>-<skrót>/` (`sesja.json` 0600, `praca/`, `wymiana/`, `studio/`), `renders/<id>/` (`zadanie.json`, `zlecenie.json`, `wejscie/`, `wyniki/`, `stan/`), `build/` (pusty kontekst budowy), `trash/`. Zatrzymanie i porządek przenoszą katalogi do `trash/`, a opróżnia go kontener porządkowy obrazu studia (`run --rm --network none … rm -rf`), bo pliki należą do użytkownika kontenera.

Wartość `-` ustawienia listowego (`NPM_PACKAGES`, `HOST_PROGRAMS`, `WINDOW_MANAGER`, `RENDER_PRIORITY`, `PODMAN_USERNS`) oznacza listę pustą; wartość pusta daje wartość domyślną.

Stos korzysta też z ustawień rdzenia formy lokalnej: `DANACO_VM_LOCAL_BIND_ADDRESS` (adres publikacji portów VNC i noVNC oraz adres podglądu), `DANACO_VM_LOCAL_ERROR_CODE` (kod wyniku operacji odrzuconej przez stos), `DANACO_VM_LOCAL_ERROR_TAIL_CHARS` (koniec komunikatu procesu w błędzie) i `DANACO_VM_LOCAL_NAME_MAX_CHARS` (część nazwy sesji z `vm_session`), a ekran z ustawień klienta VNC `DANACO_VM_LOCAL_VNC_*`.

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_STUDIO_MIN_CPUS` | 2 | wymaganie stosu: najmniejsza liczba procesorów hosta |
| `DANACO_VM_LOCAL_STUDIO_MIN_MEMORY_MB` | 4096 | wymaganie stosu: najmniejsza pamięć hosta w MB |
| `DANACO_VM_LOCAL_STUDIO_MIN_DISK_GB` | 20 | wymaganie stosu: najmniejsze wolne miejsce katalogu stanu w GB |
| `DANACO_VM_LOCAL_STUDIO_HOST_PROGRAMS` | puste | programy hosta wymagane poza środowiskiem kontenerów (lista) |
| `DANACO_VM_LOCAL_STUDIO_BASE_IMAGE` | docker.io/library/debian:13@sha256:9c6e381421d0f48d1b8133e573f33c185ee16cbf505eda9c4a8a4791b25ea8a6 | obraz bazowy pliku budowy przypięty skrótem indeksu (odczyt API Docker Hub 2026-11-20); `apt-get update` i `npm install -g` nadal biorą najnowsze wersje pakietów |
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

## Forma chmury (`DANACO_VM_CLOUD_*`)

Backend `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/cloud/backend.ts` łączy Code CLI z gotowymi maszynami Danaco w czterech osobnych chmurach, po jednej na środowisko. Każde środowisko ma własny punkt połączenia `DANACO_VM_CLOUD_<ŚRODOWISKO>_ENDPOINT` (`LINUX`, `WINDOWS`, `ANDROID`, `DESIGN_STUDIO`); domyślnie wszystkie cztery wskazują gniazdo usługi maszyn Danaco `unix:///run/danaco-vm-broker/api.sock`. Kolejkę, przydział gniazd, limity ról i czas sesji prowadzi chmura; backend przekazuje jej żądania, postęp kolejki i wyniki.

### Transport i uwierzytelnienie

| Zapis punktu połączenia | Transport | Uwierzytelnienie |
|---|---|---|
| `unix:///ścieżka.sock` | gniazdo uniksowe na hoście Code CLI | konto procesu odczytane przez usługę z jądra; wymaga dostępu do gniazda (grupa gniazda) |
| `tls://host:port` | TLS z weryfikacją certyfikatu i nazwy hosta (`rejectUnauthorized`), zaufane CA systemu albo plik `TLS_CA_FILE`, nazwa weryfikacji `TLS_SERVER_NAME` | wiersz uwierzytelnienia z tokenem |
| `tcp://127.0.0.1:port`, `tcp://[::1]:port` | TCP wyłącznie na pętli zwrotnej (tunel do bramy chmury); inny host jest powodem niedostępności | wiersz uwierzytelnienia z tokenem |

Dla `tls` i `tcp` pierwszy wiersz połączenia to `{"typ":"uwierzytelnienie","token":<treść pliku tokenu>,"klient":<CLIENT_NAME>,"wersja":<CLIENT_VERSION>,"srodowisko":<linux|windows|android|design-studio>}`. Chmura odpowiada `{"typ":"uwierzytelniono"}` albo ramką `{"typ":"koniec","ok":false,"blad":…}`; odmowa daje kod `DANACO_TOOLS_VM_UNAVAILABLE_CODE` z treścią `chmura odrzuciła uwierzytelnienie: <blad>`. Token pochodzi z pliku `DANACO_VM_CLOUD_<ŚRODOWISKO>_TOKEN_FILE`, a gdy ta zmienna jest pusta, z `DANACO_VM_CLOUD_TOKEN_FILE`; treść tokenu nie trafia do środowiska procesów, dziennika, notatek postępu, rozliczenia ani wyniku, a ciąg tokenu powtórzony przez chmurę jest zastępowany przez `[MASKED: token]`. Połączenie `tls` poprzedza prośba do kontroli uprawnień (`sideEffects: network`, cel `tls://host:port`); odmowa daje kod niedostępności.

### Protokół

Każde żądanie otwiera nowe połączenie: jeden wiersz JSON nagłówka (najwyżej `HEADER_MAX_BYTES`), a gdy nagłówek ma pole `rozmiar`, zaraz po nim tyle bajtów archiwum tar.gz (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/archive.ts`). Odpowiedź to wiersze JSON z polem `typ`: `wyjscie` (porcja wyjścia polecenia, przekazywana wierszami do `output`), `postep` (komunikat kolejki i rozruchu do `progress`, notatka zadania), `dane` (po nim `rozmiar` bajtów: archiwum wyników albo PNG) i na końcu `koniec` (`ok`, `wynik`, `blad`). Wiersz odpowiedzi dłuższy niż `FRAME_MAX_BYTES` jest błędem.

| Operacja żądania | Nagłówek (oprócz `strefa`, `zadanie`) | Wynik backendu |
|---|---|---|
| `pools` | `{op: "strefy"}` (bez `strefa`) | JSON stref z zajętością |
| `status` | `{op: "stan"}` | JSON stanu strefy; studio bez profilu: strefa jedynej sesji zadania albo stan zbiorczy stref studia (`gniazda` zsumowane, `sesje`, `kolejka`, `rendery` z polem `strefa`) |
| `start` | `{op: "start", tryb: "praca", czekaj_s, profil, projekt}` | JSON startu; Android `profil` `telefon`/`tablet`, studio profil maszyn Danaco |
| `stop` | `{op: "koniec", wymus: false, gniazdo: 0}` | JSON zakończenia |
| `exec` | `{op: "polecenie", polecenie, czas_s, pulpit}` | tekst wyjścia, kod `wynik.kod`; `przerwanie: "przekroczony czas"` daje `timedOut` i `DANACO_TOOLS_VM_TIMEOUT_CODE`; z `pulpit` także JSON wyniku |
| `upload` | `{op: "przeslij", zastap, rozmiar}` i archiwum katalogu | JSON wysyłki; pominięte dowiązania w `stderr` |
| `download` | `{op: "pobierz", sciezki}` | archiwum z ramki `dane` rozpakowane do `targetDir` z zastąpieniem zwykłych plików |
| `screenshot` | `{op: "ekran"}` | PNG z ramki `dane` w `targetFile` |
| `pointer` | `{op: "sterowanie", akcje}`: `ruch`, `klik`, `prawy`, `pisz`, `wklej`, `klawisz`, `czekaj` | JSON |
| `touch` | `{op: "sterowanie", akcje}`: `klik`, `przesun {od, do, ms: SWIPE_MS}`, `pisz`, `klawisz` | JSON |
| `install`, `launch`, `ui` | `{op: "instaluj", plik}`, `{op: "uruchom", pakiet, aktywnosc}`, `{op: "ui"}` | JSON |
| `logcat` | `{op: "dziennik", pakiet, linie (LOGCAT_LINES), filtr}` | tekst `dziennik`, po nim `--- bufor awarii ---` i `awarie` |
| `sheet` | `{op: "arkusz", tylko_stan, czekaj_s, profil, plik}`; `czekaj_s` z `SHEET_FILE_WAIT_S` (z `plik`), `SHEET_STATE_WAIT_S` (sam stan) albo `SHEET_WAIT_S` | JSON pól `arkusz_id`, `czas`, `profil`, `zrodlo`, `ocena`, `plik`, `uzupelnienie`, `pliki_dodatkowe`; PNG w `targetFile` (katalog: `studio-arkusz-<arkusz_id>.png`) |
| `render` zlecenie | `{op: "renderuj", sciezka, ustawienia}` (`probki`, `rozdzielczosc`, `klatki`, `format`, `jakosc`, `fps`, `crf`) | JSON z `katalog_wynikow: null` i `dostarczenie` (`projekt albo pobranie` dla projektu na hoście, `pobranie` dla archiwum) |
| `render` wykaz, anulowanie | `{op: "render-lista", wszystkie}`, `{op: "render-anuluj", render}` w każdej strefie studia | lista renderów z polem `strefa` (katalogi ponad `RENDER_FRAMES_LISTED` klatek jako `katalogi_klatek`), odpowiedź pierwszej strefy, która anulowała |
| `render` odbiór | `{op: "render-pobierz", render}` w kolejnych strefach studia | archiwum rozpakowane do `<targetDir>/render-<id>` |
| `preview`, `profile` | `{op: "podglad"}`, `{op: "zmien-profil", profil}` (strefa profilu docelowego) | JSON |

Strefę studia (`design-studio-<rodzaj>`) wyznacza profil: backend pyta chmurę operacją `strefy`, której opis każdej strefy podaje listę `profile`, i pamięta przypisanie profili do stref przez `POOLS_CACHE_S`; konfiguracji usługi nie czyta. Bez profilu operacja trafia do jedynej strefy studia z sesją zadania. Start sandboxa przekazuje katalog projektu ścieżką hosta (`projekt`), gdy chmura widzi system plików hosta (gniazdo uniksowe), a punktowi zdalnemu (`tls`, `tcp`) wysyła archiwum katalogu z polami `projekt` (nazwa katalogu), `projekt_archiwum: true` i `rozmiar`; to rozszerzenie protokołu dla bramy chmury, która rozpakowuje archiwum przed startem i podaje sandboxowi jako `/projekt`. Wybór zmienia `PROJECT_TRANSFER` (`auto`, `path`, `archive`).

### Limity, ponowienia i kody wyjścia

- Limit czasu całej operacji to `timeoutS` żądania (ustawienia `DANACO_TOOLS_VM_*_TIMEOUT_S`), liczony zegarem rdzenia; po nim połączenie jest zrywane, wynik ma `timedOut: true`, kod `DANACO_TOOLS_VM_TIMEOUT_CODE` i dotychczasowe wyjście polecenia.
- Nawiązanie połączenia (z uwierzytelnieniem) ma limit `CONNECT_TIMEOUT_S` i `AUTH_TIMEOUT_S`. Operacje tylko do odczytu (`pools`, `status`, `download`, `screenshot`, `ui`, `logcat`, `sheet`, `preview`, wykaz i odbiór renderu) ponawiają wyłącznie nieudane nawiązanie połączenia, najwyżej `CONNECT_RETRIES` razy co `CONNECT_RETRY_DELAY_MS`; żądanie raz wysłane nie jest powtarzane.
- Wysyłka katalogu ponad `UPLOAD_MAX_MB`, projekt ponad `PROJECT_MAX_MB`, pobranie ponad `DOWNLOAD_MAX_MB`, wynik renderu ponad `RENDER_DOWNLOAD_MAX_MB`, obraz ponad `IMAGE_MAX_MB` i archiwum ponad `ARCHIVE_MAX_FILES` plików przerywają operację błędem; wyjście polecenia zachowuje ogon `DANACO_TOOLS_VM_CAPTURE_CHARS` znaków.
- Kody: brak połączenia, odmowa uwierzytelnienia, zły punkt połączenia i brak tokenu — `DANACO_TOOLS_VM_UNAVAILABLE_CODE`; odmowa chmury (`koniec` z `ok: false`), błąd archiwum, limit i błąd protokołu — `FAILURE_CODE` z treścią w `stderr`; polecenie — kod polecenia.

### Rozliczenie

Każde wywołanie backendu, które nawiązało łącze, dopisuje wiersz JSONL do `$DANACO_SESSION/native/vm/<BILLING_FILE>`: `czas`, `forma`, `srodowisko`, `polaczenie`, `operacja`, `zadanie`, `strefy`, `operacje_protokolu`, `kod`, `przekroczono_czas`, `czas_ms`, `wyslano_bajtow`, `odebrano_bajtow` oraz `rozliczenie` (lista pól `wynik.rozliczenie`, gdy chmura je podaje). Wiersz nie zawiera tokenu, treści poleceń ani danych.

### Ustawienia jednej chmury

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_CLOUD_LINUX_ENDPOINT`, `DANACO_VM_CLOUD_WINDOWS_ENDPOINT`, `DANACO_VM_CLOUD_ANDROID_ENDPOINT`, `DANACO_VM_CLOUD_DESIGN_STUDIO_ENDPOINT` | unix:///run/danaco-vm-broker/api.sock | punkt połączenia chmury środowiska: `unix:///ścieżka.sock`, `tls://host:port` albo `tcp://127.0.0.1:port` |
| `DANACO_VM_CLOUD_LINUX_TOKEN_FILE`, `DANACO_VM_CLOUD_WINDOWS_TOKEN_FILE`, `DANACO_VM_CLOUD_ANDROID_TOKEN_FILE`, `DANACO_VM_CLOUD_DESIGN_STUDIO_TOKEN_FILE` | puste | plik tokenu chmury środowiska; puste oznacza `DANACO_VM_CLOUD_TOKEN_FILE` |
| `DANACO_VM_CLOUD_LINUX_TLS_CA_FILE`, `DANACO_VM_CLOUD_WINDOWS_TLS_CA_FILE`, `DANACO_VM_CLOUD_ANDROID_TLS_CA_FILE`, `DANACO_VM_CLOUD_DESIGN_STUDIO_TLS_CA_FILE` | puste | plik PEM zaufanych CA dla `tls`; puste oznacza `DANACO_VM_CLOUD_TLS_CA_FILE` |
| `DANACO_VM_CLOUD_LINUX_TLS_SERVER_NAME`, `DANACO_VM_CLOUD_WINDOWS_TLS_SERVER_NAME`, `DANACO_VM_CLOUD_ANDROID_TLS_SERVER_NAME`, `DANACO_VM_CLOUD_DESIGN_STUDIO_TLS_SERVER_NAME` | puste | nazwa SNI i weryfikacji certyfikatu; puste oznacza host z adresu |

### Ustawienia wspólne czterech chmur

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_CLOUD_TOKEN_FILE` | puste | plik tokenu dla `tls` i `tcp` (treść bez końcowych białych znaków); wymagany, gdy środowisko nie ma własnego |
| `DANACO_VM_CLOUD_TLS_CA_FILE` | puste | plik PEM zaufanych CA; puste oznacza CA systemu |
| `DANACO_VM_CLOUD_CLIENT_NAME` | danaco-code | pole `klient` wiersza uwierzytelnienia |
| `DANACO_VM_CLOUD_CLIENT_VERSION` | 1.1.0 | pole `wersja` wiersza uwierzytelnienia |
| `DANACO_VM_CLOUD_CONNECT_TIMEOUT_S` | 15 | limit nawiązania połączenia (z uzgodnieniem TLS) w sekundach |
| `DANACO_VM_CLOUD_AUTH_TIMEOUT_S` | 15 | limit odpowiedzi na wiersz uwierzytelnienia w sekundach |
| `DANACO_VM_CLOUD_CONNECT_RETRIES` | 2 | liczba ponowień nieudanego nawiązania połączenia dla operacji tylko do odczytu |
| `DANACO_VM_CLOUD_CONNECT_RETRY_DELAY_MS` | 1000 | odstęp ponowień w milisekundach |
| `DANACO_VM_CLOUD_HEADER_MAX_BYTES` | 1048576 | największy wiersz nagłówka żądania wysyłany przez Code CLI; wartość domyślna jest równa limitowi strumienia usługi maszyn Danaco (1 MiB) |
| `DANACO_VM_CLOUD_FRAME_MAX_BYTES` | 16777216 | największy wiersz ramki odpowiedzi |
| `DANACO_VM_CLOUD_UPLOAD_MAX_MB` | 2048 | największa wysyłka katalogu |
| `DANACO_VM_CLOUD_PROJECT_MAX_MB` | 2048 | największe archiwum projektu sandboxa dla punktu zdalnego |
| `DANACO_VM_CLOUD_DOWNLOAD_MAX_MB` | 4096 | największe archiwum pobrania |
| `DANACO_VM_CLOUD_RENDER_DOWNLOAD_MAX_MB` | 32768 | największy wynik renderu |
| `DANACO_VM_CLOUD_IMAGE_MAX_MB` | 64 | największy obraz ekranu albo arkusza |
| `DANACO_VM_CLOUD_ARCHIVE_MAX_FILES` | 200000 | najwięcej plików archiwum w obie strony |
| `DANACO_VM_CLOUD_LOGCAT_LINES` | 500 | liczba wierszy dziennika Androida bez pola `lines` |
| `DANACO_VM_CLOUD_SWIPE_MS` | 300 | czas gestu przesunięcia w milisekundach |
| `DANACO_VM_CLOUD_SHEET_WAIT_S` | 30 | czas, przez który chmura czeka na trwające generowanie arkusza z obrazem, w sekundach |
| `DANACO_VM_CLOUD_SHEET_FILE_WAIT_S` | 90 | czas, przez który chmura czeka na arkusz pliku z pola `file`, w sekundach |
| `DANACO_VM_CLOUD_SHEET_STATE_WAIT_S` | 0 | czas, przez który chmura czeka na arkusz przy odczycie samego stanu, w sekundach |
| `DANACO_VM_CLOUD_RENDER_FRAMES_LISTED` | 3 | najwięcej plików katalogu wymienianych w wykazie renderów; większy katalog jest liczony |
| `DANACO_VM_CLOUD_POOLS_CACHE_S` | 300 | czas pamiętania przypisania profili studia do stref |
| `DANACO_VM_CLOUD_PROJECT_TRANSFER` | auto | projekt sandboxa: `auto` (ścieżka dla `unix`, archiwum dla `tls` i `tcp`), `path` albo `archive` |
| `DANACO_VM_CLOUD_FAILURE_CODE` | 1 | kod wyjścia odmowy chmury i błędu strony klienta |
| `DANACO_VM_CLOUD_BILLING_FILE` | cloud-billing.jsonl | plik rozliczenia JSONL w `$DANACO_SESSION/native/vm/` |

## Dokumentacja środowisk

Osiem dokumentów trybów (cztery środowiska × dwie formy) w katalogu `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/guides/`: `linux-local.md`, `linux-cloud.md`, `windows-local.md`, `windows-cloud.md`, `android-local.md`, `android-cloud.md`, `design-studio-local.md`, `design-studio-cloud.md`. Skrypt `scripts/tools-import.ts` Code CLI kopiuje je razem z kodem programu do `/danaco-nexus/danaco-projects/danaco-code/src/tools/native/vm/guides/`, więc dokumentacja jest wbudowana w Code CLI; katalog zmienia `DANACO_TOOLS_VM_GUIDES_DIR`.

Każdy dokument jest samowystarczalny i ma rozdziały standardu dokumentacji technicznej: 1. Przeznaczenie (definicje, formy pracy i wybór formy, rejestr sesji i nakładanie się form, narzędzia środowiska), 2. Parametry (pola wywołania, zmienne wspólne `DANACO_TOOLS_VM_*`, katalog wzorców, zmienne formy z wartościami domyślnymi z kodu), 3. Zachowanie (forma lokalna: zdolność hosta, rdzeń, stos środowiska z obrazami, wzorcem, portami, katalogiem stanu, wymaganiami i zasobami; forma chmury: adres połączenia, transporty, uwierzytelnienie, ramki protokołu, pole `projekt_archiwum`, limity, ponowienia, rozliczenie, operacje środowiska), 4. Pliki i formaty, 5. Polecenia, 6. Kryteria odbioru.

| Wywołanie | Plik w katalogu sesji | Treść |
|---|---|---|
| `Vm<Pula>Info` z `form: "local"` albo `"cloud"` | `$DANACO_SESSION/native/vm/guides/<środowisko>-<forma>.md` | dokument jednego trybu |
| `Vm<Pula>Info` bez `form` | `$DANACO_SESSION/native/vm/guides/<środowisko>.md` | dokumenty obu form (najpierw `local`) |
| `Vm<Pula>Info` z `section` | — | sekcja skilla maszyny, a gdy skill jej nie ma albo katalog wzorców jest nieczytelny, rozdział dokumentacji formy wywołania (bez `form`: obu form) o pasującym nagłówku |

Brak pliku dokumentacji daje `ERR guide_unavailable` z jego ścieżką. Nieczytelny katalog wzorców (host bez katalogu Danaco) nie blokuje Info: wynik ma wiersz `katalog wzorców niedostępny: <powód>`, dokumentację środowiska i stan form, a odczyt dokumentacji spełnia wymóg odczytu skilla (`include_skill` różne od `false`); `VmCatalog` podaje wtedy wiersz `katalog wzorców niedostępny: …` i wykaz wbudowany czterech środowisk (system, skill, stan obu form, z `occupancy=true` zajętość), a z `pool` zapisuje dokumentację środowiska obu form i uznaje ją za odczyt skilla, jak Info; `section` zwraca wtedy rozdział dokumentacji. Nieudana kopia katalogu albo odmowa zgody na sieć zapisuje w katalogu kopii znacznik porażki `.synced-vm-failed` z powodem: do upływu `DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S` kolejne wywołania nie proszą o zgodę i nie kopiują, a powód trafia do wiersza `katalog wzorców niedostępny`. Skill każdego z 43 narzędzi (`/danaco-nexus/danaco-projects/danaco-code-mcp/native/plugins/vm/tools/<Narzędzie>/SKILL.md`) ma sekcję „Formy pracy” z podsekcjami „Forma lokalna (`local`)” i „Forma chmury (`cloud`)” oraz przykłady wywołań obu form. Kompletność obu warstw (43 narzędzia × 2 formy, 4 środowiska × 2 formy, zmienne z wartościami domyślnymi z kodu) sprawdza `tests/documentation.test.ts`.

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

## Klient VNC formy lokalnej

Klient VNC wykonuje dla stosów formy lokalnej operacje `screenshot` i `pointer` (narzędzia `Vm<Pula>Screenshot` i `Vm<Pula>Input` pul `windows` i `design-studio`) na ekranie VNC kontenera-maszyny, bez programów `vncdo`, `xdotool` i `import` hosta. Łączy się z portem VNC na hoście Code CLI (TCP `host:port`), działa w procesie Code CLI i nie uruchamia procesów.

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/vnc.ts` | `vncScreenshot(target)`, `vncInput(target, actions)`, `actionsProblem(actions, settings)` (kontrola serii bez połączenia), ustawienia `VNC` i `readVncSettings(env)`, typy `VncTarget`, `VncCapture`, `VncReplay`, `VncSettings` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/rfb.ts` | protokół RFB: połączenie `Bun.connect`, granica czasu i przerwania, uzgodnienie, komunikaty klienta, odczyt aktualizacji ekranu |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/cipher.ts` | DES (FIPS 46-3) i odpowiedź `vncAuthResponse` na wyzwanie VNC Authentication |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/keysyms.ts` | keysymy znaków i nazw klawiszy, kombinacje klawiszy |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/png.ts` | `encodePng`: PNG 8-bitowy RGBA (IHDR, IDAT przez `node:zlib`, CRC32) |

Stosy `windows` (`local/windows.ts`, port `DANACO_VM_LOCAL_WINDOWS_VNC_PORT`, limit `DANACO_VM_LOCAL_WINDOWS_VNC_TIMEOUT_S`, hasło sesji z pliku `DANACO_VM_LOCAL_WINDOWS_VNC_SECRET_FILE` katalogu dysku sesji) i `design-studio` (`local/studio.ts`, port x11vnc sandboxa, hasło sesji, limit równy czasowi pozostałemu operacji) wołają klienta z adresem `DANACO_VM_LOCAL_BIND_ADDRESS`, zegarem wykonawcy, sygnałem przerwania operacji stosu i ustawieniami `readVncSettings(context.env)`. Powód błędu klienta trafia do `stderr` wyniku bez zmian, a przerwana seria dostaje dopisek `(wykonano N z M akcji)`. Stos `windows` sprawdza serię funkcją `actionsProblem` przed przygotowaniem schowka pulpitu dla `paste`.

Wywołanie w stosie środowiska:

```ts
const target = { host: "127.0.0.1", port, password, timeoutMs: call.request.timeoutS * 1000, clock: call.context.clock, signal: call.context.signal, settings: readVncSettings(call.context.env) };
const capture = await vncScreenshot(target); // { ok: true, png, width, height } albo { ok: false, reason }
const replay = await vncInput(target, operation.actions); // { ok: true, done } albo { ok: false, done, reason }
```

Pole `settings` jest opcjonalne; bez niego obowiązują wartości domyślne z tabeli niżej. `timeoutMs` ogranicza całą operację (połączenie, uzgodnienie, akcje i pauzy); odlicza go `clock.setTimeout`, a `signal` przerywa połączenie natychmiast.

Przebieg połączenia:

1. Wersja: serwer 3.8 i nowszy dostaje odpowiedź `RFB 003.008`, serwer 3.7 odpowiedź `RFB 003.007`, pozostałe wersje 3.x odpowiedź `RFB 003.003`; wersja 2.x i powitanie spoza RFB kończą operację.
2. Zabezpieczenia: `None` (typ 1), gdy serwer je oferuje, w przeciwnym razie `VNC Authentication` (typ 2): hasło UTF-8 ucięte albo dopełnione zerami do 8 bajtów, z odwróconą kolejnością bitów w każdym bajcie, szyfruje DES dwa bloki 16-bajtowego wyzwania. Wynik zabezpieczeń jest czytany po uwierzytelnieniu VNC zawsze, a po `None` tylko w 3.8; powód odmowy podaje wyłącznie 3.8.
3. `ClientInit` z flagą współdzielenia (`SHARED`), `ServerInit` (rozmiar ekranu i nazwa), `SetPixelFormat` 32 bpp (głębia 24, little-endian, true colour, R<<16, G<<8, B) i `SetEncodings` Raw (0), CopyRect (1), DesktopSize (-223).
4. Zrzut: `FramebufferUpdateRequest` bez przyrostu na cały ekran, powtarzany, aż każdy piksel bieżącego rozmiaru przyjdzie od serwera; DesktopSize zmienia rozmiar i wymusza kolejne żądanie. Raw i CopyRect trafiają do bufora RGBA, który `encodePng` zapisuje jako PNG. Komunikaty `Bell`, `SetColourMapEntries` i `ServerCutText` są pomijane.
5. Wejście: zdarzenia wszystkich akcji powstają przed połączeniem; błędna akcja odrzuca całą serię bez wysyłania. Po ostatniej akcji klient wysyła żądanie 1x1 i czeka na aktualizację: serwer przetwarza komunikaty po kolei, więc odpowiedź potwierdza przyjęcie wszystkich zdarzeń.

| Akcja (`PointerAction`) | Zdarzenia RFB |
|---|---|
| `move {x, y}` | `PointerEvent` z maską 0 |
| `click {x, y, button}` | `PointerEvent` z maską 1 (przycisk 1, lewy) albo 4 (przycisk 3, prawy), potem z maską 0 w tym samym miejscu |
| `type {text}` | `KeyEvent` wciśnięcia i zwolnienia każdego znaku |
| `paste {text}` | jak `type`; `\n`, `\r\n` i `\r` to Return, `\t` to Tab |
| `key {key}` | człony kombinacji wciskane w podanej kolejności, zwalniane w odwrotnej (jak `keyPress` vncdotool) |
| `pause {seconds}` | przerwa odmierzana zegarem wykonawcy, bez zdarzeń |

Keysymy: znaki Latin-1 (U+0020–U+007E, U+00A0–U+00FF, w tym `ó` i `Ó`) mają keysym równy kodowi znaku; pozostałe znaki, w tym `ą ć ę ł ń ś ź ż` i ich wielkie odpowiedniki, mają keysym Unicode `0x01000000 + kod` (`ą` to `0x01000105`). Klawisz `key` to jeden człon albo kombinacja członów łączonych `-` (zapis vncdotool, `ctrl-alt-del`) albo `+` (zapis xdotool, `ctrl+s`), najwyżej `KEY_PARTS_MAX` członów. Człon to nazwa klawisza (wielkość liter bez znaczenia), `f1`–`f35`, `kp0`–`kp9` albo pojedynczy znak. Nazwy klawiszy: `enter`, `return`, `tab`, `esc`, `escape`, `bsp`, `backspace`, `del`, `delete`, `ins`, `insert`, `home`, `end`, `pgup`, `pageup`, `page_up`, `prior`, `pgdn`, `pagedown`, `page_down`, `next`, `left`, `up`, `right`, `down`, `space`, `menu`, `print`, `sysrq`, `pause`, `scrlk`, `scroll_lock`, `numlk`, `num_lock`, `caplk`, `caps_lock`, `kpenter`, `kp_enter`, `kp_add`, `kp_subtract`, `kp_multiply`, `kp_divide`, `kp_decimal`, `slash`, `bslash`, `backslash`, `minus`, `plus`, `equal`, `comma`, `period`, `semicolon`, `apostrophe`, `grave`, `bracketleft`, `bracketright`; modyfikatory `ctrl`, `control`, `lctrl`, `rctrl`, `control_l`, `control_r`, `shift`, `lshift`, `rshift`, `shift_l`, `shift_r`, `alt`, `lalt`, `ralt`, `alt_l`, `alt_r`, `altgr`, `meta`, `lmeta`, `rmeta`, `meta_l`, `meta_r`, `super`, `lsuper`, `rsuper`, `super_l`, `super_r`, `win`, `windows`, `cmd`, `hyper`, `lhyper`, `rhyper`.

Wynik nieudany niesie powód z tekstami brokera maszyn Danaco. Błąd połączenia albo protokołu zaczyna się od `zrzut ekranu nie powiódł się: ` (zrzut) albo `sterowanie nie powiodło się: ` (wejście), a `done` podaje liczbę akcji wysłanych przed pierwszym błędem; kolejne akcje nie są wysyłane.

| Powód | Przyczyna |
|---|---|
| `brak połączenia z <host>:<port> (<kod>)` | port zamknięty albo host nieosiągalny |
| `przekroczony czas (<czas>)`, `przerwane` | upływ `timeoutMs`, przerwanie sygnałem |
| `serwer zamknął połączenie`, `połączenie przerwane: …`, `błąd połączenia: …` | zerwane połączenie |
| `serwer nie przedstawił się protokołem RFB (…)`, `nieobsługiwana wersja RFB <x.y>` | powitanie spoza RFB 3.x |
| `serwer odrzucił połączenie: <powód serwera>` | serwer bez typów zabezpieczeń albo z odmową |
| `brak obsługiwanego zabezpieczenia (serwer: …; klient: 1 None, 2 VNC Authentication)` | serwer wymaga innego zabezpieczenia |
| `uwierzytelnienie VNC odrzucone: <powód serwera>`, `uwierzytelnienie VNC odrzucone (złe hasło)` | złe hasło (3.8 z powodem, 3.3 i 3.7 bez) |
| `serwer zgłosił pusty ekran …`, `ekran <w>x<h> przekracza limit <n> px boku` | rozmiar ekranu poza zakresem |
| `nieobsługiwane kodowanie prostokąta: <n>`, `nieobsługiwany komunikat serwera: <n>`, `prostokąt … poza ekranem …`, `źródło CopyRect … poza ekranem` | dane ekranu spoza uzgodnienia |
| `podaj od 1 do <MAX_ACTIONS> akcji`, `jedna akcja wklej na wywołanie` | liczba akcji, więcej niż jedno `paste` |
| `współrzędne podaje się jako [x, y] w pikselach ekranu`, `nieznany przycisk myszy: <n> (1 albo 3)` | współrzędna poza 0–`COORDINATE_MAX`, przycisk inny niż 1 i 3 |
| `pisz: tekst od 1 do <TYPE_MAX_CHARS> znaków, bez znaków sterujących` | `type` pusty, za długi albo ze znakiem sterującym |
| `wklej: tekst od 1 do <PASTE_MAX_CHARS> znaków`, `wklej: znak sterujący U+<kod> bez odpowiednika klawisza` | `paste` pusty, za długi albo ze znakiem sterującym innym niż koniec wiersza i tabulator |
| `niedozwolony klawisz: '<klawisz>' (np. enter, tab, esc, ctrl-a, alt-f4)` | nieznana nazwa, pusty człon albo więcej członów niż `KEY_PARTS_MAX` |
| `czekaj: od 0 do <PAUSE_MAX_S> sekund` | `pause` poza zakresem |

Ustawienia klienta VNC (`DANACO_VM_LOCAL_VNC_<NAZWA>`, odczyt `readVncSettings(context.env)`; wartość pusta albo nieczytelna daje wartość domyślną):

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `DANACO_VM_LOCAL_VNC_MAX_ACTIONS` | 100 | najwyższa liczba akcji jednej serii `vncInput` |
| `DANACO_VM_LOCAL_VNC_COORDINATE_MAX` | 8192 | najwyższa współrzędna akcji `move` i `click` (najwyżej 65535) |
| `DANACO_VM_LOCAL_VNC_TYPE_MAX_CHARS` | 500 | najdłuższy tekst akcji `type` w znakach |
| `DANACO_VM_LOCAL_VNC_PASTE_MAX_CHARS` | 20000 | najdłuższy tekst akcji `paste` w znakach |
| `DANACO_VM_LOCAL_VNC_PAUSE_MAX_S` | 30 | najdłuższa akcja `pause` w sekundach |
| `DANACO_VM_LOCAL_VNC_KEY_PARTS_MAX` | 4 | najwyższa liczba członów kombinacji klawiszy |
| `DANACO_VM_LOCAL_VNC_SCREEN_SIDE_MAX` | 8192 | najdłuższy bok ekranu serwera w pikselach (granica pamięci bufora ekranu) |
| `DANACO_VM_LOCAL_VNC_SERVER_TEXT_MAX_BYTES` | 200 | najdłuższy tekst serwera (powód odmowy, nazwa ekranu) przenoszony do wyniku w bajtach; nadwyżka jest pomijana |
| `DANACO_VM_LOCAL_VNC_SHARED` | włączona | flaga współdzielenia w `ClientInit`: włączona zostawia połączenia innych widzów (podgląd noVNC), wyłączona prosi serwer o ich rozłączenie |

Testy klienta: `tests/vnc.test.ts` z serwerem RFB zastępczym w procesie testu (`tests/vnc-server.ts`, `Bun.listen` na `127.0.0.1` i porcie przydzielonym przez system): RFB 3.3, 3.7 i 3.8, `None` i VNC Authentication, złe hasło, odmowa serwera, aktualizacja częściowa, CopyRect, DesktopSize, dekodowanie zapisanego PNG, bajty zdarzeń, keysymy polskich znaków, kombinacje klawiszy, pauza, limit czasu i przerwanie zegarem `ManualClock`, przerwanie serii na pierwszym błędzie, teksty błędów walidacji i ustawienia `DANACO_VM_LOCAL_VNC_*`.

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

Kompletność dokumentacji sprawdza `tests/documentation.test.ts` (osiem dokumentów trybów z rozdziałami 1–6, każda zmienna gałęzi z wartością domyślną z kodu, sekcja „Formy pracy” i przykłady obu form w skillach 43 narzędzi, limit części zasadniczej skilla i opisów krótkich), a zapis dokumentacji przez `Info`, rozdziały `section` i `DANACO_TOOLS_VM_GUIDES_DIR` — `tests/guides.test.ts`. Testy używają backendów zastępczych obu form (`tests/helpers.ts`, klasa `StubBackend` podłączana jako `vm_backends`) i nie uruchamiają maszyn, kontenerów ani połączeń sieciowych; `createVmHarness` ustawia adresy czterech chmur na nieistniejące gniazdo w `$TMPDIR`, więc wbudowany backend chmury nie sięga gniazda usługi maszyn. Wybór formy, rejestr sesji i ścieżkę formy niedostępnej sprawdza `tests/forms.test.ts`, składanie żądań wszystkich operacji czterech środowisk w obu formach oraz kontrolę pól i ścieżek przed backendem `tests/requests.test.ts`, archiwa `tests/archive.test.ts`, gałęzie konfiguracji, backendy wbudowane obu form i wymagania czterech stosów `tests/contract.test.ts`, klienta VNC `tests/vnc.test.ts` (wyłącznie z serwerem RFB zastępczym w procesie testu na `127.0.0.1`), a udaną kopię katalogu wzorców skrypt `tests/fixtures/rsync` (źródło pod korzeniem `DANACO_TEST_CATALOG_ROOT`). Formę chmury sprawdzają serwery zastępcze protokołu maszyn Danaco (`tests/cloud-server.ts`: `Bun.listen` na gnieździe uniksowym w `$TMPDIR`, TCP i TLS na 127.0.0.1 z uwierzytelnieniem): `tests/cloud-operations.test.ts` (nagłówki każdej operacji czterech środowisk, dane w obie strony, strefy studia), `tests/cloud-transport.test.ts` (zdolność, adresy, uwierzytelnienie, TLS z certyfikatem `openssl` w `$TMPDIR`, ponowienie, limit czasu, limity, rozliczenie, błędy protokołu) i `tests/cloud-tools.test.ts` (narzędzia z `form=cloud` i wyborem `auto`). Backend formy lokalnej testują `tests/local-core.test.ts`, `tests/local-linux.test.ts` i `tests/local-windows.test.ts` przez narzędzie testowe z prawdziwym kontekstem wykonawcy (`tests/local-helpers.ts`): programy zastępcze `tests/fixtures/docker` (także jako `podman`; kontenery jako pliki JSON pod `DANACO_TEST_VM_ROOT`), `ssh` (maszyna linux wykonuje polecenia w bash w katalogu maszyny zastępczej, maszyna windows odpowiada na skrypty PowerShell), `ssh-keygen` i `qemu-img` w katalogu tymczasowym na początku `PATH`, urządzenie KVM jako plik, obraz Debiana z serwera `Bun.serve` na 127.0.0.1 i klient VNC zastępczy; host bez wirtualizacji (pusty `PATH`, brak KVM) sprawdza powody i automatyczny wybór chmury. Stos android formy lokalnej sprawdzają `tests/android-local.test.ts` (narzędzia `VmAndroid*` z formy `local` przez stos: budowa obrazu, wzorzec AVD, sesja, polecenia z limitem czasu, przesył, instalacja APK i AAB, gesty, drzewo interfejsu, dziennik, kolejka, nieudany start) i `tests/android-parts.test.ts` (ustawienia, przepis obrazu, konfiguracja AVD, gesty, drzewo interfejsu); mock dockera stosu android `tests/fixtures/android-docker` jest kopiowany jako `docker` do katalogu w `$TMPDIR` na początku `PATH`, trzyma stan w pliku `DANACO_TEST_DOCKER_STATE` (wywołania w `<stan>.log`) i nie uruchamia kontenerów ani emulatora; `DANACO_TEST_DOCKER_MODE` (`crash`, `build-fail`) wywołuje awarię emulatora albo budowy. Stos design-studio sprawdza `tests/local-studio.test.ts` (narzędzia `VmDesignStudio*` z formy `local` przez prawdziwy backend `createLocalBackend` z klientem ekranu zastępczym: wykrycie środowiska kontenerów `docker info`, katalog stanu `DANACO_VM_LOCAL_STORAGE_DIR` w `$TMPDIR`, budowa obrazu, sesje i gniazda rodzajów, polecenia, przesył, ekran, podgląd, profil, arkusz, render oraz dwa konta z tą samą sesją i profilem na jednym środowisku kontenerów bez kolizji nazw, wykazów i zatrzymania); zastępcze środowisko kontenerów `tests/fixtures/studio-runtime` jest uruchamiane skryptem w `$TMPDIR` na początku `PATH` (stan w pliku `DANACO_TEST_RUNTIME_STATE`, wspólnym dla kont jednego środowiska), a program sesji `studio-sesja` sprawdza `python3` w `$TMPDIR`. `tests/local-linux.test.ts` sprawdza też dwa konta na jednym środowisku kontenerów (wspólne `DANACO_TEST_VM_ROOT`) oraz zwolnienie gniazda sesji utraconej przez stan i start.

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
- Kształty odpowiedzi (`strefy`, `stan`, `start`, `ui`, `instaluj`, `podglad`, akcje VNC) są zgodne z kodem usługi maszyn i z odpowiedziami `strefy` oraz `stan` działającej usługi; operacje na uruchomionej maszynie mają testy wyłącznie na serwerach zastępczych protokołu (forma chmury) i programach zastępczych środowiska kontenerów (forma lokalna).
- `region`, `scale` i `diff_since` obsługują PNG 8-bitowy bez przeplotu.
- Znaczniki przesyłów i zrzutów w `state.json` mają klucz `<pula>/<vm_session>[/<profil>]` bez formy: wywołanie z jawnym `form` innym niż forma z rejestru korzysta ze znaczników maszyny drugiej formy (`Upload` bez `replace=true` pomija pliki wysłane do tamtej maszyny).
- Usługa maszyn Danaco słucha wyłącznie na gnieździe uniksowym; punkty `tls://` i `tcp://` wymagają bramy chmury, która przyjmuje wiersz uwierzytelnienia i pole `projekt_archiwum`, a dalej przekazuje protokół bez zmian. Forma chmury nie nadaje kontu usługi uprawnień ACL do katalogu wyników renderu, więc wynik renderu odbiera się polem `fetch_id`, gdy usługa nie zapisała go w projekcie.
- Stosy `linux`, `windows` i `design-studio` formy lokalnej nie mają kolejki: start bez wolnego gniazda hosta kończy się błędem z wykazem zajmujących sesji; stos `android` czeka w kolejce plików najwyżej `DANACO_TOOLS_VM_START_QUEUE_S`. Pierwszy start środowiska buduje wzorzec na hoście (Debian 13: pobranie obrazu i cloud-init, zwykle kilka minut; Windows 11: instalacja dockur z sieci, do `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_TIMEOUT_S`; Android: obraz z Android SDK i wzorzec AVD; design-studio: obraz Debian 13 z programami profili), dlatego `START_QUEUE_S` i `START_TIMEOUT_S` muszą obejmować czas budowy.
- Testy formy lokalnej działają na programach zastępczych; prawdziwy przebieg na środowisku kontenerów hosta nie jest częścią testów automatycznych.
- Nazwa pakietu po `Install` pochodzi z odpowiedzi klienta (pole `pakiet`); gdy jej brak, `run=true` wymaga pola `package`.
