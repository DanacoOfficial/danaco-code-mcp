<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
<!-- -->
<!-- Module:           services/web/README.md -->
<!-- Responsibility:   Documents README.md. -->
<!-- Dependencies:     none -->
<!-- Author:           Danaco Official -->
<!-- Version:          1.0.0, 2026-12-05 -->
<!-- License:          see the LICENSE file or https://www.danaco-group.pl -->
# Program Web

Program Web serwera Danaco udostępnia dwa narzędzia sieciowe tylko do odczytu: `Fetch` (pobranie strony lub danych spod adresu http/https) oraz `SearchWeb` (wyszukiwanie w sieci). Pełna nazwa narzędzia w sesji: `mcp__Danaco__Fetch`, `mcp__Danaco__SearchWeb`.

## Fetch

Port narzędzia `danaco_web_fetch` bez zmiany funkcji: wynik jako markdown, tekst, nagłówki, odnośniki, nagłówki treści, metadane lub tabele; ochrona SSRF z ponowną kontrolą po każdym przekierowaniu; pamięć podręczna z warunkowym GET; stronicowanie (`offset`, `max_bytes`); opcjonalne pobieranie wsadowe. Po każdym pobraniu narzędzie zgłasza zdarzenie podglądu operatora.

## SearchWeb

Pola: `query` (wymagane), `limit` (1–10, domyślnie 8), `site` (domena), `lang` (kod języka). Wynik: lista pozycji z tytułem, adresem i fragmentem.

- Dostawca: wyszukiwarka HTML DuckDuckGo (`https://html.duckduckgo.com/html/?q=…`), bez klucza API. Adres zmienia `DANACO_CODE_MCP_WEB_SEARCH_URL`.
- Żądanie przechodzi przez ten sam klient HTTP i te same zabezpieczenia adresów (SSRF, `HOSTS_DENIED`, `LOCAL_ALLOWED`) co `Fetch`.
- Do dostawcy trafia wyłącznie zapytanie (z operatorem `site:`), region wynikający z `lang` i nagłówek Accept-Language. User-Agent: `Danaco Code CLI`.
- Parser rozpoznaje układ HTML i lite oraz, przy zmianie układu, odnośniki w nagłówkach h2/h3; odrzuca reklamy i adresy spoza http/https. Gdy nie rozpozna żadnego wyniku ani komunikatu o braku wyników, zwraca błąd `network` z podpowiedzią.
- `DANACO_CODE_MCP_WEB_SEARCH_ENABLED=0` usuwa `SearchWeb` z listy narzędzi.

## Podgląd operatora

`Fetch` na `preview.emit("web", "Fetch", target=url, summary=…, status=kod HTTP, bytes=…)`. `SearchWeb` na `preview.emit("web", "SearchWeb", target=zapytanie, summary="N wyników", hits={"count": N, "first": […]})`. Szczegóły: `program.md`.

## Uruchomienie testów

```
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider services/web/tests packages/core/tests
```

<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- Support: support@danaco-group.pl -->
