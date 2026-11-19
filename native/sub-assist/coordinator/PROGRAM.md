# Program SubAssist — asystent koordynator

| | |
|---|---|
| **Klucz programu** | `sub-assist` |
| **Katalog** | `native/sub-assist/coordinator` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/sub-assist/coordinator/LICENSE` |
| **Rola** | asystent koordynator Operatora: nadzór nad procesem pracy agenta głównego równolegle z turą |
| **Model** | zawsze `claude-fable-5-2`; limit odpowiedzi 600 tokenów (profil `subcor` w `native/sub-assist/shared/profile.ts`) |
| **Pliki sterujące** | `native/sub-assist/coordinator/prompts/subcor-assist.md`, `native/sub-assist/coordinator/skills/subcor-assist/SKILL.md` |
| **Mechanizm wspólny** | `native/sub-assist/guard` (opis: `native/sub-assist/README.md`) |
| **Eksporty `index.ts`** | `tools`, `subcorAssist`, `extension` (`GuardExtension`), `rules` (`ExtraRules` albo `undefined`) |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `SubcorAssist` | — (nowe) | `status`, `open`, `close`, `mode`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events` | `LICENSE` | szkielet na mechanizmie wspólnym; rozszerzenie asystenta do zbudowania w tym katalogu |
