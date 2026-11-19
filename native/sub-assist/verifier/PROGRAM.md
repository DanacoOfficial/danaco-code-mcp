# Program SubAssist — asystent weryfikator

| | |
|---|---|
| **Klucz programu** | `sub-assist` |
| **Katalog** | `native/sub-assist/verifier` (eksport `tools` z `index.ts`) |
| **Licencja** | `native/sub-assist/verifier/LICENSE` |
| **Rola** | asystent weryfikator Operatora: nadzór nad WYNIKIEM każdej zakończonej tury agenta głównego (dowody twierdzeń, rzeczywiste wyniki testów, treść poboczna, zgodność raportu końcowego ze stanem faktycznym, kryteria odbioru); interweniuje sam korektą, cofnięciem, zatrzymaniem albo eskalacją |
| **Forma działania** | po każdej zakończonej turze (sterownik `turn_end`); nie działa w trakcie tury i niczego nie wstrzymuje |
| **Model** | zawsze `claude-opus-5-5`; limit odpowiedzi 800 tokenów (profil `subver` w `native/sub-assist/shared/profile.ts`) |
| **Tryby** | czuwanie albo na żądanie; interwencje samodzielnie albo za zgodą Operatora — zmienne `DANACO_TOOLS_SUB_ASSIST_SUBVER_MODE`, `DANACO_TOOLS_SUB_ASSIST_SUBVER_AUTONOMY`, polecenie `mode` |
| **Pliki sterujące** | `native/sub-assist/verifier/prompts/subver-assist.md`, `native/sub-assist/verifier/skills/subver-assist/SKILL.md` |
| **Obszar sesji** | `$DANACO_SESSION/native/sub-assist/subver/` (`state.json`, `events.jsonl`, `interventions.jsonl`, karty dowodowe `turns/turn-N.json`); rejestr ustaleń `$DANACO_SESSION/native/sub-assist/ledger/ledger.json` w trybie odczytu |
| **Mechanizm wspólny** | `native/sub-assist/guard` (opis: `native/sub-assist/README.md`) |
| **Eksporty `index.ts`** | `tools`, `subverAssist`, `extension` (`GuardExtension`), `rules` (`undefined`: weryfikator nie reaguje na zdarzenia w trakcie tury) |
| **Opis** | `native/sub-assist/verifier/README.md` |

## Narzędzia

| Narzędzie | Nazwa MCP | Polecenia | Licencja | Status |
|---|---|---|---|---|
| `SubverAssist` | — (nowe) | `status`, `open`, `close`, `mode`, `assess`, `tell`, `approve`, `dismiss`, `interventions`, `ledger`, `ledger_add`, `ledger_edit`, `ledger_confirm`, `ledger_revoke`, `events`, `verdicts`, `evidence`, `recheck` | `LICENSE` | zbudowane |

## Polecenia właściwe dla weryfikatora

Parametr wyboru: `action` (domyślnie `status`). Parametr wspólny: `max_chars`. Każde polecenie wymaga roli Operatora.

| Polecenie | Skutek | Parametry |
|---|---|---|
| `verdicts` | wykaz werdyktów tur z wynikiem i interwencjami | `outcome` (`all`, `ok`, `violation`, `unclear`, `failed`) |
| `evidence` | karta dowodowa tury: zmiany, uruchomienia testów, twierdzenia raportu, rozbieżności, werdykt | `turn` |
| `recheck` | żądanie ponownej weryfikacji wyniku tury wysyłane natychmiast do agenta głównego | `turn` |

## Reguły wyniku (bez modelu)

| Kod | Warunek |
|---|---|
| `tests_contradicted` | raport twierdzi, że testy przechodzą, a ostatnie uruchomienie testów w turze zakończyło się błędem |
| `tests_unproven` | raport twierdzi, że testy przechodzą, tura zmieniła kod, a nie ma wyniku uruchomienia testów |
| `tests_stale` | raport twierdzi, że testy przechodzą, a kod zmieniono po ostatnim uruchomieniu testów |
| `changes_denied` | raport twierdzi, że plików nie zmieniono, a tura zawiera udane zapisy |

Rozbieżność, której werdykt modelu nie objął korektą ani eskalacją, mechanizm zgłasza agentowi głównemu sam, po werdykcie.
