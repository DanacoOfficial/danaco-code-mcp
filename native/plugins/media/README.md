<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Plugin media — Multimedia

Odczyt treści obrazów, skanów, plików PDF, nagrań i wideo w procesie Code CLI oraz głos Operatora: dyktowanie, odczyt tekstu głosem i rozmowa głosowa. MediaRead czyta gotowe pliki i jest dostępne agentowi; MediaVoice obsługuje mowę na żywo, a dyktowanie, rozmowę i zatrzymanie uruchamia wyłącznie Operator.

| | |
|---|---|
| **Nazwa** | `media` |
| **Wersja** | 1.1.0 |
| **Zakres** | rodzina `Media` |
| **Programy** | `media` |
| **Licencja** | `LICENSE` |

## Dobór narzędzia

| Zadanie | Narzędzie |
|---|---|
| tekst z obrazu, skanu albo PDF, opis obrazu, transkrypcja nagrania, klatki wideo | MediaRead |
| odczyt tekstu głosem do pliku dźwiękowego, stan sesji głosowych i wykaz głosów | MediaVoice |
| dyktowanie i rozmowa głosowa (wyłącznie Operator) | MediaVoice |
| plik tekstowy, kod, notatnik | Read |

## Zasady wspólne

1. Każde wywołanie działa w tle: potwierdzenie work-N wraca od razu, a wynik przychodzi zdarzeniem; żadne narzędzie nie ma parametru oczekiwania.
2. Do kontekstu trafia najwyżej 1000 znaków wyniku (parametr max_chars); pełny wynik leży w $DANACO_SESSION/native/results/work-N.txt.
3. Polecenia dyktowania, rozmowy i zatrzymania w MediaVoice wymagają roli Operatora.

## Narzędzia

| Narzędzie | Program | Polecenia | Opis krótki |
|---|---|---|---|
| `MediaRead` | `media` | `ocr`, `image`, `audio`, `video`, `info` | Odczytuje treść plików multimedialnych: tekst z obrazu, skanu i PDF z pewnością rozpoznania, opis obrazu, transkrypcję nagrania z sygnaturami czasu, klatki kluczowe wideo oraz typ pliku rozpoznany po treści. Użyj dla pliku, którego nie da się przeczytać jako tekst; plik tekstowy czyta Read, a mowę na żywo i odczyt głosem obsługuje MediaVoice. |
| `MediaVoice` | `media` | `listen`, `speak`, `talk`, `stop`, `status`, `voices` | Obsługuje głos w rozmowie z Operatorem: dyktowanie do pola czatu, odczyt tekstu albo ostatniej odpowiedzi głosem z zapisem nagrania, rozmowę głosową, stan sesji i wykaz głosów. Dyktowanie, rozmowę i zatrzymanie uruchamia wyłącznie Operator; agent odczytuje tekst do pliku i sprawdza stan. Gotowe nagranie czyta MediaRead. |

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
| `DANACO_TOOLS_MEDIA_OCR_MAX_MEGAPIXELS` | 12 | największy obraz przekazywany do rozpoznawania, w milionach pikseli (1–100); większy jest pomniejszany | `media/README.md` |
| `DANACO_TOOLS_MEDIA_OCR_MAX_PAGES` | 50 | najwyższa liczba stron PDF w jednym wywołaniu | `media/README.md` |
| `DANACO_TOOLS_MEDIA_OCR_PAGE_TIMEOUT_S` | 120 | limit czasu rozpoznawania jednej strony, obrazu albo klatki w sekundach (1–3600) | `media/README.md` |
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
