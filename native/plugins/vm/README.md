# Plugin vm — Maszyny wirtualne

Sesje odizolowanych maszyn wirtualnych Linux, Windows, Android i sandboxa projektowego: wykaz pul, opis i stan puli, start z czystego wzorca, polecenia, przesył plików, ekran i zatrzymanie w dwóch krokach. Użyj, gdy praca wymaga czystego systemu innego niż serwer, programu z oknem, urządzenia z Androidem albo narzędzi graficznych; sesja zajmuje gniazdo puli do zatrzymania i znika wraz z danymi.

| | |
|---|---|
| **Nazwa** | `vm` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Vm` |
| **Programy** | `vm` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| wybór maszyny do zadania, wykaz pul, zajętość wszystkich pul jednym wywołaniem | VmCatalog |
| czysty Debian 13 bez ekranu: budowa, instalacja i testy poleceniami bash | narzędzia VmLinux… |
| Windows 11: polecenia PowerShell i programy z oknem obsługiwane przez ekran | narzędzia VmWindows… |
| Android 15: instalacja, uruchomienie i test aplikacji na telefonie albo tablecie | narzędzia VmAndroid… |
| sandbox projektowy: grafika, strony, modele 3D, animacja i wideo z ekranem i renderem | narzędzia VmDesignStudio… |
| zasoby, limity, katalog pracy i skill maszyny; odczyt wymagany przed Start i Exec | Vm<Pula>Info |
| wolne gniazda, kolejka, stan własnej sesji i czas do samoczynnego zatrzymania | Vm<Pula>Status |
| uruchomienie sesji z czystego wzorca, opcjonalnie z wysyłką katalogu i limitem bezczynności | Vm<Pula>Start |
| polecenie albo seria poleceń w maszynie | Vm<Pula>Exec |
| wysłanie katalogu z serwera do katalogu pracy maszyny | Vm<Pula>Upload |
| pobranie wyników z maszyny na serwer | Vm<Pula>Get |
| obraz ekranu w pliku PNG i ocena zmiany ekranu | VmWindowsScreenshot, VmAndroidScreenshot, VmDesignStudioScreenshot |
| akcje myszy i klawiatury albo dotyku | VmWindowsInput, VmAndroidInput, VmDesignStudioInput |
| instalacja i uruchomienie aplikacji, elementy interfejsu i dziennik urządzenia | VmAndroidInstall, VmAndroidRun, VmAndroidUi, VmAndroidLogcat |
| arkusz kontrolny, render, podgląd i zmiana profilu sandboxa | VmDesignStudioSheet, VmDesignStudioRender, VmDesignStudioPreview, VmDesignStudioProfile |
| zakończenie sesji i zwolnienie gniazda, opcjonalnie z pobraniem plików | Vm<Pula>Stop |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik, także gotowość maszyny po starcie z kolejki, przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt, a stan, opisy pul, zrzuty i wykazy wysyłek w $DANACO_SESSION/native/vm/.
3. Kolejność pracy: VmCatalog albo Info (odczyt skilla maszyny), Start, Upload, Exec, Get, Stop; Start i Exec bez odczytu skilla zwracają skill_required.
4. Sesja startuje z czystego wzorca i po Stop znika wraz z danymi; wyniki trzeba pobrać przed zatrzymaniem.
5. Stop działa w dwóch krokach: wywołanie bez plan_id zwraca plan z wykazem niepobranych plików, wywołanie z plan_id zatrzymuje maszynę.
6. Get nie nadpisuje po cichu: plik o innej treści w katalogu docelowym wstrzymuje zapis alarmem, a nadpisanie z replace daje się cofnąć narzędziem Undo.
7. Polecenia czekające i pauzy dłuższe niż 1 s są odrzucane kodem waiting_command.
8. Parametr vm_session wskazuje sesję maszyny; domyślnie jest to 8 pierwszych znaków identyfikatora sesji Code CLI, a inna wartość oznacza osobną maszynę. Jedna sesja Code CLI ma naraz najwyżej 4 sesje maszyn.
9. Start z ttl_min ustawia samoczynne zatrzymanie po bezczynności; bez niego sesja zajmuje gniazdo do wywołania Stop.
10. Przydział maszyn profilu ogranicza wykaz i narzędzia; pula spoza przydziału zwraca pool_not_assigned.
11. Każde środowisko działa w dwóch formach: local (maszyna budowana z wzorca na hoście Code CLI z jego zasobów) i cloud (gotowa maszyna w chmurze maszyn wirtualnych). Pole form wybiera formę wywołania; bez niego obowiązuje forma, w której wystartowała sesja z tym samym vm_session, a potem DANACO_TOOLS_VM_FORM_DEFAULT (auto: local, gdy host obsłuży środowisko). Forma niedostępna zwraca powody i stan drugiej formy bez wykonania operacji; Info i VmCatalog podają stan obu form.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `VmAndroidExec` | `vm` | — | Wykonuje polecenie albo serię poleceń w powłoce urządzenia Android i zwraca wiersz stanu z kodem wyjścia i czasem oraz koniec wyjścia. Użyj do poleceń systemu urządzenia, takich jak pm, am, getprop czy dumpsys; aplikację instaluje VmAndroidInstall, uruchamia VmAndroidRun, a dziennik czyta VmAndroidLogcat. Wymaga wcześniejszego VmAndroidInfo. |
| `VmAndroidGet` | `vm` | — | Pobiera pliki z urządzenia Android do katalogu na serwerze i podaje każdy plik z rozmiarem i skrótem treści. Użyj przed zatrzymaniem sesji, aby zachować nagrania, zrzuty i raporty z testów; istniejący plik o innej treści wstrzymuje zapis alarmem do ponowienia z jawną zgodą na nadpisanie, które cofa Undo. |
| `VmAndroidInfo` | `vm` | — | Zwraca skrócony opis puli emulatora Android 15 (zasoby, limity, role, katalog pracy) i zapisuje pełny opis ze skillem maszyny w pliku sesji. Użyj raz na początku pracy z emulatorem, bo bez tego odczytu start sesji i polecenia w urządzeniu są odrzucane; bieżącą zajętość gniazd pokazuje VmAndroidStatus. |
| `VmAndroidInput` | `vm` | — | Wysyła do urządzenia Android serię gestów i klawiszy: dotknięcie, przesunięcie, przeciągnięcie, przewinięcie, wpisanie tekstu i klawisz, z opcjonalnym zrzutem ekranu po serii. Użyj do obsługi interfejsu aplikacji; współrzędne elementów podaje VmAndroidUi, a polecenia systemowe wykonuje VmAndroidExec. |
| `VmAndroidInstall` | `vm` | — | Instaluje w urządzeniu Android plik APK albo AAB wysłany wcześniej narzędziem VmAndroidUpload i może od razu uruchomić aplikację oraz dołączyć jej dziennik. Użyj po każdej budowie aplikacji; samo uruchomienie zainstalowanego pakietu wykonuje VmAndroidRun. |
| `VmAndroidLogcat` | `vm` | — | Zwraca dziennik urządzenia Android: domyślnie ostrzeżenia i błędy, z powtórzeniami zwiniętymi i śladami stosu skróconymi do ramek aplikacji. Użyj do diagnozy awarii i błędów aplikacji, także tylko od ostatniego uruchomienia; elementy ekranu podaje VmAndroidUi, a start aplikacji wykonuje VmAndroidRun. |
| `VmAndroidRun` | `vm` | — | Uruchamia zainstalowaną aplikację Android po nazwie pakietu i potwierdza start, a po nieudanym starcie dołącza wiersze błędów z dziennika pakietu. Użyj do ponownego uruchomienia aplikacji albo wskazanej aktywności; instalację wykonuje VmAndroidInstall, a pełniejszy dziennik zwraca VmAndroidLogcat. |
| `VmAndroidScreenshot` | `vm` | — | Zapisuje zrzut ekranu urządzenia Android do pliku PNG i zwraca ścieżkę, wymiary i skrót, a na żądanie procent i prostokąt zmian względem poprzedniego zrzutu. Użyj, aby sprawdzić wygląd aplikacji albo wykryć zmianę ekranu bez oglądania obrazu; elementy z tekstem i współrzędnymi podaje VmAndroidUi, a dotyk wykonuje VmAndroidInput. |
| `VmAndroidStart` | `vm` | — | Uruchamia sesję emulatora Android 15 (telefon albo tablet) z czystego wzorca i zajmuje gniazdo do zatrzymania; przy zajętych gniazdach stoi w kolejce, a gotowość przychodzi sama. Użyj przed instalacją i testem aplikacji; może od razu wysłać katalog z plikami i ustawić samoczynne zatrzymanie po bezczynności. Wymaga wcześniejszego VmAndroidInfo. |
| `VmAndroidStatus` | `vm` | — | Pokazuje stan puli emulatora Android w trzech wierszach: wolne gniazda, kolejka i własna sesja z czasem pracy oraz czasem do samoczynnego zatrzymania. Użyj, aby sprawdzić, czy sesja działa albo czy jest wolne gniazdo; niczego nie uruchamia, start wykonuje VmAndroidStart. |
| `VmAndroidStop` | `vm` | — | Kończy sesję emulatora Android w dwóch krokach: pierwsze wywołanie zwraca plan zatrzymania, drugie z identyfikatorem planu zatrzymuje urządzenie i może wcześniej pobrać wskazane pliki. Użyj po zakończeniu testów, aby zwolnić gniazdo; urządzenie i wszystkie jego dane znikają, więc wyniki pobierz wcześniej narzędziem VmAndroidGet albo w tym samym wywołaniu. |
| `VmAndroidUi` | `vm` | — | Zwraca elementy interfejsu widoczne na ekranie urządzenia Android, klikalne i z tekstem, w postaci tekst, identyfikator zasobu i współrzędne środka; pełne drzewo zapisuje w pliku sesji. Użyj przed VmAndroidInput, aby dotknąć właściwego miejsca bez zgadywania współrzędnych ze zrzutu, oraz do sprawdzenia, czy oczekiwany napis jest na ekranie. |
| `VmAndroidUpload` | `vm` | — | Wysyła katalog z serwera do katalogu wejściowego sesji emulatora Android; kolejne wysłania obejmują tylko pliki o zmienionej treści, a pliki chronione są pomijane. Użyj, aby dostarczyć pakiet aplikacji i dane testowe przed VmAndroidInstall; wyniki z urządzenia pobiera VmAndroidGet. |
| `VmCatalog` | `vm` | — | Zwraca wykaz pul maszyn wirtualnych z systemem, liczbą gniazd i opcjonalnie zajętością, a dla wskazanej puli jej zasoby, limity i skill maszyny. Użyj na początku pracy, aby wybrać maszynę albo porównać zajętość pul jednym wywołaniem; stan puli z własną sesją pokazują narzędzia Status, a operacje na maszynie narzędzia Vm z nazwą puli. |
| `VmDesignStudioExec` | `vm` | — | Wykonuje polecenie bash albo serię poleceń w katalogu pracy sandboxa projektowego i zwraca wiersz stanu z kodem wyjścia i czasem oraz koniec wyjścia. Użyj do budowy, konwersji i skryptów w sandboxie; pliki przesyłają VmDesignStudioUpload i VmDesignStudioGet, ekran obsługuje VmDesignStudioInput, a render finalny zleca VmDesignStudioRender. Wymaga wcześniejszego VmDesignStudioInfo. |
| `VmDesignStudioGet` | `vm` | — | Pobiera pliki z katalogu pracy sandboxa projektowego do katalogu na serwerze i podaje każdy plik z rozmiarem i skrótem treści. Użyj przed zatrzymaniem sandboxa, aby zachować wyniki pracy; istniejący plik o innej treści wstrzymuje zapis alarmem do ponowienia z jawną zgodą na nadpisanie, które cofa Undo, a wynik renderu finalnego odbiera VmDesignStudioRender. |
| `VmDesignStudioInfo` | `vm` | — | Zwraca skrócony opis pul sandboxa projektowego (profile, zasoby, limity, role, katalog pracy) i zapisuje pełny opis ze skillem maszyny w pliku sesji. Użyj raz na początku pracy nad grafiką, stroną, modelem 3D, animacją albo filmem, bo bez tego odczytu start sandboxa i polecenia w nim są odrzucane; bieżącą zajętość gniazd pokazuje VmDesignStudioStatus. |
| `VmDesignStudioInput` | `vm` | — | Wysyła do ekranu sandboxa projektowego serię akcji myszy i klawiatury: ruch wskaźnika, kliknięcie, wpisanie i wklejenie tekstu, klawisz, skrót klawiszowy i krótką pauzę, z opcjonalnym zrzutem ekranu po serii. Użyj do obsługi okna narzędzia głównego, gdy operacji nie da się wykonać poleceniem; polecenia w sandboxie wykonuje VmDesignStudioExec. |
| `VmDesignStudioPreview` | `vm` | — | Zwraca polecenie tunelu i adres podglądu ekranu sandboxa projektowego w przeglądarce. Użyj, gdy człowiek ma zobaczyć pracę w sandboxie na żywo; obraz dla agenta zapisuje VmDesignStudioScreenshot, a render finalny zleca VmDesignStudioRender. |
| `VmDesignStudioProfile` | `vm` | — | Zmienia narzędzie główne działającego sandboxa projektowego na inny profil tego samego rodzaju i potwierdza gotowość sesji; pliki w katalogu pracy zostają. Użyj, gdy projekt wymaga innego narzędzia bez utraty pracy; profil innego rodzaju albo inny projekt wymaga nowego VmDesignStudioStart. |
| `VmDesignStudioRender` | `vm` | — | Zleca render finalny pliku albo katalogu z katalogu pracy sandboxa projektowego poza gniazdem oraz wypisuje, anuluje i odbiera zlecone rendery. Użyj do wyniku końcowego sceny, animacji albo filmu, który ma powstać także po zatrzymaniu sandboxa; podgląd roboczy dają VmDesignStudioSheet i VmDesignStudioPreview. |
| `VmDesignStudioScreenshot` | `vm` | — | Zapisuje zrzut ekranu sandboxa projektowego do pliku PNG i zwraca ścieżkę, wymiary i skrót, a na żądanie procent i prostokąt zmian względem poprzedniego zrzutu. Użyj, aby zobaczyć okno narzędzia głównego albo wykryć zmianę ekranu po akcji; ocenę samego wyniku pracy daje arkusz z VmDesignStudioSheet. |
| `VmDesignStudioSheet` | `vm` | — | Zwraca bieżący arkusz podglądu pracy w sandboxie projektowym: identyfikator i ocenę maszynową, a na żądanie także plik PNG arkusza z porównaniem do wskazanego obrazu. Użyj po każdej zmianie w katalogu pracy i przed pobraniem wyników, aby ocenić efekt; surowy ekran z oknami zapisuje VmDesignStudioScreenshot. |
| `VmDesignStudioStart` | `vm` | — | Uruchamia sandbox projektowy z ekranem i narzędziem głównym wybranego profilu (grafika, strony, 3D, animacja, wideo) dla jednego katalogu projektu; przy zajętych gniazdach stoi w kolejce, a gotowość przychodzi sama. Użyj przed pracą wizualną nad projektem; gniazdo pozostaje zajęte do VmDesignStudioStop. Wymaga wcześniejszego VmDesignStudioInfo. |
| `VmDesignStudioStatus` | `vm` | — | Pokazuje stan puli sandboxa projektowego w trzech wierszach: wolne gniazda, kolejka i własna sesja z czasem pracy oraz czasem do samoczynnego zatrzymania. Użyj, aby sprawdzić, czy sandbox działa albo czy jest wolne gniazdo; niczego nie uruchamia, start wykonuje VmDesignStudioStart. |
| `VmDesignStudioStop` | `vm` | — | Kończy sesję sandboxa projektowego w dwóch krokach: pierwsze wywołanie zwraca plan z wykazem plików katalogu pracy jeszcze niepobranych, drugie z identyfikatorem planu zatrzymuje sandbox i może wcześniej pobrać wskazane pliki. Użyj po zakończeniu pracy, aby zwolnić gniazdo; ekran i katalog pracy znikają bezpowrotnie. |
| `VmDesignStudioUpload` | `vm` | — | Wysyła katalog z serwera do katalogu pracy sandboxa projektowego; kolejne wysłania obejmują tylko pliki o zmienionej treści, a pliki chronione są pomijane. Użyj, aby dostarczyć do sandboxa materiały i źródła w trakcie sesji; gotowe wyniki pobiera VmDesignStudioGet. |
| `VmLinuxExec` | `vm` | — | Wykonuje polecenie bash albo serię poleceń w działającej maszynie Linux i zwraca wiersz stanu z kodem wyjścia i czasem oraz koniec wyjścia. Użyj do budowania, instalacji i testów w odizolowanym systemie Debian 13; polecenia na serwerze wykonuje Bash, a pliki między serwerem i maszyną przenoszą VmLinuxUpload i VmLinuxGet. |
| `VmLinuxGet` | `vm` | — | Pobiera pliki z katalogu pracy maszyny Linux do katalogu na serwerze i zwraca ich wykaz z rozmiarem i skrótem treści; istniejący plik o innej treści wstrzymuje zapis alarmem, a nadpisanie daje się cofnąć. Użyj, aby zabrać wyniki przed zatrzymaniem maszyny, bo po VmLinuxStop danych już nie ma; wysyłkę na maszynę wykonuje VmLinuxUpload. |
| `VmLinuxInfo` | `vm` | — | Zwraca skrócony opis maszyny Linux (Debian 13): zasoby, limity czasu i przesyłu, role i katalog pracy, a pełny opis ze skillem maszyny zapisuje w pliku sesji. Wywołaj raz przed pierwszym uruchomieniem maszyny i pierwszym poleceniem, bo bez tego odczytu oba są odrzucane; bieżącą zajętość gniazd pokazuje VmLinuxStatus. |
| `VmLinuxStart` | `vm` | — | Uruchamia sesję maszyny Linux (Debian 13) z czystego wzorca, opcjonalnie od razu wysyła do niej katalog z serwera i ustawia samoczynne zatrzymanie po bezczynności; gotowość jest doręczana sama, także po kolejce. Użyj, gdy praca wymaga odizolowanego, czystego systemu Linux; sesja zajmuje gniazdo puli do wywołania VmLinuxStop. |
| `VmLinuxStatus` | `vm` | — | Pokazuje w trzech wierszach stan puli maszyn Linux: wolne gniazda, kolejkę oraz własną sesję z czasem pracy, bezczynnością i czasem do samoczynnego zatrzymania. Użyj, aby sprawdzić, czy sesja działa albo ile gniazd jest wolnych, bez uruchamiania maszyny; zajętość wszystkich pul naraz podaje VmCatalog. |
| `VmLinuxStop` | `vm` | — | Kończy sesję maszyny Linux w dwóch krokach: pierwsze wywołanie zwraca plan z wykazem plików niepobranych, drugie zatrzymuje maszynę i opcjonalnie pobiera przedtem wskazane pliki. Użyj po zakończeniu pracy, aby zwolnić gniazdo; maszyna i jej dane znikają, więc wyniki pobierz wcześniej narzędziem VmLinuxGet albo w tym samym wywołaniu. |
| `VmLinuxUpload` | `vm` | — | Wysyła katalog z serwera do katalogu pracy maszyny Linux; kolejne wysłania w tej samej sesji maszyny obejmują tylko pliki o zmienionej treści, a pliki chronione są pomijane. Użyj, aby dostarczyć maszynie kod źródłowy albo dane przed poleceniem; wyniki w drugą stronę pobiera VmLinuxGet. |
| `VmWindowsExec` | `vm` | — | Wykonuje polecenie PowerShell albo serię poleceń w działającej maszynie Windows i zwraca wiersz stanu z kodem wyjścia i czasem oraz koniec wyjścia. Użyj do budowania, instalacji i testów w odizolowanym systemie Windows 11; polecenia na serwerze wykonuje PowerShell, a pliki między serwerem i maszyną przenoszą VmWindowsUpload i VmWindowsGet. |
| `VmWindowsGet` | `vm` | — | Pobiera pliki z katalogu pracy maszyny Windows do katalogu na serwerze i zwraca ich wykaz z rozmiarem i skrótem treści; istniejący plik o innej treści wstrzymuje zapis alarmem, a nadpisanie daje się cofnąć. Użyj, aby zabrać wyniki przed zatrzymaniem maszyny, bo po VmWindowsStop danych już nie ma; wysyłkę na maszynę wykonuje VmWindowsUpload. |
| `VmWindowsInfo` | `vm` | — | Zwraca skrócony opis maszyny Windows (Windows 11): zasoby, limity czasu i przesyłu, role i katalog pracy, a pełny opis ze skillem maszyny zapisuje w pliku sesji. Wywołaj raz przed pierwszym uruchomieniem maszyny i pierwszym poleceniem, bo bez tego odczytu oba są odrzucane; bieżącą zajętość gniazd pokazuje VmWindowsStatus. |
| `VmWindowsInput` | `vm` | — | Wysyła do ekranu maszyny Windows serię akcji myszy i klawiatury: ruch, kliknięcie, pisanie, wklejenie, klawisz i skrót klawiszowy, opcjonalnie ze zrzutem ekranu po serii. Użyj do obsługi programu z oknem, którego nie da się sterować poleceniem; polecenia tekstowe wykonuje VmWindowsExec, a sam obraz ekranu daje VmWindowsScreenshot. |
| `VmWindowsScreenshot` | `vm` | — | Zapisuje zrzut ekranu maszyny Windows do pliku PNG i zwraca ścieżkę, wymiary i skrót, a na żądanie procent i prostokąt zmian względem poprzedniego zrzutu, bez przekazywania obrazu do kontekstu. Użyj, aby sprawdzić stan okna programu albo skutek akcji myszy i klawiatury; akcje wysyła VmWindowsInput, a wynik polecenia tekstowego podaje VmWindowsExec. |
| `VmWindowsStart` | `vm` | — | Uruchamia sesję maszyny Windows (Windows 11) z czystego wzorca, opcjonalnie od razu wysyła do niej katalog z serwera i ustawia samoczynne zatrzymanie po bezczynności; gotowość jest doręczana sama, także po kolejce. Użyj, gdy praca wymaga odizolowanego, czystego systemu Windows; sesja zajmuje gniazdo puli do wywołania VmWindowsStop. |
| `VmWindowsStatus` | `vm` | — | Pokazuje w trzech wierszach stan puli maszyn Windows: wolne gniazda, kolejkę oraz własną sesję z czasem pracy, bezczynnością i czasem do samoczynnego zatrzymania. Użyj, aby sprawdzić, czy sesja działa albo ile gniazd jest wolnych, bez uruchamiania maszyny; zajętość wszystkich pul naraz podaje VmCatalog. |
| `VmWindowsStop` | `vm` | — | Kończy sesję maszyny Windows w dwóch krokach: pierwsze wywołanie zwraca plan z wykazem plików niepobranych, drugie zatrzymuje maszynę i opcjonalnie pobiera przedtem wskazane pliki. Użyj po zakończeniu pracy, aby zwolnić gniazdo; maszyna i jej dane znikają, więc wyniki pobierz wcześniej narzędziem VmWindowsGet albo w tym samym wywołaniu. |
| `VmWindowsUpload` | `vm` | — | Wysyła katalog z serwera do katalogu pracy maszyny Windows; kolejne wysłania w tej samej sesji maszyny obejmują tylko pliki o zmienionej treści, a pliki chronione są pomijane. Użyj, aby dostarczyć maszynie kod źródłowy albo dane przed poleceniem; wyniki w drugą stronę pobiera VmWindowsGet. |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_VM_CAPTURE_CHARS` | 2000000 | długość domyślnej sesji maszyny, bufor wyjścia operacji | `vm/README.md` |
| `DANACO_TOOLS_VM_CLIENT_MARGIN_S` | 60 | limity poleceń i margines limitu operacji ponad limit polecenia | `vm/README.md` |
| `DANACO_TOOLS_VM_EXEC_TIMEOUT_DEFAULT_S` | 1800 | limity poleceń i margines limitu operacji ponad limit polecenia | `vm/README.md` |
| `DANACO_TOOLS_VM_EXEC_TIMEOUT_MAX_S` | 7200 | limity poleceń i margines limitu operacji ponad limit polecenia | `vm/README.md` |
| `DANACO_TOOLS_VM_FORM_DEFAULT` | auto | forma wywołania bez pola `form` i bez sesji w rejestrze: `auto`, `local` albo `cloud`; inna wartość działa jak `auto` | `vm/README.md` |
| `DANACO_TOOLS_VM_IMAGE_LIMIT_BYTES` | 3000000 | największy obraz dołączany przy `attach=true` | `vm/README.md` |
| `DANACO_TOOLS_VM_INPUT_PAUSE_MAX_S` | 1 | najdłuższa akcja `pause` | `vm/README.md` |
| `DANACO_TOOLS_VM_INSTALL_TIMEOUT_S` | 900 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_LISTING_MAX_FILES` | 5000 | limity liczby plików wysyłki i wykazu planu zatrzymania | `vm/README.md` |
| `DANACO_TOOLS_VM_MAX_SESSIONS` | 4 | najwyższa liczba sesji maszyn jednej sesji Code CLI | `vm/README.md` |
| `DANACO_TOOLS_VM_MAX_TTL_MIN` | 240 | górna granica `ttl_min` | `vm/README.md` |
| `DANACO_TOOLS_VM_RENDER_TIMEOUT_S` | 600 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_RUN_TIMEOUT_S` | 300 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_SESSION_CHARS` | 8 | długość domyślnej sesji maszyny, bufor wyjścia operacji | `vm/README.md` |
| `DANACO_TOOLS_VM_SESSIONS_FILE` | sessions.json | plik rejestru sesji form w `$DANACO_SESSION/native/vm/` | `vm/README.md` |
| `DANACO_TOOLS_VM_SHEET_TIMEOUT_S` | 210 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_SHORT_TIMEOUT_S` | 120 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_SKILL_GUARD` | włączona | wymóg odczytu skilla przed `Start` i `Exec` | `vm/README.md` |
| `DANACO_TOOLS_VM_START_QUEUE_S` | 21600 | czas w kolejce i margines startu | `vm/README.md` |
| `DANACO_TOOLS_VM_START_TIMEOUT_S` | 300 | czas w kolejce i margines startu | `vm/README.md` |
| `DANACO_TOOLS_VM_STATUS_TIMEOUT_S` | 60 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_STOP_TIMEOUT_S` | 120 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_TIMEOUT_CODE` | 124 | kod wyjścia operacji przerwanej po limicie czasu przez backend | `vm/README.md` |
| `DANACO_TOOLS_VM_TOUCH_TIMEOUT_S` | 60 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_TRANSFER_TIMEOUT_S` | 1800 | limity czasu operacji w sekundach (`timeoutS` żądania) | `vm/README.md` |
| `DANACO_TOOLS_VM_UNAVAILABLE_CODE` | 69 | kod wyjścia wyniku formy niedostępnej i operacji odrzuconej przez backend bez zdolności | `vm/README.md` |
| `DANACO_TOOLS_VM_UPLOAD_MAX_FILES` | 20000 | limity liczby plików wysyłki i wykazu planu zatrzymania | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_CACHE_DIR` | puste | katalog kopii; puste oznacza `$XDG_CACHE_HOME/danaco-programs/catalog` (bez `XDG_CACHE_HOME`: `$HOME/.cache/danaco-programs/catalog`) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_DIR` | /danaco-nexus/danaco-programs/catalog | katalog wzorców na hoście katalogu (i na hoście Code CLI, gdy tam leży) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_HOST` | danaco-nexus | host, z którego kopiowany jest katalog leżący poza hostem Code CLI | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S` | 600 | najkrótszy odstęp między kopiami w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_PROGRAM` | rsync | program kopii uruchamiany przez `context.spawn` | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_SHELL` | ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 | powłoka zdalna programu kopii (opcja `-e`) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_TIMEOUT_S` | 300 | limit czasu kopii w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BASE_IMAGE` | debian:13 | obraz bazowy pliku budowy | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BIND_ADDRESS` | 127.0.0.1 | adres IPv4 hosta, na którym są publikowane porty VNC i noVNC | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BROWSER` | chromium | przeglądarka narzędzia kompozycji i zrzutów stron arkusza | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BUILD_TIMEOUT_S` | 7200 | limit czasu budowy obrazu w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_COPY_MAX_MB` | 1024 | największa kompozycja kopiowana z projektu w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_PORT` | 3002 | port podglądu `hyperframes preview` w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_TOOL` | hyperframes-studio | narzędzie, dla którego kompozycja HyperFrames projektu jest kopiowana do katalogu pracy | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_TOOL_PATH` | /usr/local/bin/hyperframes-studio | ścieżka narzędzia kompozycji w obrazie | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_CPUS` | 0 | limit procesorów kontenera sesji (0 bez limitu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_DISPLAY` | :1 | numer ekranu X sesji | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_ERROR_CODE` | 1 | kod wyniku operacji odrzuconej przez stos (brak sesji, błąd środowiska kontenerów) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_EXCHANGE_DIR` | /run/wymiana | katalog wymiany archiwów i obrazów z hostem | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_EXEC_INTERPRETER` | bash -lc | interpreter polecenia `exec` | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_EXEC_KILL_AFTER_S` | 10 | czas od sygnału TERM do KILL po limicie polecenia w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_EXEC_TIMEOUT_EXIT` | 124 | kod wyjścia programu limitu oznaczający przekroczenie czasu polecenia | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_EXEC_TIMEOUT_PROGRAM` | timeout | program limitu czasu polecenia w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_HOME_DIR` | /home/studio | katalog domowy konta sesji (tmpfs) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_HOST_PROGRAMS` | puste | programy hosta wymagane poza środowiskiem kontenerów (lista) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_IMAGE` | danaco-vm-studio | nazwa obrazu sandboxa (znacznik: skrót pliku budowy) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_INIT` | włączona | proces init kontenera (`--init`) zbierający procesy narzędzi | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_KINDS` | graphics=graphics,web;3d=3d,animation;video=video | rodzaje sandboxa i ich profile publiczne | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_LABEL` | danaco.vm.studio | przedrostek etykiet kontenerów (`.stan`, `.rola`, `.rodzaj`, `.render`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_LANG` | C.UTF-8 | język i kodowanie procesów kontenera | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_LOG_LINES` | 40 | liczba wierszy końca dziennika kontenera w błędzie startu, renderu i postępie | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_MEMORY_MB` | 0 | limit pamięci kontenerów sesji i renderu w MB (0 bez limitu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_MIN_CPUS` | 2 | wymaganie stosu: najmniejsza liczba procesorów hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_MIN_DISK_GB` | 20 | wymaganie stosu: najmniejsze wolne miejsce katalogu stanu w GB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_MIN_MEMORY_MB` | 4096 | wymaganie stosu: najmniejsza pamięć hosta w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_NAME_PREFIX` | danaco-studio | przedrostek nazw kontenerów sesji i renderów | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_NETWORK` | puste | sieć kontenera sesji; puste — sieć domyślna środowiska kontenerów, `none` — bez sieci, ekranu i podglądu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_NOVNC_DIR` | /usr/share/novnc | katalog stron noVNC w obrazie | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_NPM_INSTALL` | npm install -g {packages} | polecenie instalacji pakietów npm (`{packages}`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_NPM_PACKAGES` | hyperframes | pakiety npm instalowane globalnie w obrazie (lista; `-` bez npm) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PACKAGE_INSTALL` | apt-get update && apt-get install -y --no-install-recommends {packages} && apt-get clean && rm -rf /var/lib/apt/lists/* | polecenie instalacji pakietów systemowych (`{packages}`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PACKAGES` | xvfb openbox x11vnc novnc websockify dbus python3 python3-pil xdotool x11-utils imagemagick librsvg2-bin poppler-utils ffmpeg inkscape chromium blender kdenlive melt nodejs npm fonts-dejavu-core fonts-noto-core ca-certificates procps util-linux coreutils tar gzip | pakiety systemowe obrazu (ekran, programy profili, narzędzia arkusza) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PATHS_MAX` | 50 | największa liczba ścieżek jednego pobrania | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PODMAN_USERNS` | keep-id | tryb przestrzeni użytkowników Podmana bez uprawnień administratora (`-` bez opcji) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PREVIEW_PORT` | 6080 | port websockify z noVNC w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PREVIEW_URL` | http://{host}:{port}/vnc.html?autoconnect=1&resize=scale&password={password} | wzorzec adresu podglądu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PROGRAM_PATH` | /usr/local/bin/studio-sesja | ścieżka programu sesji w obrazie | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_PROJECT_DIR` | /projekt | katalog projektu tylko do odczytu w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_READ_ONLY` | włączona | system kontenera tylko do odczytu (`--read-only`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_COMPOSITION_WORKERS` | 4 | najwięcej procesów renderu HyperFrames (nie więcej niż `RENDER_THREADS`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_CPU_SHARES` | 2 | udział procesora kontenera renderu (`--cpu-shares`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_CPUS` | 0 | limit procesorów kontenera renderu (0 bez limitu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_CRF_MAX` | 51 | największy CRF renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_DIRECTORY` | renders | katalog wyników renderu w projekcie | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_FPS` | 24 | klatki na sekundę składania MP4, gdy scena ich nie podaje | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_FPS_MAX` | 240 | największa liczba klatek na sekundę renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_FRAME_MAX` | 1000000 | największy numer klatki zakresu renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_HIDE_S` | 3600 | czas widoczności zakończonego renderu w wykazie bez `all` | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_INPUT_DIR` | /wejscie | katalog wejścia renderu w kontenerze (tylko do odczytu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_INPUT_MAX_MB` | 8192 | limit wejścia renderu w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_KEEP_S` | 259200 | czas przechowania wyników czekających na odbiór | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_LOCK_DIR` | /run/blokada | katalog blokady jednego renderu naraz w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_MAX_ACTIVE` | 4 | najwięcej renderów w kolejce i w toku na hoście | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_MAX_S` | 28800 | limit czasu jednego renderu w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_MELT_CRF` | 18 | CRF renderu melt bez ustawienia `crf` | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_ORDER_FILE` | /zlecenie.json | plik zlecenia renderu w kontenerze (tylko do odczytu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_OUTPUT_DIR` | /wyniki | katalog wyników renderu w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_PRIORITY` | nice -n 19 ionice -c 3 | prefiks polecenia renderu obniżający priorytet procesora i dysku (`-` bez prefiksu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_RESULTS_MAX_MB` | 32768 | limit wyników renderu w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_RETENTION_S` | 172800 | czas przechowania wpisu zakończonego renderu w rejestrze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_SAMPLES_MAX` | 8192 | największa liczba próbek renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_SIZE_MAX` | 8192 | największy wymiar rozdzielczości renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_SIZE_MIN` | 16 | najmniejszy wymiar rozdzielczości renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_STATE_DIR` | /stan | katalog stanu renderu w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_THREADS` | 8 | limit wątków renderu (Blender, melt, ffmpeg) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RENDER_VIDEO_CRF` | 16 | CRF składania MP4 z sekwencji Blendera | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RESOLUTION` | 1920x1080x24 | rozdzielczość ekranu Xvfb | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RESULTS_MAX_FILES` | 200000 | limit liczby plików pobrania i wyników renderu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RESULTS_MAX_MB` | 16384 | limit pobrania wyników w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RUN_STATE_DIR` | /tmp/studio | katalog stanu programu sesji (dzienniki, D-Bus, gotowość) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_RUNTIME_TIMEOUT_S` | 120 | limit czasu krótkiego polecenia środowiska kontenerów (stan, porty, usunięcie) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SETTINGS_DIR` | /run/studio | katalog ustawień i hasła VNC sesji (tylko do odczytu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_BLEND_PERCENT` | 25 | procent rozdzielczości podglądu sceny `.blend` (Workbench) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_COLUMNS` | 3 | liczba kolumn arkusza | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_DEPTH` | 8 | głębokość szukania bieżącej pracy w katalogu pracy | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_DOCUMENT_PAGES` | 4 | liczba stron PDF w arkuszu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_EDIT_FRAMES` | 0,50,100,200 | klatki projektu montażu renderowane przez melt do arkusza | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_KEEP` | 15 | liczba arkuszy zachowywanych w katalogu `.podglad` | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_MAX_MB` | 32 | największy obraz arkusza przyjmowany przez hosta w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_PAGE_SIZES` | 1440x900,768x1024,390x844 | rozmiary okna przeglądarki dla stron i kompozycji | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_SETTLE_MAX_S` | 120 | najdłuższe oczekiwanie na ustabilizowanie pliku arkusza w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_SETTLE_S` | 0.7 | czas bez zmiany pliku, po którym arkusz powstaje | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_TILE` | 480x300 | rozmiar miniatury arkusza | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_TOOL_TIMEOUT_S` | 120 | limit czasu jednego programu miniatury w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHEET_VIDEO_FRAMES` | 4 | liczba klatek wideo w arkuszu | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SHM_MB` | 2048 | rozmiar `/dev/shm` kontenera sesji w MB (przeglądarka) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SKIPPED_MAX` | 50 | liczba pozycji wykazu pominiętych plików w odpowiedzi | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_SLOTS` | 2 | liczba gniazd każdego rodzaju sandboxa na hoście | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_START_S` | 90 | limit gotowości ekranu i narzędzia po starcie kontenera w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TMP_DIR` | /tmp | katalog tymczasowy kontenerów (tmpfs) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TMPFS_MB` | 8192 | rozmiar tmpfs katalogu tymczasowego i domowego w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TOOL_3D` | blender | narzędzie główne profilu 3d | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TOOL_ANIMATION` | hyperframes-studio --no-sandbox --no-first-run --no-default-browser-check --user-data-dir=/home/studio/.chromium | narzędzie główne profilu animation (przeglądarka z HyperFrames Studio) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TOOL_GRAPHICS` | inkscape | narzędzie główne profilu graphics (polecenie i argumenty) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TOOL_VIDEO` | kdenlive | narzędzie główne profilu video | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_TOOL_WEB` | chromium --no-sandbox --no-first-run --no-default-browser-check --user-data-dir=/home/studio/.chromium about:blank | narzędzie główne profilu web | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_UPLOAD_MAX_MB` | 4096 | limit wysyłki do katalogu pracy w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_USER` | puste | użytkownik procesów kontenera `uid:gid`; puste — uid:gid Code CLI (Docker bez uprawnień administratora: `0:0`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_USER_SETUP` | (getent group {gid} \|\| groupadd -g {gid} studio) && (getent passwd {uid} \|\| useradd -M -N -u {uid} -g {gid} -d {home} studio) | polecenie zakładające konto sesji w obrazie (`{uid}`, `{gid}`, `{home}`); pomijane, gdy Code CLI działa jako root | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_VNC_PASSWORD_CHARS` | 8 | długość losowego hasła VNC sesji | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_VNC_PORT` | 5900 | port x11vnc w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_WINDOW_MANAGER` | openbox --sm-disable | menedżer okien ekranu (`-` bez menedżera) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_WORK_DIR` | /praca | katalog pracy w kontenerze (jedyne miejsce zapisu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_WORK_EXTENSIONS` | blender=.blend;kdenlive=.kdenlive | narzędzie → rozszerzenie pliku projektu wczytywanego do katalogu pracy przy starcie narzędzia | `vm/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
