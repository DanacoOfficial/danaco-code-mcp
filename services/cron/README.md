<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/cron/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Danaco Cron

Harmonogram zadań cyklicznych serwera MCP `Danaco`: `CronCreate`, `CronList`, `CronDelete`.

## Działanie

- **Harmonogram:** wyrażenie cron z pięcioma polami (listy, zakresy, kroki, nazwy miesięcy i dni; czas lokalny serwera) albo interwał (`every 10m`, `30s`, `2h`, `1d`; najkrócej 30 s).
- **Akcja:** `command` — polecenie bash w odłączonym procesie (własna grupa procesów, wyjście do `cron/output/<id>-<czas>.log`, kod wyjścia dopisany na końcu pliku) albo `message` — wpis w `inbox.jsonl` katalogu sesji. Program nie uruchamia agentów AI (ryzyko „Cron uruchamia zadania poza sesją”, plan operacyjny).
- **Limity:** `max_runs` (stan `completed`), `expires` (czas względny lub data ISO 8601, stan `expired`), co najwyżej 50 aktywnych zadań, interwał ≥ 30 s, katalog roboczy sprawdzany przez `mcp_guard.check_path`.
- **Trwałość:** magazyn JSON `jobs.json` w katalogu `$DANACO_SESSION/cron` (bez zmiennej: katalog wyników sesji rdzenia), zapis atomowy pod blokadą pliku (`flock`).
- **Wykonawca:** wątek w procesie serwera uruchamiany w `setup` programu. Zadanie jest przejmowane pod blokadą pliku przed uruchomieniem, więc wiele procesów tej samej sesji nie uruchomi go dwukrotnie. Wyjątek w obiegu lub w akcji nie zatrzymuje wątku. Terminy ominięte podczas przerwy w pracy serwera nie są nadrabiane.
- **Audyt:** utworzenie, usunięcie i uruchomienia trafiają do dziennika bezpieczeństwa rdzenia.

## Moduły

`schedule` (parser i obliczanie terminów), `store` (magazyn i blokada), `jobs` (walidacja, limity), `actions` (akcje), `scheduler` (wykonawca), `tools` (ToolSpec), `program` (deklaracja).

Manifest: `program.md`. Testy: `cron/tests`.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
