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

Start tej samej maszyny (`vm_session`, w studiu także profil) w drugiej formie zastępuje wpis rejestru; zatrzymanie wywołane w formie innej niż wpis rejestru nie usuwa stanu sesji drugiej formy. W puli `design-studio` wywołanie bez `profile` trafia do formy sandboxów sesji; gdy sandboxy tej sesji działają w obu formach, narzędzie zwraca błąd `invalid_argument` z prośbą o pole `form` albo `profile` (`VmDesignStudioInfo` podaje wtedy formę domyślną).

W tej rewizji backendy obu form, stosy formy lokalnej i klient VNC zgłaszają niedostępność z tekstem `not built into this revision`; pełne wykonanie dostarczają kolejne rewizje gałęzi `danacotools-vm`.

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

Ustawienia środowiska kontenerów, zasobów i stosów formy lokalnej oraz punktów połączenia chmur (`DANACO_VM_CLOUD_*`) wprowadzają backendy tych form; w tej rewizji backendy zgłaszają niedostępność, więc nie czytają innych zmiennych.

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

Testy używają backendów zastępczych obu form (`tests/helpers.ts`, klasa `StubBackend` podłączana jako `vm_backends`) i nie uruchamiają maszyn, kontenerów ani połączeń sieciowych. Wybór formy, rejestr sesji i ścieżkę formy niedostępnej sprawdza `tests/forms.test.ts`, składanie żądań wszystkich operacji czterech środowisk w obu formach oraz kontrolę pól i ścieżek przed backendem `tests/requests.test.ts`, archiwa `tests/archive.test.ts`, szkielety backendów, stosów i klienta VNC `tests/contract.test.ts`, a udaną kopię katalogu wzorców skrypt `tests/fixtures/rsync` (źródło pod korzeniem `DANACO_TEST_CATALOG_ROOT`).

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
