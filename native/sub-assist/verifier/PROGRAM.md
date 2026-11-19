# Program SubAssist — asystent weryfikator

| | |
|---|---|
| **Klucz programu** | `sub-assist` |
| **Katalog** | `native/sub-assist/verifier` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/sub-assist/verifier/LICENSE` |
| **Rola** | asystent weryfikator Operatora: ocena wyniku każdej zakończonej tury agenta głównego |
| **Model** | zawsze `claude-opus-5-5`; limit odpowiedzi 800 tokenów (profil `subver` w `native/sub-assist/shared/profile.ts`) |
| **Pliki sterujące** | `native/sub-assist/verifier/prompts/subver-assist.md`, `native/sub-assist/verifier/skills/subver-assist/SKILL.md` |
| **Mechanizm wspólny** | `native/sub-assist/guard` (opis: `native/sub-assist/README.md`) |
| **Eksporty `index.ts`** | `tools`, `subverAssist`, `extension` (`GuardExtension`), `rules` (`ExtraRules` albo `undefined`) |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `SubverAssist` | — (nowe) | `status`, `open`, `close`, `mode`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events` | `LICENSE` | szkielet na mechanizmie wspólnym; rozszerzenie asystenta do zbudowania w tym katalogu |
