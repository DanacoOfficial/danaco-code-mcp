<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           docs/runbooks/remote-operations.md -->
<!-- Responsibility:   Documents remote-operations.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Uruchomienie i eksploatacja usługi zdalnej

Dokument opisuje wymagania, dwa sposoby uruchomienia usługi (jednostka systemd i obraz kontenera), rozliczenie zużycia oraz kontrole działania.
Dokument nie opisuje wdrożenia na żadnym konkretnym serwerze.

## Wymagania

- Python 3.11 albo nowszy (usługa używa wyłącznie biblioteki standardowej i modułów tego repozytorium: `core`, `programs`, `vm`, `remote`).
- Katalog programów z rejestrem w podkatalogu `catalog` (albo katalog wskazany polem `catalog_dir`).
- Polecenie `danaco-vm` w ścieżce PATH konta usługi (albo katalog wskazany polem `vm_client_dir`) i dostęp konta do gniazda brokera maszyn
  (członkostwo w grupie dostępu do gniazda).
- Konto usługi zmapowane w konfiguracji brokera maszyn na rolę `zdalne` (rola przewidziana dla użytkowników zdalnych). Rolę ustala broker z konta systemowego
  wywołującego, więc bez mapowania broker odrzuci operacje usługi. Limity roli (liczba gniazd, długość sesji, bezczynność) pochodzą z konfiguracji brokera.
- Klucz usługi uzgodniony z bramą danaco-code: plik z losowym ciągiem co najmniej 24 znaków, dostępny wyłącznie dla konta usługi.
- Plik konfiguracji TOML (`docs/architecture/remote-configuration.md`, wzór w `remote/deploy/remote.example.toml`).

## Jednostka systemd

Wzór jednostki leży w `deploy/remote/danaco-code-mcp-remote.service`. Instalacja polega na skopiowaniu repozytorium do katalogu instalacji, utworzeniu
konta usługi, zapisaniu pliku konfiguracji i klucza w katalogu `/etc/danaco-code-mcp` oraz skopiowaniu jednostki do katalogu jednostek systemd:

```
systemctl daemon-reload
systemctl enable --now danaco-code-mcp-remote.service
systemctl status danaco-code-mcp-remote.service
```

Jednostka sprawdza konfigurację przed startem (`--check`), zapisuje wyłącznie w katalogu stanu i uruchamia proces z ograniczonymi uprawnieniami.
Dziennik usługi trafia do dziennika systemd (`journalctl -u danaco-code-mcp-remote`).

## Obraz kontenera

Plik `remote/deploy/Containerfile` buduje obraz z kodu repozytorium. Obraz nie zawiera klienta `danaco-vm` ani katalogu programów: klient dostarcza kontekst
budowy (katalog `vm-client/`), a katalog programów, konfigurację i gniazdo brokera maszyn montuje się przy uruchomieniu (przykład w nagłówku pliku).

## Kontrola działania

```
python3 services/remote/src/remote_server.py --config /etc/danaco-code-mcp/remote.toml --check
curl -s http://127.0.0.1:8787/healthz
```

Odpowiedź `/healthz` nie wymaga klucza i nie zawiera danych. Pozostałe punkty bez klucza usługi zwracają 401.

## Rozliczenie zużycia

Katalog `<state_dir>/usage` zawiera dwa rodzaje plików, oba w dobie UTC:

- `runs-<data>.jsonl`: jeden wiersz na uruchomienie (`ProgramsRun` albo `Vm<Pula>Exec`) z polami `ts`, `user`, `tool`, `kind` (`success`, `error`
  albo `timeout`), `pool`, `seconds`, a dla `ProgramsRun` także `job`, `exit`, `result_bytes` i `programs` (nazwy programów katalogu użytych w poleceniu);
- `summary-<data>.json`: liczniki na użytkownika: `runs`, `failed_runs`, `run_seconds`, `upload_bytes` (do usługi), `download_bytes` (z usługi),
  `machine_starts`, `machine_in_bytes` (do maszyny) i `machine_out_bytes` (z maszyny).

Rekordy nie zawierają treści poleceń, nazw plików, treści plików ani wyników. Podsumowanie jest zapisywane po każdym uruchomieniu, co kilka sekund przy
transferach plików i przy zatrzymaniu usługi. Dzienny limit czasu uruchomień liczy się z pola `run_seconds` bieżącej doby UTC i przeżywa restart usługi.

## Testy

```
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/remote/tests
```

Testy uruchamiają usługę w osobnym procesie na wolnym porcie, z próbnym poleceniem `danaco-vm` (sesje jednorazowe w katalogu tymczasowym) i próbną
bramą. Test `test_code_cli_client.py` wykonuje kod klienta przekazywania plików z repozytorium Code CLI środowiskiem Bun i wymaga zmiennej
`DANACO_CODE_MCP_CODE_CLI_REPOSITORY`, gdy repozytorium leży w innym miejscu niż domyślne.

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
