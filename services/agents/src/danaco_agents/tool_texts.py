# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/agents/src/danaco_agents/tool_texts.py
# Responsibility:   Holds the description texts of the Agents program: server instructions and the descriptions of AgentStart, AgentResult, AgentSend, AgentStop and AgentList.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Opisy narzędzi programu Agents i instrukcje serwera.

Teksty zawierają pola `{start}`, `{result}`, `{send}`, `{stop}` i `{list}`, które moduł `tools` wypełnia nazwami narzędzi."""
from __future__ import annotations

INSTRUCTIONS = (
    "Narzędzia uruchamiają agentów w tle jako osobne procesy Danaco Code CLI, niezależnie od tej sesji. Agent w tle nie widzi "
    "rozmowy: zadanie musi podać pełny zakres, zakazy i oczekiwany wynik. Gdy agent zakończy turę, zawiedzie albo poprosi "
    "o decyzję, bezczynna sesja zostanie wybudzona zdarzeniem systemowym „[danaco-agent] #N … — odbierz {result} N” (w trakcie "
    "tury zdarzenie przyjdzie przy najbliższym narzędziu); nie jest to wiadomość Danaco Official. Wynik odbiera {result}, "
    "decyzję przekazuje {send}, wykaz agentów sesji daje {list}. Danaco Official widzi agentów poleceniem /team-agents-list, "
    "ich przebieg poleceniem /team-agents-preview i może do nich pisać (/team-agents-write). Agent w tle nie uruchamia "
    "kolejnych agentów. Na serwerze może pracować najwyżej 1000 agentów w tle łącznie.")

START_TEXT = """Uruchamia agenta w tle jako osobny proces Danaco Code CLI na koncie tej sesji; agent nie widzi rozmowy; zwraca numer agenta.

# Instrukcje
- task musi być samowystarczalne: cel, zakres, zakazy, ścieżki bezwzględne i oczekiwany wynik.
- Narzędzie obsługuje pracę niezależną, równoległą albo długą, której wynik nie jest potrzebny w bieżącym kroku.
- Wynik zawiera numer agenta, typ, model, katalog roboczy i zakres zapisu. Po zakończeniu tury przychodzi zdarzenie systemowe „[danaco-agent] #N”; wynik zwraca {result}.
- Typy: ogolny (odczyt, zmiany, powłoka), rozpoznanie (odczyt bez zmian), wykonawca (wydzielona część zadania do końca), weryfikator (sprawdzenie wyniku bez zmian), orkiestrator (prowadzi we własnej sesji podagentów i przepływy pracy); pozostała wartość enum tworzy plan bez zmian plików.
- `role` ustawia wartości domyślne roli; `write_scope` to jedyne katalogi zapisu agenta, rozłączne z zakresami pracujących agentów; `worktree` daje osobne drzewo git na osobnej gałęzi.

NIE należy używać do krótkiego odczytu ani jednego polecenia; służą do tego `Read` i `Bash`. NIE należy używać do pracy wymagającej kontekstu rozmowy. Agent główny prowadzi najwyżej 100 jednocześnie pracujących podagentów, podagent najwyżej 10 własnych, a podagent podagenta nie uruchamia kolejnych; na serwerze pracuje łącznie najwyżej 1000 agentów w tle.

Przykład: task „Sprawdź testy w /ścieżka/projekt; nie zmieniaj plików; wynik zapisz w /ścieżka/raport.md”, type „rozpoznanie”."""

RESULT_TEXT = """Zwraca stan i wynik agenta w tle tej sesji; wynik jest skrócony do 40 wierszy i 4000 znaków, pełny leży w pliku.

# Instrukcje
- Należy użyć po zdarzeniu „[danaco-agent] #N” albo przed decyzją zależną od wyniku agenta.
- `wait_s` czeka do końca bieżącej tury agenta, najwyżej 3 s (większa wartość jest skracana do 3 s).
- `full` równe true zwraca wynik do granicy wyniku narzędzia; całość leży w pliku z pola `resultPath`.

NIE należy odpytywać cyklicznie; zdarzenie o końcu tury przychodzi samo. NIE należy używać do wykazu agentów; służy do tego {list}.

Przykłady: number 3; number 3, wait_s 3."""

SEND_TEXT = """Przesyła wiadomość agentowi w tle tej sesji: działający dostaje ją przy najbliższym kroku, zakończony zostaje wznowiony.

# Instrukcje
- Należy użyć do decyzji, o którą agent prosi, korekty zadania albo kolejnego etapu tej samej pracy.
- Wznowienie zakończonego agenta działa w tej samej sesji Code CLI (`--resume`) i zachowuje jego kontekst.
- Wynik zawiera stan agenta i informację, czy wiadomość czeka na krok, czy wznowiła agenta.

NIE należy używać do nowej, niezależnej pracy; służy do tego {start}.

Przykład: number 3, text „Zastosuj wariant B i zakończ raportem.”"""

STOP_TEXT = """Zatrzymuje agenta w tle tej sesji: kończy proces agenta i zachowuje sesję do wznowienia.

# Instrukcje
- Należy użyć, gdy praca agenta jest zbędna, wykracza poza zadanie albo przekracza budżet.
- Zatrzymanego agenta wznawia {send}; ponowne zatrzymanie zwraca ten sam stan.

NIE należy zatrzymywać agenta, aby odczytać wynik; służy do tego {result}.

Przykład: number 3."""

LIST_TEXT = """Zwraca wykaz agentów w tle uruchomionych przez tę sesję: numer, stan, cel, typ, model, czas, koszt i plik wyniku.

# Instrukcje
- Należy użyć po wznowieniu sesji, przed uruchomieniem kolejnego agenta (zakresy zapisu) albo gdy numer agenta jest nieznany.
- `state` filtruje wykaz: all, working, finished (gotowy albo zakończony), failed albo stopped.

NIE należy używać do wyniku jednego agenta; służy do tego {result}.

Przykłady: bez argumentów; state „working”."""


# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
