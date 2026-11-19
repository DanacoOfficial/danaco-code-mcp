// (c) 2026 Danaco Official. All rights reserved.
// Danaco Code
// Version: 1.1.0

import { defineTool } from "../core/index.ts";
import { executeCommand } from "./execute.ts";
import { commonProperties } from "./request.ts";
import type { Input } from "./request.ts";

const DESCRIPTION = [
  "Wykonuje polecenie PowerShell (pwsh) w tle na hoście sesji; wynik (wiersz stanu, istotna część wyjścia) zostaje doręczony samoczynnie po zakończeniu.",
  "Sesja terminala trwa między wywołaniami: katalog roboczy, zmienne, funkcje i zmienne środowiska przechodzą do kolejnych poleceń; session_name daje niezależną sesję, restart czyści stan. Katalog początkowy to katalog sesji bash o tej samej nazwie.",
  "Wiersz stanu: OK, ERRORS n (błędy niekończące, na przykład Write-Error), EXIT n, SIG, TIMEOUT albo STOP, czas, liczba wierszy i liczniki. Komunikaty postępu i sekwencje terminala są usuwane.",
  "Odrzucane są polecenia czekające (Start-Sleep, Wait-Process, Wait-Event, pętle odpytujące), interaktywne (Read-Host, Get-Credential) oraz masowa edycja i usuwanie (Remove-Item, potok -replace z Set-Content, zapis w pętli); służą do tego Edit, Write i Delete. Nadpisanie istniejącego pliku wstrzymuje alarm do potwierdzenia w intended.",
  "Polecenia w maszynie Windows wykonuje VmWindowsExec, a polecenia bash narzędzie Bash.",
].join("\n");

/** Narzędzie PowerShell programu Danaco Terminal. */
const powershell = defineTool<Input>({
  name: "PowerShell",
  title: "PowerShell",
  description: DESCRIPTION,
  sideEffects: "exec",
  annotations: { readOnlyHint: false, destructiveHint: true, idempotentHint: false, openWorldHint: true },
  limitParameter: "max_output_chars",
  inputSchema: {
    type: "object",
    properties: {
      ...commonProperties("powershell"),
      on_error: { type: "string", enum: ["continue", "stop"], description: "Wartość $ErrorActionPreference: continue (błąd niekończący nie przerywa polecenia) albo stop (pierwszy błąd przerywa). Domyślnie continue." },
    },
    required: ["command"],
    additionalProperties: false,
  },
  run: (input, context) => executeCommand("powershell", input, context),
});

export { powershell };
