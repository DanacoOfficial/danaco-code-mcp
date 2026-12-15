# Danaco Code MCP: Przegląd architektury

Schemat pokazuje główne części produktu i kierunek żądań. Pomija hosty, adresy i szczegóły realizacji. Opis części zawiera [wersja angielska](architecture.md).

```mermaid
flowchart LR
    U([Użytkownik])
    C0["Agent"]
    C1["Serwer MCP"]
    C2["Rdzeń"]
    C3["Usługa zdalna"]
    U --> C0
    C0 --> C1
    C0 --> C2
    C0 --> C3
```

Części produktu:

- Agent
- Serwer MCP
- Rdzeń
- Usługa zdalna
