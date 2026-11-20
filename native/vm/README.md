# Maszyny wirtualne (`native/vm`)

Natywne narzędzia Danaco Code CLI do pracy na maszynach wirtualnych Danaco: Linux (Debian 13), Windows 11, Android 15 i sandbox projektowy. Program zastępuje serwer MCP `vm`; każde wywołanie działa w tle, a wynik (także gotowość maszyny po starcie) rdzeń doręcza sam. Żadne narzędzie nie ma parametru oczekiwania.

Katalog: `/danaco-nexus/danaco-projects/danaco-code-mcp/native/vm`. Eksport: `tools` z `index.ts` (43 narzędzia). Program importuje wyłącznie `native/core` i `native/safety`.

## Narzędzia

`VmCatalog` oraz `Vm<Pula><Operacja>` dla pul `Linux`, `Windows`, `Android`, `DesignStudio`.

| Operacja | Pule | Parametry (poza `max_chars` i `vm_session`; `VmCatalog` i `Info` nie mają `vm_session`) | Wynik |
|---|---|---|---|
| `VmCatalog` | — | `pool`, `pools`, `include_skill` (true), `section`, `occupancy` (false) | wiersz na pulę: system, liczba gniazd, znacznik odczytu skilla; z `occupancy=true` wolne gniazda i kolejka; z `pool` skrót opisu i ścieżka pliku z pełnym opisem i skillem |
| `Info` | wszystkie | `include_skill` (true), `section` | skrót opisu puli; skill w pliku sesji; odczyt zapisany w stanie sesji |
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
- **Pliki.** Stan (`state.json`), opisy pul (`pools/`), zrzuty (`screens/`), wykazy wysyłek (`uploads/`), drzewa interfejsu (`ui/`) leżą w `$DANACO_SESSION/native/vm/`.

## Ustawienia Operatora (`DANACO_TOOLS_VM_<NAZWA>`)

| Zmienna | Domyślnie | Znaczenie |
|---|---|---|
| `CLIENT` | `danaco-vm` | polecenie klienta maszyn |
| `CATALOG_DIR`, `CATALOG_MODE`, `NEXUS_HOST`, `NEXUS_CATALOG` | katalog nexusa | położenie `vms.json` i skilli; tryb `remote` odświeża kopię poleceniem `rsync` po zgodzie bramki uprawnień |
| `SKILL_GUARD` | włączona | wymóg odczytu skilla przed `Start` i `Exec` |
| `MAX_SESSIONS` | 4 | najwyższa liczba sesji maszyn jednej sesji Code CLI |
| `MAX_TTL_MIN` | 240 | górna granica `ttl_min` |
| `INPUT_PAUSE_MAX_S` | 1 | najdłuższa akcja `pause` |
| `START_QUEUE_S`, `START_TIMEOUT_S` | 21600, 300 | czas w kolejce i margines startu |
| `EXEC_TIMEOUT_DEFAULT_S`, `EXEC_TIMEOUT_MAX_S`, `CLIENT_MARGIN_S` | 1800, 7200, 60 | limity poleceń |
| `STATUS_TIMEOUT_S`, `STOP_TIMEOUT_S`, `TRANSFER_TIMEOUT_S`, `INSTALL_TIMEOUT_S`, `RUN_TIMEOUT_S`, `SHORT_TIMEOUT_S`, `TOUCH_TIMEOUT_S`, `RENDER_TIMEOUT_S`, `SHEET_TIMEOUT_S` | 60, 120, 1800, 900, 300, 120, 60, 600, 210 | limity czasu klienta w sekundach |
| `IMAGE_LIMIT_BYTES` | 3000000 | największy obraz dołączany przy `attach=true` |
| `UPLOAD_MAX_FILES`, `LISTING_MAX_FILES` | 20000, 5000 | limity liczby plików wysyłki i wykazu planu zatrzymania |
| `SESSION_CHARS`, `CAPTURE_CHARS`, `SYNC_INTERVAL_S`, `SYNC_TIMEOUT_S` | 8, 2000000, 600, 300 | długość domyślnej sesji, bufor wyjścia klienta, odświeżanie kopii katalogu |

Przydział maszyn profilu (`DANACO_ASSIGNMENT`, sekcja `vms`) ogranicza wykaz i narzędzia; pula spoza przydziału daje `ERR pool_not_assigned`.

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

Testy używają zaślepki klienta (`tests/helpers.ts`, klasa `StubClient` podłączana jako `vm_client`) i nie uruchamiają maszyn; klient procesowy sprawdza skrypt `tests/fixtures/danaco-vm`, a udane odświeżenie kopii katalogu skrypt `tests/fixtures/rsync`.

## Pomiar względem MCP

Pomiar `bun bench/run.ts` (mediana z 5 pomiarów, 2026-11-19, maszyny zatrzymane):

| Scenariusz | MCP | Natywnie przed poprawką | Natywnie po poprawce |
|---|---|---|---|
| `VmCatalog` (wykaz) | 2,6–4,7 ms, 2150 zn. | 130,5 ms, 844 zn. | 0,85 ms, 730 zn. |
| `VmCatalog` z zajętością (MCP: wykaz i cztery `Status`) | 346–360 ms, 5854 zn. | 127,2 ms, 845 zn. | 124,2 ms, 845 zn. (`occupancy=true`) |
| `VmLinuxInfo` | 2,4–2,5 ms, 10193 zn. | 0,49 ms, 875 zn. | 0,52 ms, 875 zn. |
| `VmLinuxStatus` | 78,6–81,7 ms, 617 zn. | 85,0 ms, 96 zn. | 68,8 ms, 96 zn. |

Czas `Status` i `VmCatalog` z zajętością wyznacza start procesu klienta `danaco-vm` (60–80 ms), jednakowy po obu stronach; skróci go dopiero klient podłączony jako usługa `vm_client`. Operacje wymagające uruchomionej maszyny nie były mierzone (gniazda są wspólne dla wszystkich sesji serwera).

## Ograniczenia

- Zadanie odroczone żyje w procesie Code CLI: po zakończeniu procesu termin przejmuje następny wykonawca tej samej sesji; do tego czasu sesję ogranicza limit bezczynności samej puli.
- Akcje `drag` i `scroll` istnieją tylko w puli Android; klient ekranu VNC przyjmuje wyłącznie `move`, `click`, `type`, `paste`, `key`, `pause` (sprawdzone w kodzie klienta `danaco-vm`).
- Plan `Stop` puli Android nie zawiera wykazu niepobranych plików: urządzenie nie ma jednego katalogu pracy.
- `since_start` w `Logcat` porównuje wiersze z czasem urządzenia odczytanym przy `Run`; gdy urządzenie go nie poda, z zegarem serwera.
- Kształty odpowiedzi klienta (`strefy`, `stan`, `start`, `ui`, `instaluj`, `podglad`, akcje VNC) są zgodne z kodem usługi maszyn i z odpowiedziami `strefy` oraz `stan` działającej usługi; operacje na uruchomionej maszynie mają testy wyłącznie na mocku klienta.
- `region`, `scale` i `diff_since` obsługują PNG 8-bitowy bez przeplotu.
- Nazwa pakietu po `Install` pochodzi z odpowiedzi klienta (pole `pakiet`); gdy jej brak, `run=true` wymaga pola `package`.
