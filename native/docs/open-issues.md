# Decyzje Operatora nadal otwarte w narzędziach natywnych

Plik wymienia wyłącznie decyzje Operatora dotyczące narzędzi natywnych (`/danaco-nexus/danaco-projects/danaco-code-mcp/native`), które czekają na rozstrzygnięcie. Każda pozycja ma numer karty z pliku `/danaco-nexus/danaco-cache/accounts/danaco-official/sessions/danaco-nexus-server/2026-11-19-936f9451/work/decyzje-operatora.md`; karta podaje kontekst, stan w kodzie, dowód, warianty i rekomendację. Stan sprawdzono w kodzie gałęzi głównej `5a703b5` (20.11.2026). Do czasu decyzji kod działa tak, jak opisuje kolumna „Stan w kodzie”.

Sprawy otwarte z innych przyczyn (wymagają Code CLI albo klienta okienkowego, ograniczenia pozostawione z opisem) podaje `/danaco-nexus/danaco-projects/danaco-code-mcp/native/docs/acceptance.md`, sekcje 7 i 9. Zgłoszenia agentów przebiegu budowy z polem stanu każdej pozycji (263 pozycje i sekcje `merge-extra`, `merge-fix`) zawiera wersja tego pliku z rewizji `5a703b5`: `git show 5a703b5:native/docs/open-issues.md`.

## 1. Decyzje z odbioru narzędzi

Numer w nawiasie to numer decyzji w tabeli sekcji 8 pliku `acceptance.md`.

| Karta | Decyzja | Stan w kodzie | Rekomendacja karty |
|---|---|---|---|
| NT-04 (1) | Nazwy zastępujące człony zakazane: `work_id`, `session_name`, `vm_session`, `keep_work`, polecenie `sessions`, sekcja `work` | nazwy w kodzie, skillach i `native/docs/naming.md`; kontrola nazw przechodzi | A: zatwierdzić nazwy |
| NT-05 (2) | Parametr `owner` narzędzi `TaskCreate`, `TaskList`, `TaskUpdate` (słowo zakazane w słowniku sesji) | parametr `owner` w schemacie, pole rekordu `assignee`, klucz widoku `owner` | A: jedna nazwa w parametrze, wyniku i rekordzie |
| NT-06 (3) | Złączenie 43 narzędzi `Vm<Pula><Operacja>` i 16 narzędzi `Programs<Kategoria>` w polecenia | narzędzia osobne, nazwy z MCP | B: złączyć narzędzia kategorii programów, narzędzia `Vm` zostawić |
| NT-07 (4) | `TestGate`: próg wagi podatności zależności i waga nieznana | próg `high` (`DANACO_TOOLS_VERIFY_VULNERABILITY_LEVEL`), waga nieznana liczona jako przekroczenie | A: zatwierdzić stan obecny |
| NT-08 (5) | `TestGate`: liczenie pokrycia ścieżek krytycznych łącznie czy dla każdego pliku | łącznie dla plików pasujących do wzorców | C |
| NT-09 (6) | `TestGate`: punkt odniesienia regresji pokrycia | najwyższe pokrycie wcześniejszych bramek sesji albo `baseline_file` | C, z wariantem A jako zapasem |
| NT-10 (7) | `CronCreate`: ponowna zgoda przed każdym uruchomieniem terminowym | domyślnie bez ponownej zgody; włącza ją `DANACO_TOOLS_CRON_CONSENT_EACH_RUN=1` | A: zatwierdzić stan obecny |
| NT-11 (8) | `Write`: wsad `files` (do 100 plików) bez podglądu | zapis jednokrokowy w transakcji | B: podgląd przy nadpisaniu istniejących plików |
| NT-12 (9) | Odstępstwa od MCP w wartościach domyślnych `Edit`, `Write`, `NotebookEdit` | `whitespace` `normalize`, `validate` `reject`, `view` `outline`, `NotebookEdit replace` bez czyszczenia wyjść | A: zatwierdzić |
| NT-13 (10) | `git rm --cached` w `Bash` bez alarmu | dozwolone bez alarmu | A: zatwierdzić |
| NT-14 (11) | `Edit`, `Write`, `NotebookEdit`: czekanie na diagnostykę serwera języka po zapisie (ok. 1,9 s) | diagnostyka w wyniku zapisu; czas ciszy serwera jest stałą w kodzie | D |
| NT-17 (14) | `GitCommit`: znalezisko sekretu bez możliwości potwierdzenia | domyślnie potwierdzenie przez `intended`; blokadę włącza `DANACO_TOOLS_GIT_REVIEW_STRICT=1`; rewizja przez `Bash` omija samokontrolę | C: tryb ścisły z listą ścieżek Operatora |
| NT-18 (15) | Próg długości maskowanej wartości w wyniku narzędzia (runda 2, ustalenie 15) | `DANACO_TOOLS_CORE_MASK_MIN_VALUE=8`, `DANACO_TOOLS_CORE_MASK_MIN_RESULT_VALUE=16` | C: próg zależny od rodzaju pliku |

## 2. Decyzje z przeglądu kodu i skilli

| Karta | Decyzja | Stan w kodzie | Rekomendacja karty |
|---|---|---|---|
| NT-02 | Fraza „punkt powrotu” w opisach `GitCheckpoint` i `GitStage` a termin „rollback” ze słownika | fraza w opisach narzędzi dla modelu, `native/git/README.md` i `native/docs/parity.md` | B |
| NT-03 | `ttl_min` w `Vm<Pula>Start`: granica schematu 1440 a limit Operatora 240 | wartość 241–1440 przechodzi schemat i jest odrzucana kodem `invalid_argument` | A |
| NT-20 | `GitCommit` nie tworzy rewizji z samego indeksu i nie dokańcza scalenia | `files` zatwierdza całą bieżącą treść plików (indeks częściowy z `GitStage` jest tracony); odmowa przy scaleniu w toku | A |
| NT-21 | `VmExec` z `output_filter` albo `output=errors`: plik pełnego wyniku zawiera wyjście po filtrze | dotyczy czterech narzędzi `Vm*Exec`; `Bash` zapisuje pełne wyjście osobno | A: pełne wyjście w pliku (W5.3) |
| NT-22 | Zrzut ekranu maszyny z własnym `path` nadpisuje istniejący plik bez alarmu | brak migawki, alarmu i cofnięcia przez `Undo` | A: alarm z `intended` i migawka |
| NT-23 | `MediaVoice`: nowy stan `failed` sesji głosowej | stan `failed` po błędzie, `stopped` po przerwaniu; brak odbiorcy stanów poza Code CLI | A: zatwierdzić zmianę kontraktu |
| NT-24 | Klucz kategorii programów własnych „danaco” i opisy rejestru katalogu ze słowem zakazanym | alias `danaco` → `Own` w `native/programs/browse.ts`; opisy pochodzą z rejestru katalogu | A: bez zmian w `native/` |

## 3. Maszyny wirtualne (program `vm`)

| Karta | Decyzja | Stan w kodzie | Rekomendacja karty |
|---|---|---|---|
| vm-1-form-conflict | Ta sama `vm_session` w drugiej formie | odmowa `form_conflict` przed wywołaniem backendu | A |
| vm-2-android-device-tools | Pusty domyślny `DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR` | forma lokalna Androida nie ma `curl` w urządzeniu | D z poprawką dokumentacji z wariantu A |
| vm-3-windows-vnc-password | VNC i noVNC maszyny Windows formy lokalnej bez hasła na 127.0.0.1 | połączenie VNC bez hasła | B, razem z próbą na żywo (vm-7-live-test) |
| vm-4-studio-base-image | Obraz bazowy studia `debian:13` bez przypięcia skrótem | znacznik obrazu z przepisu, nie z treści tagu | A |
| vm-5-catalog-client-hosts | Host bez katalogu wzorców | `Info` działa, `VmCatalog` kończy się `catalog_unavailable` | B |
| vm-6-cloud-gateway | Brama chmury Danaco dla `tls://` po stronie serwera | strona klienta gotowa, sprawdzona na mockach i lokalnym TLS | C teraz, B przy potrzebie klientów zdalnych |
| vm-7-live-test | Próba na żywo formy lokalnej i `VmWindowsExec` ze `stdin` | żadna maszyna formy lokalnej nie była uruchomiona naprawdę; testy używają programów zastępczych `docker`, `podman`, `ssh` i `qemu-img` | D od razu, A jako próba formy lokalnej |
| vm-8-nexus-form-default | Domyślna forma `auto` na nexusie wybiera formę lokalną | warunki formy lokalnej spełnione na nexusie | A przed wdrożeniem Code CLI na nexusie |
| VM-9 | Android i design-studio: zwalnianie gniazda sesji z martwym kontenerem | zwalnianie działa w linux i windows; w android i design-studio sesja pozostaje „startuje” do `Stop` albo `Start` | A: to samo zwalnianie w android i design-studio |
| VM-10 | Sesja utracona (linux, windows): katalog z warstwą dysku | katalog zostaje do `Stop` albo `Start` | A: zatwierdzić stan obecny |

## 4. Wyszukiwanie i kolejka promptów

| Karta | Decyzja | Stan w kodzie | Rekomendacja karty |
|---|---|---|---|
| D1 | Filtr domen `SearchWeb` i wyciąg `Fetch` według `prompt`: most Code CLI czy natywne `SearchWeb` i `Fetch` | filtr i wyciąg w moście Code CLI | B: filtr domen w natywnym `SearchWeb` |
| D1b | Jednoczesne `allowed_domains` i `blocked_domains` w `SearchWeb` | obie listy dopuszczone i stosowane | A: zatwierdzić |
| PQ-1 | `PromptQuery`: wstrzymanie następnego wydania, gdy wcześniejsza pozycja jeszcze czeka | po stronie Code CLI (`src/engine/native-link.ts`): tura kończy się z `final_report: false` | A |
| PQ-2 | `PromptQuery`: wydanie po zmianie kolejki przy bezczynnym modelu | wydanie w ramach ostatniej tury z raportem; tura, która już wydała pozycję, kończy sygnał powodem `turn_used` (`native/prompt-query/release.ts`) | A |

## 5. Decyzje bez karty

Pozycje zgłoszone przez niezależną kontrolę po scaleniu programów dodatkowych (sekcja `merge-fix` wersji pliku z rewizji `5a703b5`), dla których plik kart nie ma jeszcze karty.

| Sprawa | Stan w kodzie | Do rozstrzygnięcia |
|---|---|---|
| Terminal: zapis do korzenia przestrzeni roboczej tylko do odczytu przez program, który nie wymienia korzenia w poleceniu (skrypt obliczający ścieżkę, `cd` do katalogu o nieznanej wartości), oraz polecenia `touch` i `mkdir` poza zakresem zapisu korzenia | kontrola statyczna (`native/terminal/readonly.ts`) tego nie wykrywa | izolacja procesu na poziomie systemu (korzeń zamontowany tylko do odczytu), która zmienia środowisko poleceń, w tym programy z bitem setuid |
| `SessionCheckpoint`: domyślny wykaz wykluczeń działa po nazwie członu ścieżki i obejmuje pliki źródłowe w katalogach `build`, `dist` i `target` | stan poza punktem zgłaszany w wyniku | zmiana wykazu domyślnego albo reguły dopasowania, która zmienia rozmiar magazynu punktów |
