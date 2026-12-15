# Danaco Code MCP: Architecture overview

The diagram shows the main parts of the product and the direction of requests. It omits hosts, addresses and implementation details.

```mermaid
flowchart LR
    U([User])
    C0["Agent<br/><small>Danaco Code CLI</small>"]
    C1["MCP server<br/><small>tool programs</small>"]
    C2["Core<br/><small>protocol, guard, log</small>"]
    C3["Remote service<br/><small>program execution</small>"]
    U --> C0
    C0 --> C1
    C0 --> C2
    C0 --> C3
```

| Part | Role |
|---|---|
| Agent | Danaco Code CLI |
| MCP server | tool programs |
| Core | protocol, guard, log |
| Remote service | program execution |
