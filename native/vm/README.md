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

Forma chmury jest wbudowana (sekcja „Forma chmury”), podobnie klient VNC formy lokalnej (sekcja „Klient VNC formy lokalnej”). W tej rewizji backend formy lokalnej i jej stosy zgłaszają niedostępność z tekstem `not built into this revision`; pełne wykonanie formy lokalnej dostarczają kolejne rewizje gałęzi `danacotools-vm`.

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

Ustawienia środowiska kontenerów, zasobów i stosów formy lokalnej wprowadza backend formy lokalnej; w tej rewizji zgłasza on niedostępność, więc nie czyta innych zmiennych. Ustawienia formy chmury opisuje sekcja „Forma chmury”.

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
| `DANACO_VM_CLOUD_HEADER_MAX_BYTES` | 65536 | największy wiersz nagłówka żądania (limit usługi maszyn Danaco) |
| `DANACO_VM_CLOUD_FRAME_MAX_BYTES` | 16777216 | największy wiersz ramki odpowiedzi |
| `DANACO_VM_CLOUD_UPLOAD_MAX_MB` | 2048 | największa wysyłka katalogu |
| `DANACO_VM_CLOUD_PROJECT_MAX_MB` | 2048 | największe archiwum projektu sandboxa dla punktu zdalnego |
| `DANACO_VM_CLOUD_DOWNLOAD_MAX_MB` | 4096 | największe archiwum pobrania |
| `DANACO_VM_CLOUD_RENDER_DOWNLOAD_MAX_MB` | 32768 | największy wynik renderu |
| `DANACO_VM_CLOUD_IMAGE_MAX_MB` | 64 | największy obraz ekranu albo arkusza |
| `DANACO_VM_CLOUD_ARCHIVE_MAX_FILES` | 200000 | najwięcej plików archiwum w obie strony |
| `DANACO_VM_CLOUD_LOGCAT_LINES` | 500 | liczba wierszy dziennika Androida bez pola `lines` |
| `DANACO_VM_CLOUD_SWIPE_MS` | 300 | czas gestu przesunięcia w milisekundach |
| `DANACO_VM_CLOUD_SHEET_WAIT_S`, `DANACO_VM_CLOUD_SHEET_FILE_WAIT_S`, `DANACO_VM_CLOUD_SHEET_STATE_WAIT_S` | 30, 90, 0 | czas, przez który chmura czeka na trwające generowanie arkusza: z obrazem, z polem `file`, sam stan |
| `DANACO_VM_CLOUD_RENDER_FRAMES_LISTED` | 3 | najwięcej plików katalogu wymienianych w wykazie renderów; większy katalog jest liczony |
| `DANACO_VM_CLOUD_POOLS_CACHE_S` | 300 | czas pamiętania przypisania profili studia do stref |
| `DANACO_VM_CLOUD_PROJECT_TRANSFER` | auto | projekt sandboxa: `auto` (ścieżka dla `unix`, archiwum dla `tls` i `tcp`), `path` albo `archive` |
| `DANACO_VM_CLOUD_FAILURE_CODE` | 1 | kod wyjścia odmowy chmury i błędu strony klienta |
| `DANACO_VM_CLOUD_BILLING_FILE` | cloud-billing.jsonl | plik rozliczenia JSONL w `$DANACO_SESSION/native/vm/` |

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

## Klient VNC formy lokalnej

Klient VNC wykonuje dla stosów formy lokalnej operacje `screenshot` i `pointer` (narzędzia `Vm<Pula>Screenshot` i `Vm<Pula>Input` pul `windows` i `design-studio`) na ekranie VNC kontenera-maszyny, bez programów `vncdo`, `xdotool` i `import` hosta. Łączy się z portem VNC na hoście Code CLI (TCP `host:port`), działa w procesie Code CLI i nie uruchamia procesów.

| Plik | Zawartość |
|---|---|
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/vnc.ts` | `vncScreenshot(target)`, `vncInput(target, actions)`, ustawienia `VNC` i `readVncSettings(env)`, typy `VncTarget`, `VncCapture`, `VncReplay`, `VncSettings` |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/rfb.ts` | protokół RFB: połączenie `Bun.connect`, granica czasu i przerwania, uzgodnienie, komunikaty klienta, odczyt aktualizacji ekranu |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/cipher.ts` | DES (FIPS 46-3) i odpowiedź `vncAuthResponse` na wyzwanie VNC Authentication |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/local/keysyms.ts` | keysymy znaków i nazw klawiszy, kombinacje klawiszy |
| `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm/png.ts` | `encodePng`: PNG 8-bitowy RGBA (IHDR, IDAT przez `node:zlib`, CRC32) |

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

Testy używają backendów zastępczych obu form (`tests/helpers.ts`, klasa `StubBackend` podłączana jako `vm_backends`) i nie uruchamiają maszyn, kontenerów ani połączeń sieciowych; `createVmHarness` ustawia adresy czterech chmur na nieistniejące gniazdo w `$TMPDIR`, więc wbudowany backend chmury nie sięga gniazda usługi maszyn. Wybór formy, rejestr sesji i ścieżkę formy niedostępnej sprawdza `tests/forms.test.ts`, składanie żądań wszystkich operacji czterech środowisk w obu formach oraz kontrolę pól i ścieżek przed backendem `tests/requests.test.ts`, archiwa `tests/archive.test.ts`, szkielety backendu lokalnego i stosów `tests/contract.test.ts`, klienta VNC `tests/vnc.test.ts` (wyłącznie z serwerem RFB zastępczym w procesie testu na `127.0.0.1`), a udaną kopię katalogu wzorców skrypt `tests/fixtures/rsync` (źródło pod korzeniem `DANACO_TEST_CATALOG_ROOT`). Formę chmury sprawdzają serwery zastępcze protokołu maszyn Danaco (`tests/cloud-server.ts`: `Bun.listen` na gnieździe uniksowym w `$TMPDIR`, TCP i TLS na 127.0.0.1 z uwierzytelnieniem): `tests/cloud-operations.test.ts` (nagłówki każdej operacji czterech środowisk, dane w obie strony, strefy studia), `tests/cloud-transport.test.ts` (zdolność, adresy, uwierzytelnienie, TLS z certyfikatem `openssl` w `$TMPDIR`, ponowienie, limit czasu, limity, rozliczenie, błędy protokołu) i `tests/cloud-tools.test.ts` (narzędzia z `form=cloud` i wyborem `auto`).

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
- Usługa maszyn Danaco słucha wyłącznie na gnieździe uniksowym; punkty `tls://` i `tcp://` wymagają bramy chmury, która przyjmuje wiersz uwierzytelnienia i pole `projekt_archiwum`, a dalej przekazuje protokół bez zmian. Forma chmury nie nadaje kontu usługi uprawnień ACL do katalogu wyników renderu, więc wynik renderu odbiera się polem `fetch_id`, gdy usługa nie zapisała go w projekcie.
- Nazwa pakietu po `Install` pochodzi z odpowiedzi klienta (pole `pakiet`); gdy jej brak, `run=true` wymaga pola `package`.
