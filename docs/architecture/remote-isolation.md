<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/architecture/remote-isolation.md -->
<!-- Responsibility:   Documents remote-isolation.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Izolacja użytkowników zdalnych

Użytkownik zdalny nie dostaje dostępu do dysku ani do powłoki serwera i nie widzi plików innych użytkowników. Izolację tworzą cztery warstwy.

## Warstwa 1: wykaz narzędzi

Wykaz narzędzi zawiera wyłącznie narzędzia programów i maszyn (`docs/architecture/remote-service.md`). Nie istnieje narzędzie odczytu ani zapisu pliku serwera, powłoki,
git, agenta ani zadania. Wzorzec nazw dozwolonych narzędzi jest sprawdzany przy budowie rejestru, a wywołanie nazwy spoza rejestru kończy się błędem.
Testy `test_tool_list_contains_only_program_and_machine_tools` i `test_unknown_and_forbidden_tools_are_rejected` sprawdzają oba warunki.

## Warstwa 2: maszyna wirtualna zamiast piaskownicy na serwerze

Programy działają w maszynie wirtualnej Danaco, a nie na serwerze usługi. Uzasadnienie wyboru mechanizmu:

- Maszyny Danaco już istnieją i spełniają założenie: sesja startuje z czystego wzorca, ma własny dysk i własne jądro albo własną przestrzeń nazw, a
  po `stop` znika razem z danymi. Piaskownica budowana w usłudze (na przykład bubblewrap albo kontener na serwerze) dublowałaby ten mechanizm i
  wymagałaby własnych limitów pamięci, procesora i dysku, które broker maszyn już egzekwuje.
- Granica maszyny wirtualnej jest twardsza niż granica przestrzeni nazw na wspólnym jądrze serwera. Polecenie użytkownika wykonuje się z uprawnieniami
  administratora w maszynie (zasada brokera), co byłoby niedopuszczalne w piaskownicy na jądrze serwera.
- Broker maszyn ustala rolę wywołującego z jądra, ogranicza liczbę gniazd roli, czas sesji i bezczynność oraz zapisuje dziennik operacji, więc limity
  zasobów maszyn nie zależą od kodu tej usługi.
- Strefa Design Studio sama jest piaskownicą bubblewrap prowadzoną przez broker, bez sieci i z projektem tylko do odczytu. Usługa korzysta z niej przez
  te same narzędzia Vm.

## Warstwa 3: zadanie wyliczone z użytkownika

Usługa wymusza nazwę zadania maszyny (`docs/architecture/remote-machines.md`). Użytkownik nie może wskazać sesji innego użytkownika, bo część nazwy wynika ze skrótu
jego tożsamości przekazanej przez bramę, a pole `job` narzędzi jest filtrowane do małych liter, cyfr i myślnika. Operacje na maszynie dotyczą tylko
sesji zgłaszającego (zasada brokera). Test `test_machine_tools_use_a_job_derived_from_the_user_and_return_to_the_pristine_state` sprawdza, że dwaj
użytkownicy mają osobne sesje i że wrogi tekst w polu `job` nie zmienia nazwy zadania poza dozwolone znaki.

## Warstwa 4: ścieżki tylko z transferu użytkownika

Jedyne ścieżki dysku serwera, których dotykają narzędzia, to katalogi transferu otwartego przez tego samego użytkownika.

- Pola `files`, `results_dir`, `source_dir`, `target_dir` i `project` przyjmują wyłącznie ścieżki w postaci `/transfers/<id>/input[/<ścieżka>]` albo
  `/transfers/<id>/results[/<ścieżka>]`. Ścieżka dysku serwera, ścieżka z `..`, ścieżka cudzego transferu i ścieżka niewłaściwego rodzaju (na przykład
  katalog wyników w polu wejściowym) kończą wywołanie odmową bez uruchomienia maszyny.
- Identyfikator transferu jest losowy (24 znaki, 144 bity losowości), a użytkownik, który go otworzył, jest zapisany w pamięci usługi.
  Cudzy i nieistniejący identyfikator dają ten sam błąd 404.
- Składniki ścieżek plików są sprawdzane (puste, `.`, `..`, znak zerowy, znaki sterujące, ukośnik wsteczny, zakodowany ukośnik, składnik dłuższy niż
  255 bajtów, ścieżka głębsza niż 32 poziomy). Operacje na plikach przechodzą po katalogach deskryptorami z flagą `O_NOFOLLOW`, więc dowiązanie
  symboliczne w dowolnym miejscu ścieżki kończy się odrzuceniem. Usługa sama nie tworzy dowiązań, a dowiązania i pliki specjalne w wynikach pobranych z
  maszyny są usuwane przed udostępnieniem wyników.
- Limity: rozmiar pojedynczego pliku, rozmiar transferu, liczba pozycji transferu, rozmiar wyników i liczba otwartych transferów użytkownika
  (`docs/architecture/remote-file-transfer.md`).

Testy `test_paths_leaving_the_transfer_directory_are_rejected`, `test_symbolic_links_are_never_followed`,
`test_links_created_inside_the_machine_are_dropped_from_the_results`, `test_run_refuses_server_paths_and_foreign_transfers` i
`test_machine_tools_refuse_server_paths_and_foreign_transfers` sprawdzają te zasady.

## Uwierzytelnianie

Usługa przyjmuje wyłącznie żądania z poprawnym kluczem usługi (`docs/architecture/remote-service.md`). Klucz leży w pliku odczytywanym przy starcie i nie trafia do
dziennika, do środowiska poleceń ani do odpowiedzi.

## Granice zaufania

Treść pobierana z maszyny jest niezaufana. Archiwa wyników rozpakowuje klient `danaco-vm`, który odrzuca dowiązania i ścieżki wychodzące poza katalog
docelowy, a usługa po pobraniu jeszcze raz usuwa dowiązania i pliki specjalne z katalogu wyników. Wyniki nie trafiają do dziennika usługi.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
