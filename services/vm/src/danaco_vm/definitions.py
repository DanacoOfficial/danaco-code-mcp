# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/vm/src/danaco_vm/definitions.py
# Responsibility:   Definitions of the Vm tools: titles, input schemas, annotations, descriptions and server instructions per pool.
# Dependencies:     danaco_vm/pool_table.py, danaco_vm/legacy_names.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Definicje narzędzi Vm: tytuły, schematy wejścia, adnotacje, opisy w układzie kontraktu i instrukcje serwera dla każdej puli."""
from __future__ import annotations

from danaco_vm import legacy_names as legacy
from danaco_vm.pool_table import (GUI_POOLS, OPERATIONS, RENDER_FORMATS, RENDER_QUALITY, WINDOWS_POOLS, names_of,
                                 schema, tool_name)

READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
WRITE = {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": False}
DESTRUCTIVE = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True}

JOB = {"type": "string", "maxLength": 120,
       "description": "Identyfikator zadania (--zadanie): osobna sesja. Domyślnie 8 pierwszych znaków CLAUDE_CODE_SESSION_ID; "
                      "dla kilku sandboxów studia użyj <sesja8>-<nazwa>. Podawaj ten sam w każdym wywołaniu pracy."}
PROFILE_STUDIO = {"type": "string", "enum": list(legacy.STUDIO_PROFILES),
                  "description": "Profil sandboxa: graphics, web, 3d, animation, video. "
                                 "Wymagany przy start; przy kilku otwartych sandboxach wskazuje właściwy."}
SHELLS = {"windows": "PowerShell (ssh) w C:\\praca", "windows-arm": "PowerShell (ssh) w C:\\praca", "android": "powłoka urządzenia (root)",
          "linux": "bash w /home/danaco/praca", "design-studio": "bash w /praca sandboxa"}
ORDER = ("info", "status", "start", "stop", "exec", "upload", "get", "screenshot", "input", "install", "run", "ui", "logcat", "sheet", "render",
         "preview", "profile")
VNC_DESCRIPTION = ("Akcje: {action: move, x, y} | {action: click, button: 1|3} | {action: type, text} | "
                   "{action: paste, text} | {action: key, key} | {action: pause, seconds}.")
TOUCH_DESCRIPTION = ("Akcje: {action: tap, x, y} | {action: swipe, x, y, x2, y2} | {action: type, text (ASCII)} | "
                     "{action: key, key: wstecz|home|enter}.")


def with_job(props: dict) -> dict:
    """Zwraca właściwości schematu z polem `job` (identyfikator zadania) na początku."""
    return {"job": JOB, **props}


def start_input(pool: str) -> tuple[dict, list[str]]:
    """Zwraca właściwości i pola wymagane schematu Start: czekanie w kolejce, profil urządzenia Androida albo profil i projekt studia."""
    props: dict = {"wait_s": {"type": "integer", "minimum": 0, "maximum": 86400, "description": "Najdłuższe czekanie w kolejce w sekundach (--czekaj)."}}
    if pool == "android":
        props["profile"] = {"type": "string", "enum": list(legacy.ANDROID_PROFILES), "description": "Profil urządzenia (domyślnie phone)."}
    if pool == "design-studio":
        props["profile"] = PROFILE_STUDIO
        props["project"] = {"type": "string", "maxLength": 4096,
                            "description": "Katalog projektu z /danaco-nexus/danaco-projects (widoczny w sandboksie jako /projekt, tylko do odczytu)."}
        return props, ["profile", "project"]
    return props, []


def exec_input(pool: str) -> dict:
    """Zwraca właściwości schematu Exec: polecenie powłoki puli, limit czasu i, w pulach Windows, wykonanie w oknie sesji pulpitu."""
    props = {"command": {"type": "string", "minLength": 1, "maxLength": 20000, "description": f"Polecenie: {SHELLS[pool]}."},
             "timeout_s": {"type": "integer", "minimum": 1, "maximum": 7200, "description": "Limit czasu polecenia w maszynie w sekundach (--czas)."}}
    if pool in WINDOWS_POOLS:
        props["desktop"] = {"type": "boolean", "default": False, "description": "Wykonaj w oknie sesji pulpitu (--pulpit)."}
    return props


def session_tools(pool: str, n: dict[str, str], profile: dict) -> dict:
    """Zwraca definicje operacji sesji wspólnych dla wszystkich pul: Info, Status, Start, Stop, Exec, Get i Upload."""
    start_props, start_required = start_input(pool)
    return {
        "info": ("Opis maszyny i skill", f"Zwraca opis puli {pool} i skill maszyny ({legacy.POOL_SKILLS[pool]}). Odczyt skilla jest "
                 f"obowiązkowy przed {n['start']} i {n['exec']} w sesji.", schema({"include_skill": {"type": "boolean", "default": True,
                 "description": "Czy dołączyć treść SKILL.md. Domyślnie true."}}), READ_ONLY),
        "status": ("Stan strefy", "Stan strefy: gniazda, sesje, kolejka, wzorzec, wolne miejsce (danaco-vm stan). "
                   "Nie uruchamia maszyny.", schema(with_job(profile)), READ_ONLY),
        "start": ("Start sesji", "Sesja z czystego wzorca (danaco-vm start); czeka w kolejce, gdy gniazda zajęte. "
                  "Zajmuje gniazdo do stop.", schema(with_job(start_props), start_required), WRITE),
        "stop": ("Koniec sesji", f"Kończy sesję: maszyna i wszystkie jej dane znikają. Najpierw pobierz wyniki ({n['get']}).",
                 schema(with_job(profile)), DESTRUCTIVE),
        "exec": ("Polecenie w maszynie", f"Wykonuje polecenie w maszynie: {SHELLS[pool]}. Zwraca kod wyjścia i wyjście.",
                 schema(with_job({**exec_input(pool), **profile}), ["command"]), DESTRUCTIVE),
        "get": ("Pobranie wyników", f"Pobiera pliki z katalogu pracy maszyny (ścieżki względne) do katalogu docelowego "
                f"(danaco-vm pobierz). Wykonaj przed {n['stop']}.", schema(with_job({
                    "paths": {"type": "array", "minItems": 1, "maxItems": 100, "items": {"type": "string", "minLength": 1},
                              "description": "Ścieżki względne wobec katalogu pracy maszyny (gwiazdka dozwolona w nazwie)."},
                    "target_dir": {"type": "string", "maxLength": 4096, "description": "Katalog docelowy na serwerze (--do)."},
                    **profile}), ["paths", "target_dir"]), WRITE),
        "upload": ("Wysłanie plików do maszyny", "Wysyła zawartość katalogu serwera do katalogu pracy maszyny "
                   f"(danaco-vm przeslij; bez dowiązań). Para z {n['get']}.", schema(with_job({
                       "source_dir": {"type": "string", "maxLength": 4096, "description": "Katalog na serwerze do wysłania."},
                       "replace": {"type": "boolean", "default": False, "description": "Kopia lustrzana (--zastap)."},
                       **profile}), ["source_dir"]), WRITE),
    }


def screen_tools(pool: str, profile: dict) -> dict:
    """Zwraca definicje operacji ekranu pul z grafiką: Screenshot i Input (dotyk w Androidzie, mysz i klawiatura w pozostałych pulach)."""
    if pool not in GUI_POOLS:
        return {}
    actions = TOUCH_DESCRIPTION if pool == "android" else VNC_DESCRIPTION
    return {
        "screenshot": ("Zrzut ekranu", "Zrzut ekranu maszyny (danaco-vm ekran) zapisany do pliku PNG i zwrócony jako obraz.",
                       schema(with_job({"path": {"type": "string", "maxLength": 4096, "description": "Plik PNG do zapisu. Domyślnie w $TMPDIR."},
                                        **profile})), WRITE),
        "input": ("Mysz, klawiatura, dotyk", "Wejście na ekran maszyny. " + actions,
                  schema(with_job({"actions": {"type": "array", "minItems": 1, "maxItems": 50, "items": {"type": "object"}, "description": actions},
                                   **profile}), ["actions"]), WRITE),
    }


def android_tools(n: dict[str, str]) -> dict:
    """Zwraca definicje operacji urządzenia Androida: Install, Run, Ui i Logcat."""
    return {
        "install": ("Instalacja APK/AAB", f"Instaluje plik APK albo AAB z katalogu wysłanego przez {n['upload']} "
                    "(danaco-vm instaluj).", schema(with_job({"file": {"type": "string", "maxLength": 4096,
                    "description": f"Nazwa pliku .apk lub .aab z katalogu wysłanego przez {n['upload']}."}}), ["file"]), WRITE),
        "run": ("Uruchomienie aplikacji", "Uruchamia aplikację (danaco-vm uruchom).", schema(with_job({
            "package": {"type": "string", "maxLength": 300, "description": "Nazwa pakietu."},
            "activity": {"type": "string", "maxLength": 300, "description": "Aktywność; domyślnie startowa."}}), ["package"]), WRITE),
        "ui": ("Drzewo interfejsu", f"Elementy interfejsu ze współrzędnymi środka do {n['input']} (danaco-vm ui).", schema(with_job({})), READ_ONLY),
        "logcat": ("Dziennik logcat", "Dziennik i bufor awarii (danaco-vm logcat).", schema(with_job({
            "package": {"type": "string", "maxLength": 300, "description": "Zawęża do pakietu."},
            "lines": {"type": "integer", "minimum": 1, "maximum": 100000, "description": "Liczba linii (--linie)."},
            "filter": {"type": "string", "maxLength": 500, "description": "Znaczniki logcat, np. 'flutter:V *:S' (--filtr)."}})), READ_ONLY),
    }


def render_input(profile: dict) -> dict:
    """Zwraca schemat wejścia operacji Render sandboxa studia: zlecenie, lista, anulowanie, odbiór i opcje renderu."""
    return schema(with_job({
        "path": {"type": "string", "maxLength": 4096, "description": "Plik albo katalog w /praca do renderu."},
        "list": {"type": "boolean", "default": False, "description": "Lista renderów konta (--lista)."},
        "all": {"type": "boolean", "default": False, "description": "Z list: także starsze (--wszystkie)."},
        "wait_s": {"type": "integer", "minimum": 0, "maximum": 86400, "description": "Z list: czekanie na koniec (--czekaj)."},
        "cancel_id": {"type": "string", "maxLength": 120, "description": "Identyfikator renderu do anulowania."},
        "fetch_id": {"type": "string", "maxLength": 120, "description": "Identyfikator renderu do odbioru (z target_dir)."},
        "target_dir": {"type": "string", "maxLength": 4096, "description": "Katalog docelowy odbioru (--do)."},
        "samples": {"type": "integer", "minimum": 1, "maximum": 100000, "description": "Próbki (--probki)."},
        "resolution": {"type": "string", "maxLength": 20, "description": "Rozdzielczość WxH."},
        "frames": {"type": "string", "maxLength": 40, "description": "Zakres klatek A-B."},
        "format": {"type": "string", "enum": list(RENDER_FORMATS), "description": "Format wyjścia."},
        "quality": {"type": "string", "enum": list(RENDER_QUALITY), "description": "Jakość HyperFrames (--jakosc)."},
        "fps": {"type": "integer", "minimum": 1, "maximum": 240},
        "crf": {"type": "integer", "minimum": 0, "maximum": 63}, **profile}))


def studio_tools(n: dict[str, str], profile: dict) -> dict:
    """Zwraca definicje operacji sandboxa studia: Render, Sheet, Preview i Profile."""
    return {
        "render": ("Render finalny", "Render finalny poza gniazdem (danaco-vm renderuj): zlecenie (path), list, cancel_id "
                   "albo fetch_id z target_dir; dokładnie jeden tryb. Opcje .blend: samples, resolution WxH, frames A-B, format "
                   "png|exr, fps, crf; HyperFrames: quality draft|looks|delivery, format mp4|webm|mov, fps; .kdenlive: crf.", render_input(profile), WRITE),
        "sheet": ("Arkusz podglądu", "Bieżący arkusz podglądu profilu (danaco-vm arkusz): target zapisuje PNG "
                  "studio-arkusz-<id>.png do katalogu albo pliku i zwraca JSON (arkusz_id, ocena, plik); state=true zwraca sam JSON. "
                  f"Obejrzenie arkusza jest wymagane przed {n['get']}.", schema(with_job({
                      "target": {"type": "string", "maxLength": 4096, "description": "Katalog albo plik PNG (--do)."},
                      "state": {"type": "boolean", "default": False, "description": "Tylko JSON, bez pliku (--stan)."},
                      "file": {"type": "string", "maxLength": 4096, "description": "Ścieżka względna wobec /praca: arkusz tego pliku (--plik)."},
                      "wait_s": {"type": "integer", "minimum": 0, "maximum": 3600, "description": "Czekanie na budowę arkusza (--czekaj)."},
                      **profile})), WRITE),
        "preview": ("Podgląd sandboxa", "Tunel SSH i adres noVNC podglądu (danaco-vm podglad).", schema(with_job(profile)), READ_ONLY),
        "profile": ("Zmiana profilu", "Zmienia narzędzie główne w obrębie rodzaju sandboxa; pliki w /praca zostają "
                    "(danaco-vm zmien-profil).", schema(with_job({"new_profile": PROFILE_STUDIO, **profile}), ["new_profile"]), WRITE),
    }


def base_definitions(pool: str) -> dict:
    """Zwraca słownik, który przypisuje operacji krotkę (tytuł, opis podstawowy, schemat wejścia, adnotacje) dla jednej puli."""
    studio = pool == "design-studio"
    n = {operation: tool_name(pool, operation) for operation in OPERATIONS[pool]}
    profile = {"profile": PROFILE_STUDIO} if studio else {}
    tools = {**session_tools(pool, n, profile), **screen_tools(pool, profile)}
    if pool == "android":
        tools.update(android_tools(n))
    if studio:
        tools.update(studio_tools(n, profile))
    return {operation: tools[operation] for operation in ORDER if operation in tools}


# Wskazówki do opisów przypisują operacji parę (pierwszy wiersz opisu, zdanie „NIE …” z nazwami narzędzi puli w nawiasach klamrowych).
GUIDES = {
    "info": ("Zwraca opis maszyny wirtualnej tej puli i jej skill; odczyt skilla jest obowiązkowy przed {start} i {exec}.",
             "NIE należy używać do operacji na maszynie; służą do tego pozostałe narzędzia tej puli."),
    "status": ("Pokazuje stan strefy maszyn: gniazda, sesje, kolejkę, wzorzec i wolne miejsce, bez uruchamiania maszyny.",
               "NIE należy używać do uruchomienia sesji; służy do tego {start}."),
    "start": ("Uruchamia sesję maszyny z czystego wzorca; przy zajętych gniazdach czeka w kolejce.",
              "NIE należy używać, gdy sesja już działa; jej stan pokazuje {status}."),
    "stop": ("Kończy sesję: maszyna i wszystkie jej dane znikają bezpowrotnie.",
             "NIGDY nie należy używać przed pobraniem wyników narzędziem {get}."),
    "exec": ("Wykonuje polecenie w maszynie i zwraca kod wyjścia oraz wyjście polecenia.",
             "NIE należy używać do wysyłania plików; służy do tego {upload}."),
    "upload": ("Wysyła zawartość katalogu serwera do katalogu pracy maszyny.",
               "NIE należy używać do pobierania wyników; służy do tego {get}."),
    "get": ("Pobiera pliki z katalogu pracy maszyny do katalogu na serwerze; wykonywane przed {stop}.",
            "NIE należy używać po {stop}; dane maszyny już nie istnieją."),
    "screenshot": ("Zapisuje zrzut ekranu maszyny do pliku PNG i zwraca go jako obraz.",
                   "NIE należy używać do sterowania maszyną; służy do tego {input}."),
    "input": ("Wysyła na ekran maszyny ruchy myszy, klawisze albo dotyk (lista do 50 akcji).",
              "NIE należy używać do poleceń powłoki; służy do tego {exec}."),
    "install": ("Instaluje plik APK albo AAB wysłany wcześniej narzędziem {upload}.",
                "NIE należy używać do uruchomienia aplikacji; służy do tego {run}."),
    "run": ("Uruchamia zainstalowaną aplikację na urządzeniu.",
            "NIE należy używać do instalacji pliku; służy do tego {install}."),
    "ui": ("Zwraca elementy interfejsu urządzenia ze współrzędnymi środka dla narzędzia {input}.",
           "NIE należy używać do odczytu dziennika; służy do tego {logcat}."),
    "logcat": ("Zwraca dziennik logcat i bufor awarii urządzenia, opcjonalnie dla jednego pakietu.",
               "NIE należy używać do odczytu elementów interfejsu; służy do tego {ui}."),
    "sheet": ("Zwraca bieżący arkusz podglądu profilu sandboxa jako plik PNG albo sam stan w JSON.",
              "NIE należy używać do pobierania wyników; służy do tego {get}, które wymaga obejrzenia arkusza."),
    "render": ("Zleca render finalny poza gniazdem albo wypisuje, anuluje i odbiera zlecone rendery.",
               "NIE należy używać do podglądu roboczego; służy do tego {preview}."),
    "preview": ("Zwraca tunel SSH i adres noVNC podglądu sandboxa.",
                "NIE należy używać do renderu finalnego; służy do tego {render}."),
    "profile": ("Zmienia narzędzie główne sandboxa w obrębie jego rodzaju; pliki w /praca zostają.",
                "NIE należy używać do zmiany projektu; wymaga to nowego {start}."),
}
GUIDE_COMMON = ("Pole `job` wskazuje sesję; domyślnie to 8 pierwszych znaków identyfikatora sesji Code CLI, a w pracy z kilkoma "
                "sandboxami studia należy podawać to samo `job` w każdym wywołaniu.")
FIELD_TEXT = {"fps": "Liczba klatek na sekundę. Domyślnie brak (wartość projektu).",
              "crf": "Współczynnik jakości CRF od 0 do 63 (mniejszy daje lepszą jakość). Domyślnie brak (wartość projektu)."}


def describe_tool(pool: str, operation: str, base: str) -> str:
    """Zwraca opis w układzie kontraktu: pierwszy wiersz, `# Instrukcje` (opis podstawowy i zasady wspólne), zdanie `NIE …`."""
    refs = {key: f"`{value}`" for key, value in names_of(pool).items()}
    summary, not_for = GUIDES[operation]
    points = [base.strip(), GUIDE_COMMON]
    if operation in ("start", "exec"):
        points.append(f"Przed pierwszym użyciem w sesji należy odczytać skill maszyny narzędziem {refs['info']} (include_skill=true).")
    return summary.format(**refs) + "\n\n# Instrukcje\n" + "\n".join(f"- {point}" for point in points) + "\n\n" + not_for.format(**refs)




INSTRUCTIONS_COMMON = (
    "Maszyny wirtualne Danaco (pule: windows — Windows 11, windows-arm — Windows 11 ARM64, android — Android 15, linux — Debian 13, design-studio — sandbox projektowy): "
    "jednorazowa sesja z czystego wzorca, po `Vm<Pula>Stop` znika cała. Wykaz pul i ich skille daje `VmCatalog`. Przed pierwszym "
    "`Vm<Pula>Start` i `Vm<Pula>Exec` w sesji odczytaj skill maszyny narzędziem `Vm<Pula>Info` (include_skill=true); to wymóg procedury "
    "(hook konta blokuje bez odczytu skilla polecenie `danaco-vm` w `Bash`, narzędzi Vm nie). Kolejność: Status → Start → Upload → praca → Get wyników → Stop. Wyniki pobieraj PRZED Stop. "
    "Pole `job` (--zadanie) wskazuje sesję; domyślnie to 8 pierwszych znaków identyfikatora sesji Code CLI."
)
INSTRUCTIONS_POOL = {
    "windows": "`VmWindowsExec` wykonuje PowerShell w C:\\praca (desktop=true: w oknie sesji pulpitu); `VmWindowsScreenshot` 1280×800; "
               "`VmWindowsInput`: mysz i klawiatura.",
    "windows-arm": "Windows 11 ARM64 w emulacji aarch64 (wolniejsza niż windows): `VmWindowsArmExec` wykonuje PowerShell w C:\\praca; "
                   "programów ARM64 nie buduj tu, tylko krzyżowo w puli windows, a tu uruchamiaj testy.",
    "android": "`VmAndroidStart` przyjmuje profil phone|tablet; `VmAndroidExec` to powłoka urządzenia (root); `VmAndroidScreenshot` "
               "i `VmAndroidInput` (dotyk, przesunięcie, tekst ASCII, klawisze).",
    "linux": "Debian 13 bez grafiki, sudo bez hasła w maszynie; `VmLinuxExec` to bash w /home/danaco/praca; brak zrzutu ekranu i wejścia.",
    "design-studio": "Sandbox z ekranem; `VmDesignStudioStart` wymaga profilu (graphics|web|3d|animation|video) i katalogu projektu; "
                     "`VmDesignStudioExec` to bash w /praca; przy kilku sandboxach podawaj `profile`.",
}


def instructions() -> str:
    return " ".join([INSTRUCTIONS_COMMON, *INSTRUCTIONS_POOL.values()])

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
