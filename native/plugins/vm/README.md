<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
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
| zasoby, limity, katalog pracy i skill maszyny, dokumentacja środowiska w formie lokalnej i chmury; odczyt wymagany przed Start i Exec | Vm<Pula>Info |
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
12. Skill każdego narzędzia ma sekcję „Formy pracy” z opisem formy lokalnej i chmury. Pełną dokumentację środowiska (wybór formy, rejestr sesji, stos lokalny z obrazami, portami, katalogiem stanu i wymaganiami hosta, adres chmury, protokół, uwierzytelnienie, rozliczenie, limity, kody wyjścia, zmienne z wartościami domyślnymi) zapisuje Vm<Pula>Info w $DANACO_SESSION/native/vm/guides/: dla formy z pola form albo dla obu form.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `VmAndroidExec` | `vm` | — | Wykonuje polecenie albo serię poleceń w powłoce urządzenia Android i zwraca wiersz stanu z kodem wyjścia i czasem oraz koniec wyjścia. Użyj do poleceń systemu urządzenia, takich jak pm, am, getprop czy dumpsys; aplikację instaluje VmAndroidInstall, uruchamia VmAndroidRun, a dziennik czyta VmAndroidLogcat. Wymaga wcześniejszego VmAndroidInfo. |
| `VmAndroidGet` | `vm` | — | Pobiera pliki z urządzenia Android do katalogu na serwerze i podaje każdy plik z rozmiarem i skrótem treści. Użyj przed zatrzymaniem sesji, aby zachować nagrania, zrzuty i raporty z testów; istniejący plik o innej treści wstrzymuje zapis alarmem do ponowienia z jawną zgodą na nadpisanie, które cofa Undo. |
| `VmAndroidInfo` | `vm` | — | Zwraca opis puli emulatora Android 15 (zasoby, limity, role, katalog pracy, stan formy lokalnej i chmury), a skill maszyny i dokumentację środowiska dla formy z pola form (bez pola: obu form) zapisuje w plikach sesji. Użyj raz przed pracą z emulatorem, bo bez tego odczytu start i polecenia są odrzucane; zajętość gniazd pokazuje VmAndroidStatus. |
| `VmAndroidInput` | `vm` | — | Wysyła do urządzenia Android serię gestów i klawiszy: dotknięcie, przesunięcie, przeciągnięcie, przewinięcie, wpisanie tekstu i klawisz, z opcjonalnym zrzutem ekranu po serii. Użyj do obsługi interfejsu aplikacji; współrzędne elementów podaje VmAndroidUi, a polecenia systemowe wykonuje VmAndroidExec. |
| `VmAndroidInstall` | `vm` | — | Instaluje w urządzeniu Android plik APK albo AAB wysłany wcześniej narzędziem VmAndroidUpload i może od razu uruchomić aplikację oraz dołączyć jej dziennik. Użyj po każdej budowie aplikacji; samo uruchomienie zainstalowanego pakietu wykonuje VmAndroidRun. |
| `VmAndroidLogcat` | `vm` | — | Zwraca dziennik urządzenia Android: domyślnie ostrzeżenia i błędy, z powtórzeniami zwiniętymi i śladami stosu skróconymi do ramek aplikacji. Użyj do diagnozy awarii i błędów aplikacji, także tylko od ostatniego uruchomienia; elementy ekranu podaje VmAndroidUi, a start aplikacji wykonuje VmAndroidRun. |
| `VmAndroidRun` | `vm` | — | Uruchamia zainstalowaną aplikację Android po nazwie pakietu i potwierdza start, a po nieudanym starcie dołącza wiersze błędów z dziennika pakietu. Użyj do ponownego uruchomienia aplikacji albo wskazanej aktywności; instalację wykonuje VmAndroidInstall, a pełniejszy dziennik zwraca VmAndroidLogcat. |
| `VmAndroidScreenshot` | `vm` | — | Zapisuje zrzut ekranu urządzenia Android do pliku PNG i zwraca ścieżkę, wymiary i skrót, a na żądanie procent i prostokąt zmian względem poprzedniego zrzutu. Użyj, aby sprawdzić wygląd aplikacji albo wykryć zmianę ekranu bez oglądania obrazu; elementy z tekstem i współrzędnymi podaje VmAndroidUi, a dotyk wykonuje VmAndroidInput. |
| `VmAndroidStart` | `vm` | — | Uruchamia sesję emulatora Android 15 (telefon albo tablet) z czystego wzorca i zajmuje gniazdo do zatrzymania; przy zajętych gniazdach stoi w kolejce, a gotowość przychodzi sama. Użyj przed instalacją i testem aplikacji; może od razu wysłać katalog z plikami i ustawić samoczynne zatrzymanie po bezczynności. Wymaga wcześniejszego VmAndroidInfo. |
| `VmAndroidStatus` | `vm` | — | Pokazuje stan puli emulatora Android w trzech wierszach: wolne gniazda, kolejka i własna sesja z czasem pracy oraz czasem do samoczynnego zatrzymania. Użyj, aby sprawdzić, czy sesja działa albo czy jest wolne gniazdo; niczego nie uruchamia, start wykonuje VmAndroidStart. |
| `VmAndroidStop` | `vm` | — | Kończy sesję emulatora Android w dwóch krokach: pierwsze wywołanie zwraca plan zatrzymania, drugie z identyfikatorem planu zatrzymuje urządzenie i może wcześniej pobrać wskazane pliki. Użyj po zakończeniu testów, aby zwolnić gniazdo; urządzenie i jego dane znikają, więc wyniki pobierz wcześniej narzędziem VmAndroidGet albo w tym samym wywołaniu. |
| `VmAndroidUi` | `vm` | — | Zwraca elementy interfejsu widoczne na ekranie urządzenia Android, klikalne i z tekstem, w postaci tekst, identyfikator zasobu i współrzędne środka; pełne drzewo zapisuje w pliku sesji. Użyj przed VmAndroidInput, aby dotknąć właściwego miejsca bez zgadywania współrzędnych ze zrzutu, oraz do sprawdzenia, czy oczekiwany napis jest na ekranie. |
| `VmAndroidUpload` | `vm` | — | Wysyła katalog z serwera do katalogu wejściowego sesji emulatora Android; kolejne wysłania obejmują tylko pliki o zmienionej treści, a pliki chronione są pomijane. Użyj, aby dostarczyć pakiet aplikacji i dane testowe przed VmAndroidInstall; wyniki z urządzenia pobiera VmAndroidGet. |
| `VmCatalog` | `vm` | — | Zwraca wykaz pul maszyn wirtualnych z systemem, liczbą gniazd, stanem formy lokalnej i chmury każdego środowiska i opcjonalnie zajętością, a dla wskazanej puli jej zasoby, limity i skill maszyny. Użyj na początku pracy, aby wybrać maszynę i formę albo porównać zajętość pul jednym wywołaniem; operacje na maszynie wykonują narzędzia Vm z nazwą puli. |
| `VmDesignStudioExec` | `vm` | — | Wykonuje polecenie bash albo serię poleceń w katalogu pracy sandboxa projektowego i zwraca kod wyjścia, czas i koniec wyjścia. Użyj do budowy, konwersji i skryptów; pliki przesyłają VmDesignStudioUpload i VmDesignStudioGet, ekran obsługuje VmDesignStudioInput, a render finalny VmDesignStudioRender. Wymaga wcześniejszego VmDesignStudioInfo. |
| `VmDesignStudioGet` | `vm` | — | Pobiera pliki z katalogu pracy sandboxa projektowego do katalogu na serwerze i podaje każdy plik z rozmiarem i skrótem treści. Użyj przed zatrzymaniem sandboxa, aby zachować wyniki; plik o innej treści wstrzymuje zapis alarmem do ponowienia ze zgodą na nadpisanie, które cofa Undo, a wynik renderu finalnego odbiera VmDesignStudioRender. |
| `VmDesignStudioInfo` | `vm` | — | Zwraca opis pul sandboxa projektowego (profile, zasoby, limity, role, katalog pracy, stan obu form), a skill maszyny i dokumentację dla formy z pola form zapisuje w plikach sesji. Użyj raz przed pracą nad grafiką, stroną, modelem 3D, animacją albo filmem, bo bez tego odczytu start i polecenia są odrzucane; gniazda pokazuje VmDesignStudioStatus. |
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
| `VmLinuxInfo` | `vm` | — | Zwraca opis maszyny Linux (Debian 13): zasoby, limity, role, katalog pracy i stan formy lokalnej oraz chmury, a skill maszyny i dokumentację środowiska dla formy z pola form (bez pola: obu form) zapisuje w plikach sesji. Wywołaj raz przed pierwszym startem i poleceniem, bo bez tego odczytu oba są odrzucane; zajętość gniazd pokazuje VmLinuxStatus. |
| `VmLinuxStart` | `vm` | — | Uruchamia sesję maszyny Linux (Debian 13) z czystego wzorca, opcjonalnie od razu wysyła do niej katalog z serwera i ustawia samoczynne zatrzymanie po bezczynności; gotowość jest doręczana sama, także po kolejce. Użyj, gdy praca wymaga odizolowanego, czystego systemu Linux; sesja zajmuje gniazdo puli do wywołania VmLinuxStop. |
| `VmLinuxStatus` | `vm` | — | Pokazuje w trzech wierszach stan puli maszyn Linux: wolne gniazda, kolejkę oraz własną sesję z czasem pracy, bezczynnością i czasem do samoczynnego zatrzymania. Użyj, aby sprawdzić, czy sesja działa albo ile gniazd jest wolnych, bez uruchamiania maszyny; zajętość wszystkich pul naraz podaje VmCatalog. |
| `VmLinuxStop` | `vm` | — | Kończy sesję maszyny Linux w dwóch krokach: pierwsze wywołanie zwraca plan z wykazem plików niepobranych, drugie zatrzymuje maszynę i opcjonalnie pobiera przedtem wskazane pliki. Użyj po zakończeniu pracy, aby zwolnić gniazdo; maszyna i jej dane znikają, więc wyniki pobierz wcześniej narzędziem VmLinuxGet albo w tym samym wywołaniu. |
| `VmLinuxUpload` | `vm` | — | Wysyła katalog z serwera do katalogu pracy maszyny Linux; kolejne wysłania w tej samej sesji maszyny obejmują tylko pliki o zmienionej treści, a pliki chronione są pomijane. Użyj, aby dostarczyć maszynie kod źródłowy albo dane przed poleceniem; wyniki w drugą stronę pobiera VmLinuxGet. |
| `VmWindowsExec` | `vm` | — | Wykonuje polecenie PowerShell albo serię poleceń w działającej maszynie Windows i zwraca wiersz stanu z kodem wyjścia i czasem oraz koniec wyjścia. Użyj do budowania, instalacji i testów w odizolowanym systemie Windows 11; polecenia na serwerze wykonuje PowerShell, a pliki między serwerem i maszyną przenoszą VmWindowsUpload i VmWindowsGet. |
| `VmWindowsGet` | `vm` | — | Pobiera pliki z katalogu pracy maszyny Windows do katalogu na serwerze i zwraca ich wykaz z rozmiarem i skrótem treści; istniejący plik o innej treści wstrzymuje zapis alarmem, a nadpisanie daje się cofnąć. Użyj, aby zabrać wyniki przed zatrzymaniem maszyny, bo po VmWindowsStop danych już nie ma; wysyłkę na maszynę wykonuje VmWindowsUpload. |
| `VmWindowsInfo` | `vm` | — | Zwraca opis maszyny Windows 11: zasoby, limity, role, katalog pracy i stan formy lokalnej oraz chmury, a skill maszyny i dokumentację środowiska dla formy z pola form (bez pola: obu form) zapisuje w plikach sesji. Wywołaj raz przed pierwszym startem i poleceniem, bo bez tego odczytu oba są odrzucane; zajętość gniazd pokazuje VmWindowsStatus. |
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
| `DANACO_TOOLS_VM_CAPTURE_CHARS` | 2000000 | długość zachowanego końca wyjścia operacji w znakach | `vm/README.md` |
| `DANACO_TOOLS_VM_CLIENT_MARGIN_S` | 60 | zapas limitu operacji `Exec` ponad limit polecenia w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_CRASH_LINES` | 30 | liczba wierszy bufora awarii dołączanych po nieudanym starcie aplikacji Android | `vm/README.md` |
| `DANACO_TOOLS_VM_DESCRIPTION_CHARS` | 160 | najwyższa liczba znaków opisu puli w skrócie Info i VmCatalog | `vm/README.md` |
| `DANACO_TOOLS_VM_DEVICE_CLOCK_TIMEOUT_S` | 30 | limit czasu odczytu zegara urządzenia Android przed dziennikiem (s) | `vm/README.md` |
| `DANACO_TOOLS_VM_EXEC_TIMEOUT_DEFAULT_S` | 1800 | limit jednego polecenia `Exec` bez pola `timeout_s` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_EXEC_TIMEOUT_MAX_S` | 7200 | górna granica limitu jednego polecenia `Exec` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_FORM_DEFAULT` | auto | forma wywołania bez pola `form` i bez sesji w rejestrze: `auto`, `local` albo `cloud`; inna wartość działa jak `auto` | `vm/README.md` |
| `DANACO_TOOLS_VM_FRAMES_KEPT` | 5 | liczba ramek stosu spoza pakietu zachowywanych w dzienniku Android bez wskazanego pakietu | `vm/README.md` |
| `DANACO_TOOLS_VM_GUIDES_DIR` | puste | katalog dokumentacji środowisk czytanej przez `Vm<Pula>Info`; pusty oznacza katalog `guides` programu `vm` | `vm/README.md` |
| `DANACO_TOOLS_VM_HASH_BATCH` | 100 | liczba plików w jednym poleceniu skrótów SHA-256 planu zatrzymania | `vm/README.md` |
| `DANACO_TOOLS_VM_HASH_TIMEOUT_S` | 120 | limit czasu jednego polecenia skrótów SHA-256 planu zatrzymania (s) | `vm/README.md` |
| `DANACO_TOOLS_VM_IDLE_SHOWN_S` | 60 | próg bezczynności sesji (s), od którego wiersz stanu ją podaje | `vm/README.md` |
| `DANACO_TOOLS_VM_IMAGE_LIMIT_BYTES` | 3000000 | największy obraz dołączany przy `attach=true` | `vm/README.md` |
| `DANACO_TOOLS_VM_INPUT_PAUSE_MAX_S` | 1 | najdłuższa akcja `pause` | `vm/README.md` |
| `DANACO_TOOLS_VM_INSTALL_TIMEOUT_S` | 900 | limit operacji `VmAndroidInstall` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_LISTING_MAX_FILES` | 5000 | najwyższa liczba plików wykazu planu zatrzymania | `vm/README.md` |
| `DANACO_TOOLS_VM_LISTING_TIMEOUT_S` | 60 | limit czasu polecenia wykazu plików maszyny w planie zatrzymania (s) | `vm/README.md` |
| `DANACO_TOOLS_VM_MAX_SESSIONS` | 4 | najwyższa liczba sesji maszyn jednej sesji Code CLI w obu formach łącznie | `vm/README.md` |
| `DANACO_TOOLS_VM_MAX_TTL_MIN` | 240 | górna granica `ttl_min`; wartość wyższa jest obniżana do granicy z uwagą w wyniku Start, a 0 wyłącza samoczynne zatrzymanie (`ttl_min` i `get_on_stop` są wtedy pomijane z uwagą) | `vm/README.md` |
| `DANACO_TOOLS_VM_PLAN_SAMPLE` | 12 | liczba plików wymienianych w wyniku planu zatrzymania i odmowy projektu z plikami chronionymi | `vm/README.md` |
| `DANACO_TOOLS_VM_RENDER_TIMEOUT_S` | 600 | limit operacji `VmDesignStudioRender` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_RUN_TIMEOUT_S` | 300 | limit operacji `VmAndroidRun`, `VmAndroidLogcat`, serii `Input` ekranu VNC i `VmDesignStudioProfile` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SESSION_CHARS` | 8 | liczba pierwszych znaków identyfikatora sesji Code CLI w domyślnej wartości `vm_session` | `vm/README.md` |
| `DANACO_TOOLS_VM_SESSIONS_FILE` | sessions.json | plik rejestru sesji form w `$DANACO_SESSION/native/vm/` | `vm/README.md` |
| `DANACO_TOOLS_VM_SHEET_TIMEOUT_S` | 210 | limit operacji `VmDesignStudioSheet` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SHORT_TIMEOUT_S` | 120 | limit operacji `Screenshot`, `VmAndroidUi` i `VmDesignStudioPreview` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_SKILL_GUARD` | włączona | wymóg odczytu skilla przed `Start` i `Exec` | `vm/README.md` |
| `DANACO_TOOLS_VM_START_LOG_LINES` | 3 | liczba końcowych wierszy dziennika startu w wyniku | `vm/README.md` |
| `DANACO_TOOLS_VM_START_QUEUE_S` | 21600 | najdłuższy czas oczekiwania startu w kolejce puli (pole `czekaj_s` nagłówka startu) w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_START_TIMEOUT_S` | 300 | zapas limitu operacji startu ponad czas kolejki w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_STATUS_TIMEOUT_S` | 60 | limit operacji `Status`, zajętości `VmCatalog` i odczytu stanu po zmianie profilu studia w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_STOP_TIMEOUT_S` | 120 | limit operacji zatrzymania maszyny w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_TIMEOUT_CODE` | 124 | kod wyjścia operacji przerwanej po limicie czasu przez backend | `vm/README.md` |
| `DANACO_TOOLS_VM_TOUCH_TIMEOUT_S` | 60 | limit jednego gestu `VmAndroidInput` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_TRANSFER_TIMEOUT_S` | 1800 | limit operacji `Upload` i `Get` w sekundach | `vm/README.md` |
| `DANACO_TOOLS_VM_UNAVAILABLE_CODE` | 69 | kod wyjścia wyniku formy niedostępnej i operacji odrzuconej przez backend bez zdolności | `vm/README.md` |
| `DANACO_TOOLS_VM_UPLOAD_MAX_FILES` | 20000 | najwyższa liczba plików jednej wysyłki `Upload` i jednego pobrania `Get` | `vm/README.md` |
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
| `DANACO_VM_CLOUD_HEADER_MAX_BYTES` | 1048576 | największy wiersz nagłówka żądania wysyłany przez Code CLI; wartość domyślna jest równa limitowi strumienia usługi maszyn Danaco (1 MiB) | `vm/README.md` |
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
| `DANACO_VM_CLOUD_SHEET_FILE_WAIT_S` | 90 | czas, przez który chmura czeka na arkusz pliku z pola `file`, w sekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_SHEET_STATE_WAIT_S` | 0 | czas, przez który chmura czeka na arkusz przy odczycie samego stanu, w sekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_SHEET_WAIT_S` | 30 | czas, przez który chmura czeka na trwające generowanie arkusza z obrazem, w sekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_SWIPE_MS` | 300 | czas gestu przesunięcia w milisekundach | `vm/README.md` |
| `DANACO_VM_CLOUD_TLS_CA_FILE` | puste | plik PEM zaufanych CA; puste oznacza CA systemu | `vm/README.md` |
| `DANACO_VM_CLOUD_TOKEN_FILE` | puste | plik tokenu dla `tls` i `tcp` (treść bez końcowych białych znaków); wymagany, gdy środowisko nie ma własnego | `vm/README.md` |
| `DANACO_VM_CLOUD_UPLOAD_MAX_MB` | 2048 | największa wysyłka katalogu | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_ENDPOINT` | unix:///run/danaco-vm-broker/api.sock | punkt połączenia chmury środowiska: `unix:///ścieżka.sock`, `tls://host:port` albo `tcp://127.0.0.1:port` | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_TLS_CA_FILE` | puste | plik PEM zaufanych CA dla `tls`; puste oznacza `DANACO_VM_CLOUD_TLS_CA_FILE` | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_TLS_SERVER_NAME` | puste | nazwa SNI i weryfikacji certyfikatu; puste oznacza host z adresu | `vm/README.md` |
| `DANACO_VM_CLOUD_WINDOWS_TOKEN_FILE` | puste | plik tokenu chmury środowiska; puste oznacza `DANACO_VM_CLOUD_TOKEN_FILE` | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_ADB_PUBLISH_PORT` | 0 | pierwszy port publikacji serwera adb na `127.0.0.1` (gniazdo `n`: port + n − 1); 0 bez publikacji | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_ADB_SERVER_PORT` | 5037 | port serwera adb w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_APK_ANALYZER` | cmdline-tools/latest/bin/apkanalyzer | `apkanalyzer` względem katalogu SDK | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_BASE_IMAGE` | docker.io/library/debian:bookworm-slim@sha256:3783cc01769c7b2b1b83a5c5ad96c815348e28ed7da68e2e3687004faa906251 | obraz bazowy przepisu z pełną nazwą rejestru i skrótem | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_BOOT_TIMEOUT_S` | 240 | limit startu systemu sesji | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_BUILD_TIMEOUT_S` | 3600 | limit budowy obrazu w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_BUNDLETOOL_URL` | https://github.com/google/bundletool/releases/download/1.18.3/bundletool-all-1.18.3.jar | plik JAR bundletool | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CMDLINE_TOOLS_URL` | https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip | archiwum Android SDK Command-line Tools | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_COMMAND_MAX_CHARS` | 16000 | najdłuższe polecenie urządzenia | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONSOLE_PORT` | 5554 | port konsoli emulatora (numer urządzenia `emulator-<port>`) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_BUNDLETOOL` | /opt/bundletool/bundletool.jar | bundletool w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_DEVICE_TOOLS` | /opt/urzadzenie | katalog narzędzi urządzenia w obrazie (`bin/curl`, `bin/curl-statyczny`) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_JAVA` | java | program Java w kontenerze (bundletool) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_KEYTOOL` | keytool | program `keytool` w kontenerze (klucz debug) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONTAINER_SDK_DIR` | /sdk | katalog Android SDK w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CONVERT_TIMEOUT_S` | 1800 | limit spłaszczenia jednego obrazu dysku | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CPUS` | 4 | procesory emulatora (`hw.cpu.ncore`) i wymaganie wobec hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CRASH_LINES` | 200 | liczba wierszy bufora awarii | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_CRASH_MAX_CHARS` | 50000 | limit znaków bufora awarii w wyniku | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DATA_PARTITION` | 8G | partycja danych AVD (`disk.dataPartition.size`) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DEBUG_KEYSTORE_PASS` | android | hasło klucza debug podpisującego APK z AAB (jawne jak w Android SDK) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_BIN_DIR` | /data/local/tmp/bin | katalog narzędzi w urządzeniu, dopisywany do `PATH` poleceń | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_CURL_SHA256` | 049f982cb7db34e745cc0be0bdce2246b51fbf7ef17fc95ce37980f711ca91bb | suma SHA-256 archiwum curl; niezgodność przerywa budowę obrazu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_CURL_URL` | https://github.com/stunnel/static-curl/releases/download/8.23.0/curl-linux-x86_64-musl-8.23.0.tar.xz | archiwum statycznego curl 8.23.0 (musl, x86_64) wbudowanego w obraz dla urządzenia | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_DOH_URL` | https://1.1.1.1/dns-query | serwer DNS over HTTPS wrappera `curl` w urządzeniu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DEVICE_TOOLS_DIR` | (pusta) | katalog hosta z podkatalogiem `bin` narzędzi dodatkowych, wgrywanych do urządzenia osobnym `adb push` po curl z obrazu (ta sama nazwa zastępuje program z obrazu); obraz bez `/opt/urzadzenie/bin` nie blokuje narzędzi hosta, a brak curl daje uwagę w wyniku startu; pusta wartość albo brak podkatalogu pomija narzędzia dodatkowe | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DISK_GB` | 24 | wolny dysk wymagany na obraz, wzorzec i sesje | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_BASE` | /sdcard/ | katalog, od którego liczą się względne ścieżki pobrania | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_MAX_MATCHES` | 200 | najwyższa liczba trafień wzorca jednej ścieżki | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_DOWNLOAD_PREFIXES` | /sdcard/ /storage/emulated/0/ /data/local/tmp/ | katalogi urządzenia dozwolone dla pobrania, rozdzielone odstępami | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_EXEC_KILL_MARGIN_S` | 5 | margines `timeout -s KILL` ponad limit polecenia | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_GPU_MODE` | swiftshader_indirect | tryb grafiki emulatora | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_HEAP_MB` | 512 | sterta maszyny wirtualnej Androida (`vm.heapSize`) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_IMAGE` | danaco/vm-local-android:2 | obraz stosu budowany lokalnie przy pierwszym starcie; zmiana przepisu wymaga nowego znacznika | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_JAVA_PACKAGE` | openjdk-17-jre-headless | Java dla `sdkmanager`, `apkanalyzer`, `keytool` i bundletool | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LAUNCHER_WAIT_S` | 60 | najdłuższe oczekiwanie na pulpit po starcie systemu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LISTED_MAX` | 50 | najwięcej pozycji wykazów w odpowiedzi `upload` i `get` (pakiety, ścieżki, pominięte pliki) | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LOCALE` | pl-PL | język urządzenia we wzorcu i w specyfikacji AAB | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LOG_LINES` | 15 | liczba wierszy końca dziennika kontenera w błędzie startu emulatora | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LOG_MAX_CHARS` | 400000 | limit znaków dziennika w wyniku | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LOGCAT_LINES` | 500 | liczba wierszy dziennika bez pola `lines` | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LOGCAT_LINES_MAX` | 5000 | największa liczba wierszy dziennika | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_LOGCAT_LINES_MIN` | 10 | najmniejsza liczba wierszy dziennika | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_MAX_COORDINATE` | 8192 | największa współrzędna gestu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_MEMORY_MB` | 4096 | pamięć emulatora (`hw.ramSize`) i wymaganie wobec hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_DEVICE_TOOLS` | /urzadzenie | katalog narzędzi urządzenia w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_EXCHANGE` | /wymiana | katalog wymiany plików w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_SESSION` | /sesja | katalog sesji w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_MOUNT_TEMPLATE` | /wzorzec | katalog wzorca w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_PROBE_COMMAND` | ping -c 1 -W 3 {host} | próba sieci urządzenia; `{host}` to `NETWORK_PROBE_HOST` | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_PROBE_HOST` | example.org | nazwa sprawdzana przez `ping` po połączeniu Wi-Fi | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_WAIT_S` | 60 | najdłuższe oczekiwanie na internet w urządzeniu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_NETWORK_WIFI_COMMAND` | svc wifi enable; cmd wifi connect-network AndroidWifi open | włączenie Wi-Fi emulatora przed próbą sieci | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_PHONE_SCREEN` | 1080x2400@420 | ekran profilu `phone`: szerokość, wysokość, dpi | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_PIDS_LIMIT` | 4096 | limit procesów kontenera | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_POLL_MS` | 1000 | odstęp prób stanu urządzenia i kolejki w milisekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_PROBE_TIMEOUT_S` | 15 | limit jednej próby stanu urządzenia | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_ROOT_ATTEMPTS` | 3 | liczba prób `adb root` | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_ROOT_WAIT_S` | 30 | oczekiwanie na uid 0 po jednej próbie | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_RUN_TIMEOUT_S` | 120 | limit startu kontenera | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SDK_DIR` | puste | SDK hosta podpinane tylko do odczytu w miejscu SDK obrazu; puste oznacza SDK obrazu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SDK_PACKAGES` | platform-tools emulator | pakiety `sdkmanager` poza obrazem systemu, rozdzielone odstępami | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SETTLE_S` | 5 | pauza po `adb root` i restarcie systemu przy budowie wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SHUTDOWN_WAIT_S` | 120 | oczekiwanie na koniec kontenera po wyłączeniu wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SLOTS` | 2 | najwyższa liczba sesji naraz przed ograniczeniem zasobami hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_STEP_TIMEOUT_S` | 120 | limit jednego kroku adb albo środowiska kontenerów | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SWIPE_MS` | 300 | czas gestu przesunięcia | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SYSTEM_IMAGE` | system-images;android-35;google_apis;x86_64 | pakiet obrazu systemu; wyznacza platformę, znacznik i ABI AVD | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_SYSTEM_PACKAGES` | libx11-6 libx11-xcb1 libxext6 libxrender1 libxfixes3 libxi6 libxkbcommon0 libnss3 libdrm2 libgbm1 libpulse0 ca-certificates socat curl unzip xz-utils | pakiety Debiana: biblioteki emulatora bez okna i programy budowy | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_TABLET_SCREEN` | 1600x2560@320 | ekran profilu `tablet` | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_TEMPLATE_BOOT_TIMEOUT_S` | 300 | limit startu systemu przy budowie wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_TIMEZONE` | Europe/Warsaw | strefa czasu urządzenia we wzorcu | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_TYPE_MAX_CHARS` | 500 | najdłuższy tekst akcji `type` | `vm/README.md` |
| `DANACO_VM_LOCAL_ANDROID_UI_MAX_ELEMENTS` | 300 | najwyższa liczba elementów drzewa interfejsu | `vm/README.md` |
| `DANACO_VM_LOCAL_ARCHIVE_MAX_FILES` | 20000 | najwyższa liczba plików jednego przesyłu | `vm/README.md` |
| `DANACO_VM_LOCAL_BIND_ADDRESS` | 127.0.0.1 | adres hosta publikowanych portów | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_CACHE_DIR` | puste | katalog kopii; puste oznacza `$XDG_CACHE_HOME/danaco-programs/catalog` (bez `XDG_CACHE_HOME`: `$HOME/.cache/danaco-programs/catalog`) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_DIR` | /danaco-nexus/danaco-programs/catalog | katalog wzorców na hoście katalogu (i na hoście Code CLI, gdy tam leży) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_HOST` | danaco-nexus | host, z którego kopiowany jest katalog leżący poza hostem Code CLI | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_INTERVAL_S` | 600 | najkrótszy odstęp między kopiami w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_PROGRAM` | rsync | program kopii uruchamiany przez `context.spawn` | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_SHELL` | ssh -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30 | powłoka zdalna programu kopii (opcja `-e`) | `vm/README.md` |
| `DANACO_VM_LOCAL_CATALOG_SYNC_TIMEOUT_S` | 300 | limit czasu kopii w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_CHOWN_COMMAND` | chown -R {id} {mount} | polecenie kontenera pomocniczego oddające pliki kontu Code CLI | `vm/README.md` |
| `DANACO_VM_LOCAL_COMMAND_TIMEOUT_S` | 60 | limit czasu krótkich poleceń środowiska kontenerów i SSH w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_CONTAINER_PREFIX` | danaco-vm | przedrostek nazw kontenerów | `vm/README.md` |
| `DANACO_VM_LOCAL_CPU_SHARE_PCT` | 75 | udział wątków hosta przydzielany maszynie, w procentach | `vm/README.md` |
| `DANACO_VM_LOCAL_DOCKER_HOST_ID` | {uid}:{gid} | konto procesów kontenera linux i kontenerów pomocniczych w docker, pod którym pliki w katalogach hosta należą do konta Code CLI | `vm/README.md` |
| `DANACO_VM_LOCAL_DOCKER_KVM_ARGS` | --group-add {kvm_gid} | argumenty dostępu do KVM w docker; `{kvm_gid}` to grupa urządzenia KVM | `vm/README.md` |
| `DANACO_VM_LOCAL_DOWNLOAD_MAX_PATHS` | 50 | najwyższa liczba ścieżek jednego `Get` | `vm/README.md` |
| `DANACO_VM_LOCAL_ERROR_CODE` | 1 | kod wyjścia operacji odrzuconej przez stos | `vm/README.md` |
| `DANACO_VM_LOCAL_ERROR_TAIL_CHARS` | 300 | długość końca komunikatu procesu w opisie błędu | `vm/README.md` |
| `DANACO_VM_LOCAL_HELPER_MOUNT` | /cel | punkt podpięcia katalogu hosta w kontenerach pomocniczych | `vm/README.md` |
| `DANACO_VM_LOCAL_KVM_DEVICE` | /dev/kvm | urządzenie KVM sprawdzane do odczytu i zapisu i przekazywane kontenerom | `vm/README.md` |
| `DANACO_VM_LOCAL_LABEL_PREFIX` | pl.danaco.vm | przedrostek etykiet kontenerów | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_COMMAND_MAX_CHARS` | 64000 | najdłuższe polecenie `VmLinuxExec` w znakach | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_CONSOLE_FILE` | konsola.log | plik konsoli szeregowej maszyny w katalogu sesji | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_DESCRIBE_COMMAND` | . /etc/os-release; echo "$PRETTY_NAME"; nproc; free -g \| awk '/Mem/{print $2}' | polecenie opisu systemu po starcie (nazwa, wątki, pamięć w GB) | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_DISK_FILE` | dysk.qcow2 | plik dysku wzorca i warstwy sesji maszyny linux | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_DISK_GB` | 40 | rozmiar dysku wzorca (cienki) | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_DOWNLOAD_TIMEOUT_S` | 3600 | limit czasu pobrania pliku sum i obrazu | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_FORWARD_PORT` | 2222 | port kontenera przekierowany do SSH maszyny | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_GUEST_SSH_PORT` | 22 | port SSH w maszynie | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_HOSTNAME` | srodowisko-linux | nazwa hosta maszyny | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_IMAGE` | docker.io/dockurr/windows@sha256:0cff9eb0e7aee9953e55bc682852ca4fdca233145a58ae1ec94f0b0c01a2ed30 | obraz kontenera z QEMU i `qemu-img` (ten sam obraz co maszyny Windows Danaco) | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_KILL_MARGIN_S` | 5 | zapas `timeout -s KILL` w maszynie ponad limit polecenia | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_LOCALE` | pl_PL.UTF-8 | ustawienia regionalne maszyny | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_MAX_CPUS` | 16 | najwyższy przydział vCPU maszyny linux | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_MAX_MEMORY_MB` | 16384 | najwyższy przydział pamięci maszyny linux w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_MIN_CPUS` | 2 | wymagana liczba wątków procesora hosta i najmniejszy przydział vCPU | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_MIN_DISK_GB` | 20 | wymagane wolne miejsce katalogu stanu w GB | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_MIN_MEMORY_MB` | 2048 | wymagana pamięć hosta i najmniejszy przydział pamięci maszyny w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_PACKAGES` | build-essential git curl wget ca-certificates python3 python3-venv python3-pip pipx unzip zip xz-utils zstd file rsync pkg-config cmake ninja-build jq patch quilt devscripts debhelper fakeroot strace gdb locales clang libgtk-3-dev libgtk-4-dev libglib2.0-dev qt6-base-dev qt6-base-dev-tools desktop-file-utils librsvg2-bin imagemagick dh-make lintian flatpak flatpak-builder appstream podman buildah uidmap slirp4netns fuse-overlayfs fuse3 libfuse2t64 libssl-dev zlib1g-dev sqlite3 libsqlite3-dev nodejs npm rustc cargo openjdk-21-jdk-headless maven golang-go | pakiety wzorca rozdzielone odstępem: narzędzia budowy, biblioteki GTK i Qt, pakowanie deb i Flatpak, kontenery bez demona, Node, Rust, JDK, Go | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_PID_FILE` | /tmp/.danaco-exec-{id}.pid | plik numeru grupy procesów polecenia w maszynie | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_POWEROFF_TIMEOUT_S` | 120 | limit wyłączenia maszyny wzorca po cloud-init | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_PROGRAMS_DIR` | /home/danaco/programy | katalog programów maszyny | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_QEMU_ARGS` | -machine q35,accel=kvm -cpu host -smp {cpus} -m {memory_mb}M -device virtio-balloon-pci,free-page-reporting=on -drive file={disk},if=virtio,discard=unmap,detect-zeroes=unmap -nic user,model=virtio-net-pci{network} -object rng-random,id=los,filename=/dev/urandom -device virtio-rng-pci,rng=los -display none -monitor none -serial file:{console} | argumenty QEMU; pola: przydział, dysk, przekierowanie SSH, plik konsoli | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_QEMU_IMG_PROGRAM` | qemu-img | program `qemu-img` w obrazie stosu linux | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_QEMU_PROGRAM` | qemu-system-x86_64 | program QEMU w obrazie | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_RUN_ARGS` | --cap-drop ALL --security-opt no-new-privileges --pids-limit 512 | dodatkowe argumenty kontenera maszyny i budowy wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SEED_COMMAND` | python3 -m http.server {port} --bind 127.0.0.1 | serwer danych cloud-init NoCloud w kontenerze budowy | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SEED_PORT` | 8123 | port serwera danych cloud-init | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SEED_SMBIOS` | type=1,serial=ds=nocloud;s=http://10.0.2.2:{port}/ | wpis SMBIOS wskazujący dane cloud-init | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SESSION_MOUNT` | /sesja | punkt podpięcia katalogu sesji w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SOURCE_CHECKSUMS` | SHA512SUMS | plik sum SHA-512 obrazów | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SOURCE_IMAGE` | debian-13-genericcloud-amd64.qcow2 | plik obrazu chmurowego | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_SOURCE_URL` | https://cloud.debian.org/images/cloud/trixie/latest/ | adres obrazów chmurowych Debiana 13 | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_START_S` | 180 | najdłuższy czas do odpowiedzi SSH maszyny linux po starcie w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_MOUNT` | /wzorzec | punkt podpięcia wzorca w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_POLL_S` | 5 | odstęp sprawdzania końca cloud-init | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_TEMPLATE_TIMEOUT_S` | 1800 | najdłuższa budowa wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_TIMEZONE` | Europe/Warsaw | strefa czasowa maszyny | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_TRANSFER_FILE` | /tmp/.danaco-transfer-{id}.tar.gz | plik tymczasowy archiwum przesyłu w maszynie (wysyłka i pobranie przez scp) | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_USER` | danaco | konto w maszynie | `vm/README.md` |
| `DANACO_VM_LOCAL_LINUX_WORK_DIR` | /home/danaco/praca | katalog pracy maszyny linux | `vm/README.md` |
| `DANACO_VM_LOCAL_MEMORY_SHARE_PCT` | 50 | udział pamięci hosta przydzielany maszynie, w procentach | `vm/README.md` |
| `DANACO_VM_LOCAL_NAME_MAX_CHARS` | 40 | najdłuższa część nazwy kontenera z sesji i z profilu | `vm/README.md` |
| `DANACO_VM_LOCAL_PODMAN_HOST_ID` | 0:0 | to samo dla podman bez uprawnień administratora (konto `root` kontenera to konto Code CLI) | `vm/README.md` |
| `DANACO_VM_LOCAL_PODMAN_KVM_ARGS` | --group-add keep-groups | argumenty dostępu do KVM w podman | `vm/README.md` |
| `DANACO_VM_LOCAL_PULL_TIMEOUT_S` | 1800 | limit czasu pobrania obrazu kontenera w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_PURGE_COMMAND` | find {mount} -mindepth 1 -delete | polecenie kontenera pomocniczego usuwające pliki zapisane przez konto `root` | `vm/README.md` |
| `DANACO_VM_LOCAL_READY_INTERVAL_S` | 2 | odstęp prób gotowości maszyny w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_RESULTS_MAX_MB` | 2048 | największy łączny rozmiar plików `Get` | `vm/README.md` |
| `DANACO_VM_LOCAL_RUNTIME` | auto | środowisko kontenerów: `auto`, `docker` albo `podman`; inna wartość działa jak `auto` | `vm/README.md` |
| `DANACO_VM_LOCAL_RUNTIME_ORDER` | docker podman | kolejność prób przy `auto`, rodzaje rozdzielone odstępem | `vm/README.md` |
| `DANACO_VM_LOCAL_RUNTIME_PROBE_TIMEOUT_S` | 15 | limit czasu próby `<program> info` w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_RUNTIME_PROBE_TTL_S` | 300 | czas ważności udanej próby `info` w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_SCP_PROGRAM` | scp | program kopii plików między hostem a maszyną linux (archiwum przesyłu z pliku do pliku) | `vm/README.md` |
| `DANACO_VM_LOCAL_SLOTS` | 2 | najwyższa liczba działających sesji jednego środowiska na hoście | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_ALIVE_INTERVAL_S` | 30 | `ServerAliveInterval` SSH w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_CONNECT_TIMEOUT_S` | 10 | `ConnectTimeout` SSH w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_KEY_COMMENT` | danaco-code@{host} | komentarz klucza; `{host}` to nazwa hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_KEY_FILE` | ssh/id_ed25519 | plik klucza hosta względem katalogu stanu | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_KEYGEN_PROGRAM` | ssh-keygen | program tworzący klucz hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_PROBE_TIMEOUT_S` | 15 | limit jednej próby gotowości SSH w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_SSH_PROGRAM` | ssh | program SSH hosta | `vm/README.md` |
| `DANACO_VM_LOCAL_STORAGE_DIR` | puste | katalog stanu; puste oznacza `$XDG_DATA_HOME/danaco-code/vm` (bez `XDG_DATA_HOME`: `$HOME/.local/share/danaco-code/vm`) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BASE_IMAGE` | docker.io/library/debian:13@sha256:9c6e381421d0f48d1b8133e573f33c185ee16cbf505eda9c4a8a4791b25ea8a6 | obraz bazowy pliku budowy przypięty skrótem indeksu (odczyt API Docker Hub 2026-11-20); `apt-get update` i `npm install -g` nadal biorą najnowsze wersje pakietów | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BROWSER` | chromium | przeglądarka narzędzia kompozycji i zrzutów stron arkusza | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_BUILD_TIMEOUT_S` | 7200 | limit czasu budowy obrazu w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_COPY_MAX_MB` | 1024 | największa kompozycja kopiowana z projektu w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_PORT` | 3002 | port podglądu `hyperframes preview` w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_TOOL` | hyperframes-studio | narzędzie, dla którego kompozycja HyperFrames projektu jest kopiowana do katalogu pracy | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_COMPOSITION_TOOL_PATH` | /usr/local/bin/hyperframes-studio | ścieżka narzędzia kompozycji w obrazie | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_CPUS` | 0 | limit procesorów kontenera sesji (0 bez limitu) | `vm/README.md` |
| `DANACO_VM_LOCAL_STUDIO_DISPLAY` | :1 | numer ekranu X sesji | `vm/README.md` |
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
| `DANACO_VM_LOCAL_UPLOAD_MAX_MB` | 2048 | największy łączny rozmiar plików `Upload` | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_COORDINATE_MAX` | 8192 | najwyższa współrzędna akcji `move` i `click` (najwyżej 65535) | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_KEY_PARTS_MAX` | 4 | najwyższa liczba członów kombinacji klawiszy | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_MAX_ACTIONS` | 100 | najwyższa liczba akcji jednej serii `vncInput` | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_PASTE_MAX_CHARS` | 20000 | najdłuższy tekst akcji `paste` w znakach | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_PAUSE_MAX_S` | 30 | najdłuższa akcja `pause` w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_SCREEN_SIDE_MAX` | 8192 | najdłuższy bok ekranu serwera w pikselach (granica pamięci bufora ekranu) | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_SERVER_TEXT_MAX_BYTES` | 200 | najdłuższy tekst serwera (powód odmowy, nazwa ekranu) przenoszony do wyniku w bajtach; nadwyżka jest pomijana | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_SHARED` | włączona | flaga współdzielenia w `ClientInit`: włączona zostawia połączenia innych widzów (podgląd noVNC), wyłączona prosi serwer o ich rozłączenie | `vm/README.md` |
| `DANACO_VM_LOCAL_VNC_TYPE_MAX_CHARS` | 500 | najdłuższy tekst akcji `type` w znakach | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_AUTHORIZED_KEYS_FILE` | C:\ProgramData\ssh\administrators_authorized_keys | plik kluczy administratorów OpenSSH wpisywany przez skrypt OEM | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_BALLOON_MIN_MB` | 4096 | najmniejsza pamięć Windows przy ściskaniu balonem | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_CLIPBOARD_WAIT_S` | 10 | najdłuższe oczekiwanie na schowek pulpitu przed wklejeniem | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_COMMAND_MAX_CHARS` | 16000 | najdłuższe polecenie `VmWindowsExec` w znakach | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_DESKTOP_WAIT_S` | 90 | najdłuższe oczekiwanie na pulpit po odpowiedzi SSH | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_DISK_FILE` | data.qcow2 | plik dysku wzorca i warstwy sesji maszyny windows | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_ENV` | VERSION=11e REGION=pl-PL KEYBOARD=pl-PL RAM_CHECK=N DISK_FMT=qcow2 USER_PORTS=22 BALLOONING=Y BALLOONING_RAM_THRESHOLD=70 BALLOONING_RAM_THRESHOLD_HARD=85 | zmienne dockur rozdzielone odstępem | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_IMAGE` | docker.io/dockurr/windows@sha256:0cff9eb0e7aee9953e55bc682852ca4fdca233145a58ae1ec94f0b0c01a2ed30 | obraz dockur z Windows i `qemu-img` | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_MAX_CPUS` | 16 | najwyższy przydział vCPU maszyny windows | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_MAX_MEMORY_MB` | 32768 | najwyższy przydział pamięci maszyny windows w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_MIN_CPUS` | 2 | wymagana liczba wątków procesora hosta i najmniejszy przydział vCPU | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_MIN_DISK_GB` | 64 | wymagane wolne miejsce katalogu stanu w GB | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_MIN_MEMORY_MB` | 4096 | wymagana pamięć hosta i najmniejszy przydział pamięci maszyny w MB | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_OEM_MOUNT` | /oem | punkt podpięcia skryptu pierwszego logowania | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_OUTPUT_WIDTH` | 4096 | szerokość wierszy wyjścia PowerShell | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_PASSWORD_BYTES` | 18 | liczba losowych bajtów hasła konta | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_PREVIEW_URL` | http://{host}:{port}/?autoconnect=1&resize=scale&password={password} | adres podglądu noVNC z hasłem VNC sesji | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_QEMU_IMG_PROGRAM` | qemu-img | program `qemu-img` w obrazie dockur | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_RDP_PORT` | 3389 | port RDP kontenera (TCP i UDP) | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_RESOURCE_ENV` | RAM_SIZE={memory_gb}G CPU_CORES={cpus} BALLOONING_MIN_MEM={balloon_gb}G | zmienne dockur z przydziału zasobów | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_RUN_ARGS` | --device /dev/net/tun --cap-add NET_ADMIN --stop-timeout 120 | dodatkowe argumenty kontenera | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_SHARE` | \\host.lan\Data | udział katalogu wymiany widziany w Windows | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_SHARED_MOUNT` | /shared | punkt podpięcia katalogu wymiany | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_SSH_PORT` | 22 | port SSH kontenera | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_SSH_SHELL` | C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe | powłoka OpenSSH ustawiana przez skrypt OEM | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_START_S` | 300 | najdłuższy czas do odpowiedzi SSH maszyny windows po starcie w sekundach | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_STATE_FILES` | windows.base windows.boot windows.mac windows.rom windows.vars windows.ver | pliki stanu dockur kopiowane z wzorca do sesji | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_STOP_GRACE_S` | 180 | czas zamknięcia ACPI po instalacji wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_STORAGE_MOUNT` | /storage | punkt podpięcia dysku sesji w kontenerze dockur | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_MOUNT` | /wzorzec | punkt podpięcia wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_POLL_S` | 30 | odstęp sprawdzania końca instalacji i notatek postępu | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_TEMPLATE_TIMEOUT_S` | 7200 | najdłuższa instalacja wzorca | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_TIMEOUT_CLEANUP_COMMAND` | dotnet build-server shutdown 2>$null \| Out-Null | polecenie dopisywane do sprzątania po przekroczeniu czasu polecenia | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_USER` | danaco | konto Windows (pole `USERNAME` pliku konta i konto SSH) | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_ARGUMENTS` | -object secret,id=danaco-vnc,file={file} | zmienna `ARGUMENTS` dockur przy haśle VNC; `{file}` to plik hasła w kontenerze | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_DISPLAY` | vnc=:0,websocket=unix:/run/shm/vnc-ws.sock,password-secret=danaco-vnc | zmienna `DISPLAY` dockur przy haśle VNC (gniazdo WebSocket podglądu `qemux/qemu` 7.48) | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_PASSWORD_CHARS` | 0 | długość losowego hasła VNC sesji (uwierzytelnienie VNC typu 2 używa najwyżej 8 znaków); 0 wyłącza hasło; domyślnie 0 do próby na żywo z kontenerem dockur, po udanej próbie 8 | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_PORT` | 5900 | port ekranu VNC kontenera | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_SECRET_FILE` | vnc.secret | plik hasła VNC (0600) w katalogu dysku sesji, w kontenerze pod `STORAGE_MOUNT` | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_VNC_TIMEOUT_S` | 60 | limit czasu połączenia VNC | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_WEB_PORT` | 8006 | port podglądu ekranu w przeglądarce | `vm/README.md` |
| `DANACO_VM_LOCAL_WINDOWS_WORK_DIR` | C:\praca | katalog pracy maszyny windows | `vm/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
