<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/remote-machines.md -->
<!-- Responsibility:   Documents remote-machines.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Praca użytkownika zdalnego w maszynie wirtualnej

Usługa zdalna nie uruchamia programów na swoim serwerze. Programy Danaco działają w maszynach wirtualnych Danaco, a usługa korzysta z
mechanizmu maszyn, który już istnieje w tym repozytorium i w brokerze maszyn. Ten dokument opisuje ten mechanizm oraz przebieg pracy
użytkownika zdalnego.

## Istniejący mechanizm maszyn

1. Program Vm (`vm/danaco_vm/pools.py`) udostępnia narzędzia `Vm<Pula><Operacja>`. Każde z nich wywołuje polecenie
   `danaco-vm [--zadanie ID] <pula> <operacja> ...` (funkcja `run_vm`). Nazwy operacji i flag polecenia zebrano w `vm/danaco_vm/legacy_names.py`
   (`stan`, `start`, `stop`, `shell`, `ssh`, `przeslij`, `pobierz` i pozostałe).
2. Polecenie `danaco-vm` jest klientem brokera maszyn (usługa `danaco-vm-broker`). Operacja `przeslij <katalog>` pakuje katalog z dysku, na którym
   działa klient, do archiwum bez dowiązań i wysyła go przez gniazdo brokera do katalogu pracy maszyny. Operacja `pobierz <ścieżki> --do <katalog>`
   pobiera pliki z katalogu pracy maszyny i rozpakowuje je do katalogu na dysku klienta, odrzucając dowiązania i ścieżki wychodzące poza katalog.
3. Broker prowadzi strefy (pule) z jednym wzorcem tylko do odczytu i gniazdami. Sesja startuje z czystego wzorca na warstwie różnicowej, a
   operacja `stop` usuwa warstwę i katalog wymiany sesji, więc maszyna wraca do stanu pierwotnego. W strefach Linux, Windows i Android sesja jest
   maszyną wirtualną albo emulatorem, a w strefie Design Studio piaskownicą z ekranem.
4. Broker rozpoznaje rolę wywołującego po koncie systemowym (dane z jądra), a nie po treści żądania. Kolejka ma priorytety, a limity gniazd, długości
   sesji i bezczynności zależą od roli. Rola `zdalne` jest przewidziana dla użytkowników zdalnych: priorytet 3, jedno gniazdo w strefie, sesja do jednej
   godziny, bezczynność do 15 minut (wykaz `VmCatalog`, pole `role_limits`). Zasada „jeden zgłaszający, czyli konto i zadanie, ma jedną sesję w strefie”
   pozwala prowadzić osobne sesje flagą `--zadanie`.

Usługa zdalna dokłada do tego mechanizmu trzy rzeczy: wymusza nazwę zadania wyliczoną z użytkownika, tłumaczy ścieżki transferu plików na katalogi
pośrednie serwera i pilnuje limitów użytkownika. Nie zmienia zachowania brokera ani programu Vm.

## Nazwa zadania użytkownika

Nazwa zadania ma postać `<przedrostek>-<skrót użytkownika>[-<przyrostek>]`. Przedrostek pochodzi z konfiguracji (`vm_job_prefix`, domyślnie `zdalne`),
skrót to 12 pierwszych znaków szesnastkowych skrótu SHA-256 identyfikatora użytkownika, a przyrostek to opcjonalne pole `job` narzędzia po usunięciu
wszystkich znaków poza małymi literami, cyframi i myślnikiem (najwyżej 24 znaki). Model nie wpływa więc na część nazwy odróżniającą użytkowników:
dwaj użytkownicy mają różne zadania, a przez to różne sesje maszyn. Zadania uruchomień `ProgramsRun` dostają dodatkowo losowy przyrostek jednego uruchomienia.

## Przebieg: ProgramsRun (jedno wywołanie)

Narzędzie `ProgramsRun` wykonuje w jednym wywołaniu cały przebieg w maszynie Linux. Danaco Code CLI przed wywołaniem otwiera transfer plików, wysyła
pliki użytkownika i po wywołaniu pobiera wyniki oraz zamyka transfer (`docs/architecture/remote-file-transfer.md`).

1. Usługa sprawdza polecenie względem przydziału programów profilu, ścieżki `files` i `results_dir` względem transferów użytkownika, dzienny limit czasu
   i limit równoczesnych uruchomień.
2. `danaco-vm --zadanie <zadanie> linux start --czekaj <vm_wait_s>`: sesja z czystego wzorca; przy zajętych gniazdach polecenie czeka w kolejce.
3. `danaco-vm --zadanie <zadanie> linux przeslij <katalog transferu>/stage`: pliki wejściowe użytkownika trafiają do katalogu pracy maszyny w podkatalog `in`.
4. `danaco-vm --zadanie <zadanie> linux shell <skrypt> --czas <limit>`: skrypt tworzy katalogi `in` i `out`, ustawia `INPUT_DIR` i `OUTPUT_DIR`, przechodzi do
   `out` i wykonuje polecenie użytkownika pod `timeout`. Kod wyjścia 124 oznacza przekroczenie czasu.
5. `danaco-vm --zadanie <zadanie> linux pobierz out --do <katalog transferu>/fetch`: zawartość `out` trafia do katalogu tymczasowego, z którego usługa
   po usunięciu dowiązań i plików specjalnych przenosi ją do katalogu wyników transferu. Pobieranie następuje także wtedy, gdy polecenie zakończyło się błędem.
6. `danaco-vm --zadanie <zadanie> linux stop`: sesja kończy się, a maszyna wraca do stanu pierwotnego. Krok wykonuje się zawsze, gdy sesja została uruchomiona.
7. Usługa zapisuje zużycie użytkownika, buduje wynik zgodny ze schematem `ProgramsRun` i zwraca go klientowi. Klient pobiera pliki wynikowe i zamyka transfer.

Wywołanie bez `results_dir` i bez plików nie zachowuje wyników: usługa pomija krok 5 i zwraca samo wyjście polecenia.

## Przebieg: praca interaktywna narzędziami Vm

Do pracy w wielu krokach, na maszynach Windows, Android i Design Studio oraz do pracy z rootem służą narzędzia `Vm<Pula><Operacja>`. Zalecana
kolejność jest taka sama jak w skillu `maszyny-wirtualne`: `Status`, `Start`, `Upload`, praca narzędziem `Exec`, `Get` wyników i `Stop`. Pole
`source_dir` narzędzia `Upload` wskazuje katalog wejściowy (`inputDir`) otwartego transferu, a pole `target_dir` narzędzia `Get` katalog wyników
(`resultsDir`) tego samego transferu. W Design Studio pole `project` narzędzia `Start` wskazuje katalog wejściowy transferu z projektem.
Wyniki należy pobrać przed `Stop`, ponieważ zatrzymanie sesji usuwa wszystkie dane maszyny.

## Zakres i ograniczenia

- `ProgramsRun` korzysta wyłącznie z maszyny Linux, ponieważ programy katalogu są poleceniami powłoki bash. Pozostałe pule obsługują narzędzia Vm.
- Rolę `zdalne` w brokerze musi mieć konto, jako które działa usługa. Mapowanie konta na rolę i limity roli leżą w konfiguracji brokera, a nie usługi.
- Strefy Design Studio wymagają w konfiguracji brokera katalogu projektów dozwolonego dla roli `zdalne`, który obejmuje katalog przekazywania plików usługi.
- Pliki wejściowe przechodzą przez katalog pośredni serwera, ponieważ klient `danaco-vm` czyta i zapisuje katalogi na dysku, na którym działa.
  Katalog istnieje tylko do zamknięcia transferu (`docs/architecture/remote-file-transfer.md`).

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
