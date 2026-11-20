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
| `DANACO_VM_CLOUD_ANDROID_ENDPOINT` | unix:///run/danaco-vm-broker/api.sock | punkt połączenia chmury środowiska: `unix:///ścieżka.sock`, `tls://host:port` albo `tcp://127.0.0.1:port` | `vm/README.md` |
| `DANACO_VM_CLOUD_ANDROID_TLS_CA_FILE` | puste | plik PEM zaufanych CA dla `tls`; puste oznacza `DANACO_VM_CLOUD_TLS_CA_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_ANDROID_TLS_SERVER_NAME` | puste | nazwa SNI i weryfikacji certyfikatu; puste oznacza host z adresu | `vm/README.md` |
| `DANACO_VM_CLOUD_ANDROID_TOKEN_FILE` | puste | plik tokenu chmury środowiska; puste oznacza `DANACO_VM_CLOUD_TOKEN_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_ARCHIVE_MAX_FILES` | 200000 | najwięcej plików archiwum w obie strony | `vm/README.md` |
| `DANACO_VM_CLOUD_AUTH_TIMEOUT_S` | 15 | limit odpowiedzi na wiersz uwierzytelnienia w sekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_BILLING_FILE` | cloud-billing.jsonl | plik rozliczenia JSONL w `$DANACO_SESSION/native/vm/` | `vm/README.md` |
| `DANACO_VM_CLOUD_CLIENT_NAME` | danaco-code | pole `klient` wiersza uwierzytelnienia | `vm/README.md` |
| `DANACO_VM_CLOUD_CLIENT_VERSION` | 1.1.0 | pole `wersja` wiersza uwierzytelnienia | `vm/README.md` |
| `DANACO_VM_CLOUD_CONNECT_RETRIES` | 2 | liczba ponowień nieudanego nawiązania połączenia dla operacji tylko do odczytu | `vm/README.md` |
| `DANACO_VM_CLOUD_CONNECT_RETRY_DELAY_MS` | 1000 | odstęp ponowień w milisekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_CONNECT_TIMEOUT_S` | 15 | limit nawiązania połączenia (z uzgodnieniem TLS) w sekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_DESIGN_STUDIO_ENDPOINT` | unix:///run/danaco-vm-broker/api.sock | punkt połączenia chmury środowiska: `unix:///ścieżka.sock`, `tls://host:port` albo `tcp://127.0.0.1:port` | `vm/README.md` |
| `DANACO_VM_CLOUD_DESIGN_STUDIO_TLS_CA_FILE` | puste | plik PEM zaufanych CA dla `tls`; puste oznacza `DANACO_VM_CLOUD_TLS_CA_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_DESIGN_STUDIO_TLS_SERVER_NAME` | puste | nazwa SNI i weryfikacji certyfikatu; puste oznacza host z adresu | `vm/README.md` |
| `DANACO_VM_CLOUD_DESIGN_STUDIO_TOKEN_FILE` | puste | plik tokenu chmury środowiska; puste oznacza `DANACO_VM_CLOUD_TOKEN_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_DOWNLOAD_MAX_MB` | 4096 | największe archiwum pobrania | `vm/README.md` |
| `DANACO_VM_CLOUD_FAILURE_CODE` | 1 | kod wyjścia odmowy chmury i błędu strony klienta | `vm/README.md` |
| `DANACO_VM_CLOUD_FRAME_MAX_BYTES` | 16777216 | największy wiersz ramki odpowiedzi | `vm/README.md` |
| `DANACO_VM_CLOUD_HEADER_MAX_BYTES` | 65536 | największy wiersz nagłówka żądania (limit usługi maszyn Danaco) | `vm/README.md` |
| `DANACO_VM_CLOUD_IMAGE_MAX_MB` | 64 | największy obraz ekranu albo arkusza | `vm/README.md` |
| `DANACO_VM_CLOUD_LINUX_ENDPOINT` | unix:///run/danaco-vm-broker/api.sock | punkt połączenia chmury środowiska: `unix:///ścieżka.sock`, `tls://host:port` albo `tcp://127.0.0.1:port` | `vm/README.md` |
| `DANACO_VM_CLOUD_LINUX_TLS_CA_FILE` | puste | plik PEM zaufanych CA dla `tls`; puste oznacza `DANACO_VM_CLOUD_TLS_CA_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_LINUX_TLS_SERVER_NAME` | puste | nazwa SNI i weryfikacji certyfikatu; puste oznacza host z adresu | `vm/README.md` |
| `DANACO_VM_CLOUD_LINUX_TOKEN_FILE` | puste | plik tokenu chmury środowiska; puste oznacza `DANACO_VM_CLOUD_TOKEN_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_LOGCAT_LINES` | 500 | liczba wierszy dziennika Androida bez pola `lines` | `vm/README.md` |
| `DANACO_VM_CLOUD_POOLS_CACHE_S` | 300 | czas pamiętania przypisania profili studia do stref | `vm/README.md` |
| `DANACO_VM_CLOUD_PROJECT_MAX_MB` | 2048 | największe archiwum projektu sandboxa dla punktu zdalnego | `vm/README.md` |
| `DANACO_VM_CLOUD_PROJECT_TRANSFER` | auto | projekt sandboxa: `auto` (ścieżka dla `unix`, archiwum dla `tls` i `tcp`), `path` albo `archive` | `vm/README.md` |
| `DANACO_VM_CLOUD_RENDER_DOWNLOAD_MAX_MB` | 32768 | największy wynik renderu | `vm/README.md` |
| `DANACO_VM_CLOUD_RENDER_FRAMES_LISTED` | 3 | najwięcej plików katalogu wymienianych w wykazie renderów; większy katalog jest liczony | `vm/README.md` |
| `DANACO_VM_CLOUD_SHEET_FILE_WAIT_S` | 90 | czas, przez który chmura czeka na trwające generowanie arkusza: z obrazem, z polem `file`, sam stan | `vm/README.md` |
| `DANACO_VM_CLOUD_SHEET_STATE_WAIT_S` | 0 | czas, przez który chmura czeka na trwające generowanie arkusza: z obrazem, z polem `file`, sam stan | `vm/README.md` |
| `DANACO_VM_CLOUD_SHEET_WAIT_S` | 30 | czas, przez który chmura czeka na trwające generowanie arkusza: z obrazem, z polem `file`, sam stan | `vm/README.md` |
| `DANACO_VM_CLOUD_SWIPE_MS` | 300 | czas gestu przesunięcia w milisekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_TLS_CA_FILE` | puste | plik PEM zaufanych CA; puste oznacza CA systemu | `vm/README.md` |
| `DANACO_VM_CLOUD_TOKEN_FILE` | puste | plik tokenu dla `tls` i `tcp` (treść bez końcowych białych znaków); wymagany, gdy środowisko nie ma własnego | `vm/README.md` |
| `DANACO_VM_CLOUD_UPLOAD_MAX_MB` | 2048 | największa wysyłka katalogu | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_ENDPOINT` | unix:///run/danaco-vm-broker/api.sock | punkt połączenia chmury środowiska: `unix:///ścieżka.sock`, `tls://host:port` albo `tcp://127.0.0.1:port` | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_TLS_CA_FILE` | puste | plik PEM zaufanych CA dla `tls`; puste oznacza `DANACO_VM_CLOUD_TLS_CA_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_TLS_SERVER_NAME` | puste | nazwa SNI i weryfikacji certyfikatu; puste oznacza host z adresu | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_TOKEN_FILE` | puste | plik tokenu chmury środowiska; puste oznacza `DANACO_VM_CLOUD_TOKEN_FILE` | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_CACHE_DIR` | puste | katalog kopii; puste oznacza `$XDG_CACHE_HOME/danaco-programs/catalog` (bez `XDG_CACHE_HOME`: `$HOME/.cache/danaco-programs/catalog`) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_DIR` | /danaco-nexus/danaco-programs/catalog | katalog wzorców na hoście katalogu (i na hoście Code CLI, gdy tam leży) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_HOST` | danaco-nexus | host, z którego kopiowany jest katalog leżący poza hostem Code CLI | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S` | 600 | najkrótszy odstęp między kopiami w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_PROGRAM` | rsync | program kopii uruchamiany przez `context.spawn` | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_SHELL` | ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 | powłoka zdalna programu kopii (opcja `-e`) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_TIMEOUT_S` | 300 | limit czasu kopii w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_COORDINATE_MAX` | 8192 | najwyższa współrzędna akcji `move` i `click` (najwyżej 65535) | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_KEY_PARTS_MAX` | 4 | najwyższa liczba członów kombinacji klawiszy | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_MAX_ACTIONS` | 100 | najwyższa liczba akcji jednej serii `vncInput` | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_PASTE_MAX_CHARS` | 20000 | najdłuższy tekst akcji `paste` w znakach | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_PAUSE_MAX_S` | 30 | najdłuższa akcja `pause` w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_SCREEN_SIDE_MAX` | 8192 | najdłuższy bok ekranu serwera w pikselach (granica pamięci bufora ekranu) | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_SERVER_TEXT_MAX_BYTES` | 200 | najdłuższy tekst serwera (powód odmowy, nazwa ekranu) przenoszony do wyniku w bajtach; nadwyżka jest pomijana | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_SHARED` | włączona | flaga współdzielenia w `ClientInit`: włączona zostawia połączenia innych widzów (podgląd noVNC), wyłączona prosi serwer o ich rozłączenie | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_TYPE_MAX_CHARS` | 500 | najdłuższy tekst akcji `type` w znakach | `vm/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
