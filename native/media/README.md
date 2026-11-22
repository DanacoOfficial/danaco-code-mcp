<!-- Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved. -->
<!-- Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl -->
<!-- https://github.com/DanacoOfficial | support@danaco-group.pl -->
# Program `media` — odczyt multimediów i głos w procesie Code CLI

Program dostarcza dwa narzędzia: `MediaRead` (tekst z obrazu, skanu i PDF, opis obrazu, transkrypcja dźwięku, odczyt wideo, typ pliku) oraz `MediaVoice` (dyktowanie, odczyt tekstu głosem, rozmowa głosowa z agentem). Dokument opisuje budowę programu, kontrakt strumieni i zdarzeń dla klienta okienkowego, zasoby modeli oraz połączenia, które wykonuje integrator.

## 1. Zasada: całość działa w procesie Code CLI

Wymaganie Operatora: rozpoznawanie i synteza są wbudowane w Code CLI, a nie wywoływane jako osobny program. Program spełnia je w następujący sposób:

- nie uruchamia procesów potomnych: w kodzie nie ma `context.spawn`, `context.processes`, `Bun.spawn` ani `node:child_process`;
- nie łączy się z usługami zewnętrznymi ani serwerami pomocniczymi; dane nie opuszczają procesu;
- biblioteki są zależnościami `native/package.json` ładowanymi do procesu Bun przy pierwszym użyciu funkcji (WebAssembly albo moduł natywny Node-API);
- pliki modeli są zasobami Code CLI z wykazem, rozmiarem i skrótem SHA-256 (sekcja 3);
- jedynym kanałem wychodzącym poza program jest własny kanał Code CLI do modelu sesji (interfejs `media_model`), którym obraz trafia do modelu jako treść multimodalna.

| Funkcja | Biblioteka i wersja | Postać w procesie | Gdzie biegną obliczenia | Plik |
|---|---|---|---|---|
| rozpoznawanie tekstu | `tesseract.js` 7.0.0 (`tesseract.js-core` 6.1.2) | WebAssembly | wątek roboczy biblioteki (`worker_threads`), odłączony od podtrzymywania procesu | `backends/ocr.ts` |
| odczyt i rasteryzacja PDF | `@hyzyla/pdfium` 3.0.0 | WebAssembly | wątek roboczy programu (`worker_threads`), odłączony od podtrzymywania procesu; obraz strony wraca do wątku głównego bez kopiowania | `backends/pdf.ts`, `backends/pdf-worker.ts` |
| demultipleksacja i dekodowanie dźwięku, wideo, obrazów | `node-av-lgpl` 7.1.0 (biblioteki FFmpeg) | moduł Node-API | wątki puli procesu (wywołania asynchroniczne biblioteki) | `backends/decode.ts` |
| rozpoznawanie mowy | `sherpa-onnx-node` 2.0.2 (ONNX Runtime), model Parakeet TDT 0.6B v3 INT8 | moduł Node-API | wątki puli procesu (`createAsync`, `decodeAsync`) | `backends/speech.ts` |
| synteza mowy | `sherpa-onnx-node` 2.0.2, głosy Piper (VITS) + fonemizacja polska w TypeScript | moduł Node-API | wątki puli procesu (`generateAsync`) | `backends/speech.ts`, `phonemes.ts` |

Wybór wariantu `node-av-lgpl` (zamiast `node-av`) wynika z licencji: część natywna jest na LGPL-3.0-or-later, bez składników GPL. Biblioteka `sherpa-onnx-node` 2.0 nie zawiera już fonemizatora eSpeak NG (GPL), dlatego zamianę tekstu polskiego na fonemy wykonuje własny moduł `phonemes.ts` (sekcja 7).

### 1.1 Warstwa modułów przetwarzania

Każda funkcja ma interfejs w `backends/types.ts`: `OcrBackend`, `PdfBackend`, `DecodeBackend`, `SpeechBackend`, `VoiceBackend`. Komplet udostępnia `MediaBackends` (`ocr()`, `pdf()`, `decode()`, `speech()`, `voice()`, `describe()`, `close()` oraz opcjonalne `require(funkcje)`); każda metoda tworzy moduł przy pierwszym użyciu. Implementacją w procesie jest `InProcessBackends` (`backends/index.ts`); `sharedBackends(settings)` zwraca jeden komplet na katalog zasobów, więc model ładuje się raz na proces. Wywołania jednego modułu są szeregowane kolejką obietnic.

Funkcja, której zasobów brakuje albo których rozmiar lub skrót nie zgadza się z wykazem, kończy wywołanie błędem:

```
ERR backend_unavailable: Moduł rozpoznawania mowy niedostępny: brak pliku zasobu speech/encoder.int8.onnx. Zasoby przygotowuje polecenie: bun native/media/assets/prepare.ts.
```

Program nie zastępuje wtedy funkcji programem zewnętrznym. Stan wszystkich funkcji podaje `MediaVoice status`: dla każdej funkcji sprawdza pliki zasobów (dla rozpoznawania tekstu dane każdego języka z `OCR_LANGUAGES`) oraz ładowanie biblioteki do procesu. Polecenie `video` sprawdza funkcje, których użyje (`MediaBackends.require`), przed zapisem pierwszej klatki; błąd w trakcie polecenia usuwa katalog klatek tego wywołania.

Wątki robocze są izolowane od procesu głównego. Biblioteka rozpoznawania tekstu dostaje funkcję obsługi błędów, więc odrzucone zadanie wraca jako odrzucona obietnica, a nie jako wyjątek w obsłudze komunikatu wątku; zdarzenia `error` i `exit` wątku odrzucają zadanie w toku. Po każdym błędzie, limicie czasu albo zatrzymaniu wątek rozpoznawania jest kończony, a następne zadanie tworzy nowy. Wątek odczytu PDF po błędzie albo zakończeniu odrzuca wywołania w toku i powstaje ponownie przy następnym.

## 2. Zależności

`native/package.json` dostał sekcję `dependencies` (wersje dokładne, `bun.lock` zaktualizowany):

| Pakiet | Wersja | Rozmiar po instalacji (linux-x64) |
|---|---|---|
| `tesseract.js` z `tesseract.js-core` | 7.0.0 | 46 MB |
| `@hyzyla/pdfium` | 3.0.0 | 14 MB |
| `node-av-lgpl` z `@seydx/node-av-lgpl-linux-x64` | 7.1.0 | 146 MB (Bun instaluje też wariant musl: kolejne 140 MB) |
| `sherpa-onnx-node` z `sherpa-onnx-linux-x64` | 2.0.2 | 34 MB |

Skrypty instalacyjne pakietów (`postinstall`) nie są potrzebne i pozostają zablokowane przez Bun.

## 3. Zasoby modeli

| Element | Położenie |
|---|---|
| wykaz zasobów (identyfikator, plik, rozmiar, SHA-256, źródło, licencja, sposób przygotowania) i wykaz głosów | `native/media/assets/manifest.json` |
| katalog zasobów | zmienna `DANACO_TOOLS_MEDIA_ASSETS_DIR`, domyślnie `native/media/assets/store` (pominięty w repozytorium przez `assets/.gitignore`) |
| przygotowanie i kontrola | `bun native/media/assets/prepare.ts [--check] [--dir KATALOG]` |

| Grupa | Pliki | Rozmiar | Źródło | Sposób przygotowania |
|---|---|---|---|---|
| `ocr` | `ocr/pol.traineddata`, `eng.traineddata`, `osd.traineddata` | 19,4 MB | `/usr/share/tesseract-ocr/5/tessdata` | dowiązanie symboliczne |
| `speech` | `speech/encoder.int8.onnx`, `decoder.int8.onnx`, `joiner.int8.onnx`, `tokens.txt` | 670,5 MB | `/danaco-nexus/danaco-programs/models/mowa/parakeet-tdt-0.6b-v3-int8` | dowiązanie symboliczne |
| `voice` | `voice/<głos>.onnx`, `voice/<głos>.tokens.txt` dla głosów `gosia`, `darkman`, `mc_speech` | 189,6 MB | `/danaco-nexus/danaco-programs/models/piper/pl_PL-<głos>-medium.onnx` i `.onnx.json` | kopia modelu z dopisanymi metadanymi ONNX (`assets/build.ts`: `voiceMetadata`) oraz tablica symboli fonemów (`voiceTokens`) |

Kontrola w czasie pracy (`assets.ts`, `AssetStore.require`): przed pierwszym użyciem funkcji w procesie sprawdzany jest rozmiar i skrót SHA-256 każdego pliku (odczyt strumieniowy, bez blokowania pętli zdarzeń); wynik kontroli obowiązuje do końca procesu. `DANACO_TOOLS_MEDIA_ASSETS_VERIFY=size` ogranicza kontrolę do rozmiaru. Polecenie `prepare.ts` kończy się kodem 0, gdy wszystkie zasoby są zgodne, kodem 1 przy brakach i kodem 2 przy błędnym użyciu; `--write-manifest` zapisuje w wykazie rozmiary i skróty po zmianie plików źródłowych.

Zużycie pamięci procesu po załadowaniu wszystkich modeli (pomiar 19.11.2026): 1521 MB RSS.

## 4. Narzędzie `MediaRead`

Każde polecenie przyjmuje `file_path` (sprawdzany strażnicą rdzenia operacją `read`), opcjonalnie `cache` i `max_chars`. Typ pliku wynika z pierwszych bajtów treści (`sniff.ts`), nie z rozszerzenia. Plik większy niż `MAX_FILE_MB` jest odrzucany (`ERR too_large`), plik pusty także (`ERR empty_file`).

| Polecenie | Parametry | Wynik |
|---|---|---|
| `ocr` | `languages` (kody trzyliterowe, domyślnie `pol`, `eng`), `layout` (`auto`, `block`, `column`, `line`, `word`, `sparse`), `pages` (`1-3,5`), `dpi` (72–600, domyślnie 200), `min_confidence` (0–100), `text_layer` (`auto`, `never`) | wiersz `Strony: N (warstwa tekstowa: K), znaki: M, pewność: P%, języki: …, układ wierszy: <plik>`, po nim tekst; przy wielu stronach znaczniki `[strona N]`; wynik niekompletny ma po liczbie stron dopisek `wynik niekompletny (strony pominięte po limicie czasu: …; zatrzymano przed końcem)` oraz `data.partial: true` i `data.skipped` |
| `image` | `ocr`, `describe`, `question` | `format szer.×wys., rozmiar, EXIF: …`, wiersz `Tekst (pewność P%): …`, wiersz `Opis: …` od modelu sesji |
| `audio` | `start_s`, `end_s`, `timestamps` (`segment`, `none`) | wiersz `Transkrypcja: czas, słowa, język, pewność, słowa z czasem: <plik>, napisy: <plik>`, po nim odcinki `[m:ss] tekst` |
| `video` | `start_s`, `end_s`, `interval_s` (domyślnie 10), `max_frames` (domyślnie 12), `ocr`, `transcribe` | wiersz metadanych, wiersz `Klatki kluczowe: N w <katalog>, szczegóły: <plik>`, sekcja `Tekst na klatkach:`, sekcja `Transkrypcja (…):` |
| `info` | — | `rodzaj format (typ MIME), rozmiar` oraz parametry: wymiary i EXIF obrazu, liczba stron PDF, strumienie nagrania; plik uszkodzony ma wiersz `Uszkodzenie: <opis>`, `data.damaged: true` i `data.damage` |

Szczegóły działania:

- **PDF.** Strona z warstwą tekstową (co najmniej 20 znaków) nie jest rozpoznawana z obrazu; pozostałe strony są rasteryzowane w `dpi` i rozpoznawane. `text_layer: "never"` wymusza rozpoznawanie. Liczbę stron jednego wywołania ogranicza `OCR_MAX_PAGES`.
- **Obrazy.** PNG, JPEG i WebP o liczbie pikseli do `OCR_MAX_MEGAPIXELS` trafiają do rozpoznawania bez zmian. Pozostałe formaty (BMP, GIF, TIFF, HEIF, AVIF) oraz obrazy większe dekoduje moduł dekodowania, pomniejsza do limitu z zachowaniem proporcji i przekazuje jako PNG w odcieniach szarości (`png.ts`). Obraz powyżej 500 mln pikseli jest odrzucany (`ERR too_large`).
- **Limity rozpoznawania.** Strona PDF jest rasteryzowana w `dpi`, lecz nie więcej niż `OCR_MAX_MEGAPIXELS` pikseli (skala jest zmniejszana w wątku roboczym; A4 w 300 dpi to 8,7 Mpx i mieści się w wartości domyślnej 12 Mpx, A4 w 600 dpi jest pomniejszane do około 350 dpi). Rozpoznawanie jednej strony, obrazu albo klatki trwa najwyżej `OCR_PAGE_TIMEOUT_S` sekund. Strona PDF po limicie jest pomijana i wymieniona w wyniku niekompletnym; pojedynczy obraz kończy wywołanie błędem `ERR ocr_timeout`. Gęsta strona A4 (69 wierszy, 7800 znaków) w 300 dpi jest rozpoznawana w kilka sekund.
- **Pliki uszkodzone.** Przed dekodowaniem program sprawdza budowę pliku (`validate.ts`): bloki i sumy kontrolne PNG, segmenty i znacznik końca JPEG, nagłówek i rozmiar danych BMP, rozmiar z nagłówka RIFF (WebP, WAV, AVI), nagłówki GIF i TIFF, pudełka najwyższego poziomu i indeks `moov` plików MP4, MOV i M4A. Plik uszkodzony albo ucięty kończy polecenia `ocr`, `image`, `audio` i `video` błędem `ERR decode_failed: Plik <ścieżka> jest uszkodzony: <opis>`; obraz, którego biblioteka nie zdekoduje mimo poprawnej budowy, oraz PDF, którego nie da się otworzyć, dają `ERR decode_failed` ze ścieżką pliku. Polecenie `video` zwraca `ERR decode_failed` także wtedy, gdy strumień obrazu nie ma wymiarów albo nie zdekodowano żadnej klatki od początku pliku. Polecenie `info` nie kończy się błędem: podaje parametry możliwe do odczytania i wiersz `Uszkodzenie: …`. Wynik błędny ani wynik z oznaczeniem uszkodzenia nie trafia do pamięci podręcznej, a proces Code CLI działa dalej.
- **Opis obrazu.** Obraz trafia do modelu sesji przez `media_model`. Bez podłączonego kanału wynik zawiera wiersz `Opis: kanał modelu sesji nie jest podłączony` i nie trafia do pamięci podręcznej.
- **Transkrypcja.** Dźwięk jest dekodowany do jednego kanału 16 kHz, dzielony w ciszy na odcinki do `AUDIO_CHUNK_S` sekund i rozpoznawany odcinkami; sygnatury czasu pochodzą z jednostek modelu. Język jest rozpoznawany po słowach funkcyjnych transkrypcji (`language.ts`: `pl`, `en`, `de`, `fr`, `es`, `it`, `cs`, w pozostałych przypadkach „język nierozpoznany”). Model obsługuje 25 języków europejskich.
- **Wideo.** Klatki kluczowe są wybierane z pakietów oznaczonych jako kluczowe, nie częściej niż co `interval_s`; każda jest zapisywana jako JPEG (szerokość do 1280 pikseli). Tekst klatki trafia do wyniku przy pewności co najmniej 60%, bez powtórzeń tej samej treści na kolejnych klatkach.
- **Zatrzymanie.** Po sygnale zatrzymania zadania polecenia zwracają część wykonaną, która nie trafia do pamięci podręcznej: `audio` i `video` z dopiskiem `wynik częściowy po zatrzymaniu`, `ocr` dokumentu PDF z dopiskiem `wynik niekompletny (zatrzymano przed końcem)`. Zatrzymanie przerywa także rozpoznawanie strony w toku.
- **Postęp.** Notatki rdzenia (`context.emit`): numer strony, strona pominięta po limicie czasu, odcinek transkrypcji, numer klatki.

### 4.1 Pamięć podręczna wyników

Klucz wpisu to skrót SHA-256 z: wersji układu, skrótu treści pliku, nazwy polecenia i parametrów wpływających na wynik. Wpisy leżą w `$DANACO_SESSION/native/media/cache/<klucz>.json`. Wpis jest nieważny, gdy brakuje któregoś pliku pochodnego. Wynik z pamięci ma `data.cached: true`. Pamięć wyłącza parametr `cache: false` (jedno wywołanie) albo zmienna `DANACO_TOOLS_MEDIA_CACHE=0`.

## 5. Narzędzie `MediaVoice`

| Polecenie | Przebieg |
|---|---|
| `listen` | Plik (`file_path`): dekodowanie i transkrypcja. Strumień (`stream`): narzędzie odbiera ramki mikrofonu od klienta, wysyła transkrypcję częściową co `PARTIAL_MS` nowego dźwięku i kończy wypowiedź po ciszy `TALK_SILENCE_MS`, ramce `end`, limicie `TALK_MAX_UTTERANCE_S` albo bezczynności `TALK_IDLE_S`. Treść: `target: "input"` — zdarzenie `transcript` do wstawienia w pole czatu; `target: "send"` — dodatkowo `VoiceAgentPort.message(treść)`. |
| `speak` | Tekst z parametru `text` albo ostatnia odpowiedź agenta (`VoiceAgentPort.lastReply()`). Synteza zdanie po zdaniu; każde zdanie od razu trafia do klienta fragmentami po 250 ms. Nagranie: `voice/<sesja>-<zadanie>-<tura>.wav` (16 bitów, 22 050 Hz, jeden kanał). Bez roli Operatora powstaje wyłącznie plik. |
| `talk` | Pętla tur: wypowiedź Operatora → `message(treść)` → `reply(sygnał)` → odczyt odpowiedzi. W czasie odczytu narzędzie nadal odbiera mikrofon: wykryta mowa albo ramka `interrupt` przerywa odczyt przed następnym zdaniem (zdarzenie `interrupted`), a mowa staje się następną wypowiedzią. Z `file_path` wykonywana jest jedna tura. |
| `stop` | Oznacza czynne sesje jako `stopped`, zatrzymuje ich zadania (`context.work.stop`) i wysyła klientowi `interrupted` z powodem `stop`. |
| `status` | Liczba sesji, podłączone interfejsy, głos domyślny, stan funkcji (biblioteka albo przyczyna braku), ostatnie sesje. |
| `voices` | Głosy z wykazu zasobów: `gosia` (żeński), `darkman`, `mc_speech` (męskie), język polski, 22 050 Hz. |

Wykrywanie ciszy (`audio.ts`, `SilenceDetector`): głośność skuteczna ramek 20 ms, próg trzykrotności poziomu tła (nie mniej niż 0,012), początek mowy po 60 ms głośnych ramek, koniec po zadanej ciszy; do wypowiedzi dołączane jest 300 ms dźwięku sprzed początku mowy.

Stan sesji głosowych: `$DANACO_SESSION/native/media/voice/state.json` (ostatnie 50 sesji: `id` w postaci `voice-N`, `kind`, `work`, `state`, `turns`, `voice`). Dziennik zdarzeń: `voice/events.jsonl` (zdarzenia `audio` bez próbek, z liczbą znaków).

## 6. Kontrakt strumieni i zdarzeń (klient okienkowy)

Mikrofon, głośnik i pole czatu należą do klienta. Klient podłącza interfejs `VoiceClientPort` (`ports.ts`):

```ts
interface VoiceClientPort {
  subscribe(stream: string, receive: (frame: InputFrame) => void): () => void; // klient → narzędzie
  emit(event: VoiceEvent): void;                                               // narzędzie → klient
}
```

Ramki wejściowe (`InputFrame`):

| `type` | Pola | Znaczenie |
|---|---|---|
| `audio` | `seq`, `rate`, `data` | fragment z mikrofonu: próbki 16-bitowe, jeden kanał, base64; dowolna częstotliwość (narzędzie sprowadza do 16 kHz); zalecane fragmenty 20–100 ms |
| `end` | — | koniec strumienia: kończy wypowiedź i rozmowę |
| `interrupt` | — | przerwanie odczytu przez Operatora (przycisk) |

Zdarzenia (`VoiceEvent`), każde z polem `session`:

| `type` | Pola | Znaczenie dla klienta |
|---|---|---|
| `state` | `state`: `listening`, `recognizing`, `thinking`, `speaking`, `finished`, `stopped` | wskaźnik stanu rozmowy |
| `transcript` | `final`, `text`, `target`: `input`, `send`, `talk` | `final: false` — podgląd dyktowania; `final: true` i `target: "input"` — wstawić w pole czatu; `send` — treść wysłana jako wiadomość Operatora; `talk` — wypowiedź w rozmowie |
| `reply` | `text` | odpowiedź agenta w rozmowie (do pokazania obok odczytu) |
| `audio` | `seq`, `rate`, `data`, `last` | fragment do odtworzenia: próbki 16-bitowe, jeden kanał, base64, kolejność według `seq`; `last: true` zamyka odczyt |
| `interrupted` | `reason`: `speech`, `client`, `stop` | natychmiast opróżnić bufor odtwarzania |
| `error` | `code`, `message` | błąd sesji głosowej |

Akcje klienta są wywołaniami narzędzia z rolą Operatora:

| Czynność w oknie | Wywołanie |
|---|---|
| przycisk mikrofonu (dyktowanie) | `submit("MediaVoice", { action: "listen", stream, target }, { role: "operator" })`, potem ramki `audio` i `end` |
| „Odczytaj odpowiedź” | `submit("MediaVoice", { action: "speak", source: "last_reply" }, { role: "operator" })` |
| tryb rozmowy | `submit("MediaVoice", { action: "talk", stream }, { role: "operator" })` |
| „Stop” | `submit("MediaVoice", { action: "stop" }, { role: "operator" })` |
| przeciągnięcie pliku na okno | `submit("MediaRead", { action: "info" albo właściwe polecenie, file_path })` |

## 7. Fonemizacja polska (`phonemes.ts`, `numbers.ts`)

Głosy Piper przyjmują zapis fonemów IPA zgodny z danymi uczącymi. Moduł wykonuje: rozwinięcie liczb, procentów i walut do słów (`numbers.ts`, liczebniki do 12 cyfr), podział na zdania (zdania ponad 280 znaków dzielone przy przecinkach), literowanie skrótowców bez samogłosek, zamianę liter na głoski (dwuznaki, zmiękczenia przez „i”, samogłoski nosowe zależne od następnej głoski, zanik „ł” między spółgłoskami), upodobnienia dźwięczności wewnątrz wyrazu i na granicy wyrazów, ubezdźwięcznienie wygłosu oraz akcent na przedostatniej sylabie (trzeciej od końca w wyrazach na `-yka`, `-ika` i formach `-liśmy`, `-liście`).

Zgodność z zapisem wzorcowym głosów sprawdzona na 182 wyrazach i frazach: 176 identycznych (97%). Różnice dotyczą zapisu zmiękczenia w wyrazach typu „pamięć” i akcentu w złożeniach liczebnikowych. Ograniczenia: wyrazy obce o wymowie niezgodnej z pisownią polską i skróty (np. „np.”, „godz.”) są czytane według pisowni; tekst w innym języku niż polski jest czytany polskimi regułami.

## 8. Połączenia dla integratora

### 8.1 Rejestr i nazwy

- `native/index.ts` dołącza `tools` z `native/media/index.ts` pod kluczem programu `media` (wykonane).
- `native/core/naming.ts` zawiera rodzinę `Media` i program `media`; listy w `native/core/README.md` (sekcja 10) i `native/docs/naming.md` są uzupełnione.
- Wymaganie A5 (`native/docs/requirements.md`) dopuszcza cztery zależności wykonawcze programu `media` decyzją Operatora; pozostałe programy nie mają zależności wykonawczych.
- Załącznik multimedialny narzędzia `SessionAttach` dostaje wskazanie polecenia `MediaRead` (interfejs `media` rejestru zbiorczego).

### 8.2 Interfejsy (`ExecutorOptions.services`)

| Nazwa | Typ | Kto dostarcza | Skutek braku |
|---|---|---|---|
| `media_backends` | `MediaBackends` | zbędne w zwykłej pracy; testy podstawiają zaślepki | program używa `sharedBackends` (moduły w procesie) |
| `media_model` | `SessionModelPort` | Code CLI: `describe({ kind, path, mime, question }, signal)` wysyła plik modelowi sesji jako treść multimodalną i zwraca tekst odpowiedzi | `image` zwraca dane bez opisu |
| `media_voice_client` | `VoiceClientPort` | klient okienkowy (sekcja 6) | `listen` i `talk` działają wyłącznie z plikiem; `speak` zapisuje plik |
| `media_voice_agent` | `VoiceAgentPort` | pętla Code CLI | `talk` kończy się `ERR service_missing`; `speak` wymaga parametru `text` |

`VoiceAgentPort` w pętli Code CLI: `message(treść)` wstawia treść jako wiadomość Operatora i rozpoczyna turę agenta (odpowiednik wpisania w pole czatu); `reply(sygnał)` zwraca obietnicę spełnianą tekstem odpowiedzi po zakończeniu tury agenta, odrzucaną po sygnale; `lastReply()` zwraca tekst ostatniej odpowiedzi agenta albo `null`.

### 8.3 Rola Operatora i pule

Polecenia `listen`, `talk` i `stop` mają znacznik `operator: true`; rolę nadaje wyłącznie kod obsługi czynności Operatora (`executor.submit(…, { role: "operator" })`). Polecenia `listen`, `speak`, `talk` należą do puli `voice` (limit `DANACO_TOOLS_CORE_WORK_POOL_LIMIT_VOICE`), więc długa rozmowa nie zajmuje limitu wspólnego. Rozmowa w strumieniu ustawia timer zadania na 10 minut (`context.timer`).

### 8.4 Zamknięcie

`sharedBackends(settings).close()` kończy wątek roboczy rozpoznawania tekstu; wątek nie podtrzymuje procesu, więc wywołanie jest opcjonalne.

## 9. Ustawienia Operatora

Zmienne `DANACO_TOOLS_MEDIA_<NAZWA>`; agent nie ma parametru, który je znosi.

| Zmienna | Znaczenie | Domyślnie |
|---|---|---|
| `ASSETS_DIR` | katalog zasobów modeli | `native/media/assets/store` |
| `ASSETS_VERIFY` | `full` (rozmiar i SHA-256) albo `size` | `full` |
| `THREADS` | liczba wątków obliczeń modeli mowy | 4 |
| `OCR_LANGUAGES` | domyślne języki rozpoznawania tekstu | `pol,eng` |
| `OCR_MAX_PAGES` | najwyższa liczba stron PDF w jednym wywołaniu | 50 |
| `PDF_DPI` | domyślna rozdzielczość rasteryzacji | 200 |
| `OCR_MAX_MEGAPIXELS` | największy obraz przekazywany do rozpoznawania, w milionach pikseli (1–100); większy jest pomniejszany | 12 |
| `OCR_PAGE_TIMEOUT_S` | limit czasu rozpoznawania jednej strony, obrazu albo klatki w sekundach (1–3600) | 120 |
| `MAX_FILE_MB` | największy plik wejściowy | 2048 |
| `AUDIO_MAX_S` | najdłuższy zakres transkrypcji | 14400 |
| `AUDIO_CHUNK_S` | długość odcinka transkrypcji | 28 |
| `VIDEO_MAX_FRAMES` | górna granica `max_frames` | 60 |
| `VOICE` | głos domyślny | `gosia` |
| `VOICE_MAX_CHARS` | najdłuższy tekst odczytu | 20000 |
| `TALK_SILENCE_MS` | cisza kończąca wypowiedź | 800 |
| `TALK_IDLE_S` | bezczynność kończąca dyktowanie i rozmowę | 300 |
| `TALK_MAX_UTTERANCE_S` | najdłuższa wypowiedź | 60 |
| `PARTIAL_MS` | odstęp transkrypcji częściowej | 2000 |
| `CACHE` | `0` wyłącza pamięć podręczną wyników | włączona |

## 10. Katalog sesji

```
$DANACO_SESSION/native/media/
├─ cache/<klucz>.json            wpis pamięci podręcznej wyniku
├─ ocr/<klucz>.json              strony, wiersze, pewność, położenie
├─ audio/<klucz>.json            transkrypcja: słowa z czasem, odcinki, język
├─ audio/<klucz>.srt             napisy
├─ video/<klucz>/frame-NNNN-<s>s.jpg   klatki kluczowe
├─ video/<klucz>/video.json      metadane, klatki, transkrypcja
├─ voice/state.json              sesje głosowe
├─ voice/events.jsonl            dziennik zdarzeń sesji głosowych
└─ voice/voice-N-work-M-T.wav    nagrania odczytu
```

## 11. Polecenie konsolowe

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp
bun native/media/cli.ts info nagranie.mp4
bun native/media/cli.ts ocr skan.pdf --pages 1-3 --languages pol,eng
bun native/media/cli.ts audio narada.m4a --start 60 --end 180
bun native/media/cli.ts video film.mp4 --interval 30 --max-frames 20
bun native/media/cli.ts speak "Dzień dobry." --voice darkman --rate 1.2
bun native/media/cli.ts listen dyktowanie.wav --target input
bun native/media/cli.ts talk pytanie.wav --reply "Tekst odpowiedzi agenta."
bun native/media/cli.ts voices
```

Sesję wskazuje `--session KATALOG` albo `DANACO_SESSION`. Polecenia `listen`, `talk` i `stop` wymagają terminala Operatora (terminal interaktywny, proces nieuruchomiony przez narzędzie) i dostają rolę Operatora; pozostałe działają bez roli. Kod wyjścia: 0 po sukcesie, 1 po błędzie polecenia, 2 po błędnym użyciu. W konsoli nie ma mikrofonu ani głośnika: wejściem jest plik dźwiękowy, wyjściem plik WAV w katalogu sesji, a odpowiedź agenta w `talk` podaje opcja `--reply`.

## 12. Testy

```bash
cd /danaco-nexus/danaco-projects/danaco-code-mcp/native
. /etc/profile.d/51-danaco-cache.sh
bun media/assets/prepare.ts          # raz: katalog zasobów dla testów modułów rzeczywistych
bun test media --coverage
```

| Plik | Zakres |
|---|---|
| `tests/read.test.ts` | `MediaRead` na zaślepkach modułów: polecenia, pamięć podręczna, limity, strażnica, ucięcie wyniku |
| `tests/voice.test.ts` | `MediaVoice` na zaślepkach: rola Operatora, strumienie z symulowanym klientem, transkrypcja częściowa, przerwanie odczytu, zatrzymanie, bezczynność na zegarze ręcznym |
| `tests/units.test.ts` | liczebniki, fonemy, język, dźwięk, typy plików, zasoby i polecenie przygotowania, ustawienia |
| `tests/backends.test.ts` | moduły rzeczywiste w procesie na plikach próbnych; pomijane, gdy katalog zasobów jest niepełny |
| `tests/cli.test.ts` | polecenie konsolowe |
| `tests/recheck.test.ts` | wynik niekompletny i pamięć podręczna, limit czasu strony, limit pikseli, kodowanie PNG i kontrola budowy plików, oznaczenie uszkodzenia w `info`, pliki pochodne `video`; na modułach rzeczywistych: przerwa pętli zdarzeń przy rasteryzacji (próg 50 ms, licznik w procesie), strona wzorcowa A4 w 300 dpi, odtworzenie wątków roboczych, brak zasobów modeli |
| `tests/damaged.test.ts` | pliki uszkodzone, ucięte, puste, bardzo krótkie i o błędnym rozszerzeniu dla każdego formatu; każdy format w osobnym procesie `tests/damaged-child.ts` z modułami rzeczywistymi: kod wyjścia 0, błąd narzędzia, a po nim poprawny odczyt w tym samym procesie |
| `tests/fixtures/make.ts` | skrypt odtwarzający pliki próbne `tekst.png`, `mowa.wav`, `film.mp4` (rasteryzacja PDFium, synteza i kodowanie w procesie) |

Testy nie korzystają z sieci; pliki tymczasowe powstają w `$TMPDIR` i są usuwane. Jedynymi procesami uruchamianymi przez testy są procesy testowe `bun tests/damaged-child.ts` pliku `tests/damaged.test.ts`: osobny proces potwierdza, że plik uszkodzony nie kończy procesu wyjątkiem.

## 13. Ograniczenia znane

- Rozpoznanie języka nagrania wynika z tekstu transkrypcji, nie z analizy dźwięku.
- Transkrypcja częściowa w strumieniu ponawia rozpoznanie całej dotychczasowej wypowiedzi; model nie pracuje przyrostowo.
- Nagranie jest dekodowane w całości do pamięci przed transkrypcją (ok. 230 MB na godzinę dźwięku).
- Biblioteka rozpoznawania tekstu przepisuje plik BMP bajt po bajcie (`tesseract.js`, `worker-script/utils/setImage.js`); obraz BMP powyżej około 5 Mpx nie kończył przez to rozpoznawania. Program nie przekazuje jej plików BMP: obraz jest dekodowany i podawany jako PNG.
- Plik ucięty jest odrzucany w całości, także wtedy, gdy jego początek dałoby się odczytać; nagranie WAV z rozmiarem 0 albo 0xFFFFFFFF w nagłówku (zapis strumieniowy) jest przyjmowane.
- Kontrola budowy nie obejmuje danych skompresowanych wewnątrz pliku; takie uszkodzenie wykrywa biblioteka dekodująca i zwraca `ERR decode_failed`. Biblioteki wypisują wtedy własne komunikaty diagnostyczne na standardowe wyjście błędów procesu.
- Synteza obejmuje wyłącznie język polski.
