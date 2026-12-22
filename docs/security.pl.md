[← Danaco Code MCP](../README.pl.md) · [English](security.md)

# Bezpieczeństwo

| | |
|---|---|
| **Chronione ścieżki** | Pliki z sekretami i kluczami są odrzucane bez pokazywania treści. |
| **Maskowanie wyników** | Poświadczenia znalezione w wyniku narzędzia są ukrywane, zanim zobaczy je agent. |
| **Zmiany w plikach** | Istniejący plik trzeba najpierw odczytać. Zapis jest atomowy, a `Edit` potrafi cofnąć zmianę. |
| **Przydział** | Profil widzi tylko przydzielone programy i maszyny. Gdy przydziału maszyn nie da się odczytać, żadna nie jest dostępna. |
| **Osobne maszyny** | Ryzykowna praca działa w maszynie wirtualnej, która jest usuwana razem z danymi. |
| **Użytkownicy zdalni** | Dostają tylko programy i maszyny, nigdy dysk ani powłokę serwera. |
| **Dziennik** | Wywołania są zapisywane w dzienniku aktywności sesji. |

Podatności zgłasza się poufnie: zobacz [politykę bezpieczeństwa](../SECURITY.md).
