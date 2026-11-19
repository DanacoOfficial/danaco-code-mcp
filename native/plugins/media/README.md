# Plugin media — Multimedia

Odczyt treści obrazów, skanów, plików PDF, dźwięku i wideo oraz obsługa głosu: dyktowanie, odczyt tekstu i rozmowa.

| | |
|---|---|
| **Nazwa** | `media` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Media` |
| **Programy** | `media` |
| **Licencja** | `LICENSE` |

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `MediaRead` | `media` | `ocr`, `image`, `audio`, `video`, `info` | — |
| `MediaVoice` | `media` | `listen`, `speak`, `talk`, `stop`, `status`, `voices` | — |

Każde narzędzie ma katalog `tools/<Narzędzie>/` z plikami `tool.json`, `schema.json` i `SKILL.md`.

## Zmienne środowiska

| Zmienna | Domyślnie | Znaczenie | Źródło |
|---|---|---|---|
| `DANACO_TOOLS_MEDIA_ASSETS_DIR` | native/media/assets/store | katalog zasobów modeli | `media/README.md` |
| `DANACO_TOOLS_MEDIA_ASSETS_VERIFY` | full | `full` (rozmiar i SHA-256) albo `size` | `media/README.md` |
| `DANACO_TOOLS_MEDIA_AUDIO_CHUNK_S` | 28 | długość odcinka transkrypcji | `media/README.md` |
| `DANACO_TOOLS_MEDIA_AUDIO_MAX_S` | 14400 | najdłuższy zakres transkrypcji | `media/README.md` |
| `DANACO_TOOLS_MEDIA_CACHE` | włączona | `0` wyłącza pamięć podręczną wyników | `media/README.md` |
| `DANACO_TOOLS_MEDIA_MAX_FILE_MB` | 2048 | największy plik wejściowy | `media/README.md` |
| `DANACO_TOOLS_MEDIA_OCR_LANGUAGES` | pol,eng | domyślne języki rozpoznawania tekstu | `media/README.md` |
| `DANACO_TOOLS_MEDIA_OCR_MAX_PAGES` | 50 | najwyższa liczba stron PDF w jednym wywołaniu | `media/README.md` |
| `DANACO_TOOLS_MEDIA_PARTIAL_MS` | 2000 | odstęp transkrypcji częściowej | `media/README.md` |
| `DANACO_TOOLS_MEDIA_PDF_DPI` | 200 | domyślna rozdzielczość rasteryzacji | `media/README.md` |
| `DANACO_TOOLS_MEDIA_TALK_IDLE_S` | 300 | bezczynność kończąca dyktowanie i rozmowę | `media/README.md` |
| `DANACO_TOOLS_MEDIA_TALK_MAX_UTTERANCE_S` | 60 | najdłuższa wypowiedź | `media/README.md` |
| `DANACO_TOOLS_MEDIA_TALK_SILENCE_MS` | 800 | cisza kończąca wypowiedź | `media/README.md` |
| `DANACO_TOOLS_MEDIA_THREADS` | 4 | liczba wątków obliczeń modeli mowy | `media/README.md` |
| `DANACO_TOOLS_MEDIA_VIDEO_MAX_FRAMES` | 60 | górna granica `max_frames` | `media/README.md` |
| `DANACO_TOOLS_MEDIA_VOICE` | gosia | głos domyślny | `media/README.md` |
| `DANACO_TOOLS_MEDIA_VOICE_MAX_CHARS` | 20000 | najdłuższy tekst odczytu | `media/README.md` |

Plik generowany poleceniem `bun core/scripts/plugins.ts`; zmiany wprowadza się w `plugin.source.json`, `tool.json` i `SKILL.md`.
