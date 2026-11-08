<!-- Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official -->
# Danaco Session

Program raportu i pulpitu sesji serwera Danaco: `Report` (raport sesji składany z dziennika aktywności, zadań i wpisów ręcznych) oraz
`Status` (pulpit sesji w jednym wywołaniu: zadania, zadania w tle, agenci, ostatnie zdarzenia, katalog wyników, ostrzeżenia).

## Co widzi operator

- Plik `report.md` w katalogu raportów sesji i w `$DANACO_SESSION` (autosave `render` oraz eksport `md`).
- Zdarzenia podglądu `report` przy `Report` (`render`, `export`) i przy `Status`.
- Zasób `danaco://session/status` w Markdown (moduł `danaco_session.status`, deklarowany w `ProgramInfo.status_renderer`) i powiadomienia
  o zasobie `danaco://session/report.md`.

## Zależności

Program importuje wyłącznie `danaco_core` i własny pakiet. Stan zadań czyta z plików magazynu programu Tasks (`taskfiles.py`), a pulpit
`Status` składa z `danaco_core.session_summary.build`, który sekcje zadań, zadań w tle i agentów czyta przez czytniki zadeklarowane
w `ProgramInfo.readers` właściwych programów.

## Układ

Pakiet `danaco_session` (`report.py`, `status.py`, `tools.py`, `taskfiles.py`, `program.py`), testy w katalogu `tests`, manifest w `PROGRAM.md`.

## Uruchomienie testów

Z katalogu repozytorium: `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider session/tests`.
