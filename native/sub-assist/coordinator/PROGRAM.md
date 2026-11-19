# Program SubAssist — asystent koordynator

| | |
|---|---|
| **Klucz programu** | `sub-assist` |
| **Katalog** | `native/sub-assist/coordinator` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/sub-assist/coordinator/LICENSE` |
| **Rola** | asystent koordynator Operatora: strażnik procesu pracy agenta głównego, działa równolegle z turą i prowadzi rejestr ustaleń sesji |
| **Model** | zawsze `claude-fable-5-2`; limit odpowiedzi 600 tokenów (profil `subcor` w `native/sub-assist/shared/profile.ts`) |
| **Pliki sterujące** | `native/sub-assist/coordinator/prompts/subcor-assist.md`, `native/sub-assist/coordinator/skills/subcor-assist/SKILL.md` |
| **Mechanizm wspólny** | `native/sub-assist/guard` (opis: `native/sub-assist/README.md`) |
| **Opis asystenta** | `native/sub-assist/coordinator/README.md` |
| **Eksporty `index.ts`** | `tools`, `subcorAssist`, `extension` (`GuardExtension`: `brief`, `afterVerdict`, `commands`), `rules` (`ExtraRules`) |
| **Testy** | `native/sub-assist/coordinator/tests` (`bun test sub-assist/coordinator`) |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `SubcorAssist` | — (nowe) | `status`, `open`, `close`, `mode`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events`, `process`, `review` | `LICENSE` | gotowe; podłączenie strumienia zdarzeń i sterowania sesją główną na etapie wbudowania w Code CLI |

## Zachowanie własne asystenta

| Element | Plik | Skutek |
|---|---|---|
| zlecenie oceny | `brief.ts` | wiadomości Operatora z partii jako źródła pozycji rejestru, ścieżki zmieniane w partii, sprzeczności rejestru, polecenie zwięzłej odpowiedzi |
| reguły deterministyczne | `rules.ts` | cofnięcie zapisu poza zakresem po wyniku wywołania (`Undo`, polecenie `file`); eskalacja zmiany poleceniem wykonawczym poza zakresem; zatrzymanie, korekta i eskalacja przy próbie sterowania asystentami albo dostępu do ich stanu |
| czynności po werdykcie | `followup.ts` | zatrzymanie tury przy powtórzeniu naruszenia po korekcie; eskalacja pozycji rejestru sprzecznej z inną pozycją |
| polecenia własne | `commands.ts` | `process` (stan procesu), `review` (przegląd rozmowy i uzupełnienie rejestru ustaleń) |
