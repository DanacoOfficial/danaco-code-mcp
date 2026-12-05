# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/files/src/danaco_files/write_tools.py
# Responsibility:   Narzędzia zapisu programu Files.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Narzędzia zapisu programu Files: `Write`, `Edit`, `NotebookEdit`.

Moduł rejestruje się przez listę `TOOLS` (obiekty `mcp_core.ToolSpec`); serwer ładuje go przez `tool_specs()` jak `read_tools`.
Tylko biblioteka standardowa. Interfejsy zewnętrzne:
- `mcp_core`: `ToolSpec`, `ToolResult`, `ToolError`, `setting`, `read_tool_hint`;
- `mcp_guard`: `check_path(op, path)` przed każdym dotknięciem systemu plików;
- `state`: `record_read(session, path, sha256, mtime)` i `get_read(session, path)` — rejestr odczytów sesji; ładowany
  leniwie, a gdy modułu brak, zapis istniejącego pliku wymaga `expect_sha256`.

Zasady wspólne:
- zapis atomowy: plik tymczasowy w katalogu docelowym + `os.replace`; zachowane prawa, konto i grupa pliku, atrybuty rozszerzone, EOL i BOM;
- „plik zmieniony od odczytu”: skrót pliku z rejestru odczytów (albo `expect_sha256`) musi zgadzać się z bieżącym; brak odczytu w sesji
 na odmowa (`DANACO_CODE_MCP_FILES_STALE_CHECK=0` wyłącza); tuż przed podmianą sprawdzana jest niezmienność pliku;
- kopia zapasowa: pole `backup` (wspólne dla wszystkich trzech narzędzi) albo zmienna `DANACO_CODE_MCP_FILES_BACKUP`; katalog kopii
  `DANACO_CODE_MCP_FILES_BACKUP_DIR` (domyślnie podkatalog katalogu stanu); żądana kopia, która nie powstała, przerywa zapis;
- edycja transakcyjna: wszystkie zmiany liczone na buforze w pamięci, na dysk trafia wynik albo nic;
- wynik zgodny z kontraktem czystego wyniku : potwierdzenia jednowierszowe, bez echa wejścia.
"""
from __future__ import annotations

import ast
import base64
import binascii
import bisect
import codecs
import collections
import contextlib
import dataclasses
import difflib
import errno
import fnmatch
import glob
import hashlib
import itertools
import json
import os
import re
import secrets
import stat
import tempfile
import threading
import time
from collections.abc import Collection, Iterator, Sequence
from typing import Any, Literal, NoReturn, overload
from xml.parsers import expat

from danaco_core import cache
from danaco_core import mcp_core as core
from danaco_core import mcp_environment
from danaco_core import mcp_guard
from danaco_files import events
import tomllib

AREA = "FILES"
DEFAULT_MAX_BYTES = 10 * 1024 * 1024
MAX_EDITS = 200
MAX_MATCHES = 100000
DEFAULT_ENCODINGS = ("utf-8", "cp1250", "iso-8859-2")
HEX = re.compile(r"^[0-9a-fA-F]{8,64}$")
CELL_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
BYTE_ORDER_MARKS = (
    (codecs.BOM_UTF32_LE, "utf-32-le"), (codecs.BOM_UTF32_BE, "utf-32-be"), (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"), (codecs.BOM_UTF8, "utf-8"),
)
DIFF_MAX_CHARS = 1024 * 1024
DIFF_MAX_LINES = 20000
STAT_EXACT_LINES = 4000
SECRET_NAME_PATTERNS = (".env", ".env.*", "*.env", "*credentials*", "*secret*", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks",
                        "*.keystore", "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", ".netrc", ".npmrc", ".pgpass")
LINK_UNSUPPORTED = (errno.EPERM, errno.ENOTSUP, errno.ENOSYS, errno.EMLINK)


def _opt(param: str, call_value: Any = None, default: Any = None, kind: str = "str", choices: Collection[str] | None = None) -> Any:
    return core.setting(AREA, param, call_value, default, kind, choices)


def _fail(code: str, message: str, hint: str = "") -> NoReturn:
    raise core.ToolError(code, _clip(message, 400), _clip(hint, 200))


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def _plural(count: int, one: str, few: str, many: str) -> str:
    if count == 1:
        return f"{count} {one}"
    if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
        return f"{count} {few}"
    return f"{count} {many}"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@overload
def _string(arg: dict, name: str, required: Literal[True], non_blank: bool = False) -> str: ...


@overload
def _string(arg: dict, name: str, required: bool = False, non_blank: bool = False) -> str | None: ...


def _string(arg: dict, name: str, required: bool = False, non_blank: bool = False) -> str | None:
    """Napis bez obcinania białych znaków (treść i fragmenty plików muszą pozostać nienaruszone)."""
    value = arg.get(name)
    if value is None:
        if required:
            raise core.ArgumentError(f"Pole {name} jest wymagane.")
        return None
    if not isinstance(value, str):
        raise core.ArgumentError(f"Pole {name} musi być napisem.")
    if non_blank and not value.strip():
        raise core.ArgumentError(f"Pole {name} nie może być puste.")
    return value


def _hex_argument(arg: dict, name: str) -> str:
    value = arg.get(name)
    if value is None or value == "":
        return ""
    if not isinstance(value, str) or not HEX.match(value.strip()):
        raise core.ArgumentError(f"Pole {name} musi być skrótem sha256 zapisanym szesnastkowo (8 do 64 znaków).")
    return value.strip().lower()


def _optional_int(arg: dict, name: str, low: int, high: int) -> int | None:
    if arg.get(name) is None:
        return None
    return core.integer_argument(arg, name, 0, low, high)


def _int_pair(arg: dict, name: str) -> tuple[int, int] | None:
    value = arg.get(name)
    if value is None:
        return None
    if (not isinstance(value, list) or len(value) != 2 or any(isinstance(v, bool) or not isinstance(v, int) for v in value)
            or value[0] < 0 or value[1] < value[0]):
        raise core.ArgumentError(f"Pole {name} musi być parą liczb całkowitych [od, do] z od <= do.")
    return value[0], value[1]


def _octal(arg: dict) -> int | None:
    value = arg.get("mode_octal")
    if value is None or value == "":
        return None
    text = str(value).strip().lower().removeprefix("0o")
    if not re.fullmatch(r"[0-7]{1,4}", text):
        raise core.ArgumentError("Pole mode_octal musi być prawami w zapisie ósemkowym, np. 0644.")
    return int(text, 8)


def _under(path: str, root: str) -> bool:
    root = root.rstrip("/") or "/"
    return path == root or path.startswith(root + "/") or root == "/"


_LOCKS_GUARD = threading.Lock()
_LOCKS: dict[str, threading.Lock] = {}


@contextlib.contextmanager
def _path_lock(path: str) -> Iterator[None]:
    """Jedna operacja zapisu na plik naraz w procesie (odczyt-zmiana-zapis jest wtedy spójny)."""
    with _LOCKS_GUARD:
        lock = _LOCKS.setdefault(path, threading.Lock())
    with lock:
        yield


class _NoState:
    """Zastępnik rejestru odczytów, gdy moduł `state` nie jest dostępny."""

    @staticmethod
    def record_read(*args: Any, **kwargs: Any) -> None:
        return None

    @staticmethod
    def get_read(*args: Any, **kwargs: Any) -> None:
        return None


def files_state() -> Any:
    try:
        from danaco_files import state as module
    except ImportError:
        return _NoState
    return module


def _register(session: str, path: str, data: bytes, st: os.stat_result) -> None:
    """Po własnym zapisie plik liczy się jako odczytany w nowej postaci (kolejne edycje nie wymagają ponownego odczytu)."""
    try:
        files_state().record_read(session, path, _sha(data), st.st_mtime)
    except (OSError, ValueError, TypeError, KeyError) as error:  # Rejestr nie może przerwać udanego zapisu.
        mcp_guard.audit({"event": "register_failed", "reason": error.__class__.__name__})


def _check_fresh(session: str, path: str, raw: bytes, expect_sha: str) -> dict | None:
    """Wykonuje kontrolę „zmieniony od odczytu” na skrócie wskazanym jawnie albo z rejestru odczytów sesji.

    Zwraca wpis rejestru (None, gdy kontrola opiera się na expect_sha256 albo jest wyłączona)."""
    current = _sha(raw)
    read_hint = core.read_tool_hint()
    if expect_sha:
        if not current.startswith(expect_sha):
            _fail("stale", "Skrót pliku różni się od expect_sha256: plik został zmieniony.",
                  f"Odczytaj plik ponownie narzędziem {read_hint} i powtórz zmianę.")
        return None
    if not _opt("STALE_CHECK", default=True, kind="bool"):
        return None
    entry = files_state().get_read(session, path)
    if entry is None:
        _fail("stale", "Plik nie był odczytany w tej sesji; zapis istniejącego pliku wymaga wcześniejszego odczytu.",
              f"Odczytaj plik narzędziem {read_hint} albo podaj expect_sha256.")
    if entry.get("sha256") != current:
        _fail("stale", "Plik został zmieniony po ostatnim odczycie w tej sesji.",
              f"Odczytaj plik ponownie narzędziem {read_hint} i powtórz zmianę.")
    return entry


def covered(ranges, first: int, last: int) -> bool:
    """Czy wiersze first…last (od 1) mieszczą się w sumie odczytanych zakresów [od, do]."""
    position = first
    for start, end in sorted(ranges or []):
        if start <= position <= end:
            position = end + 1
    return position > last


def require_read_lines(entry: dict, text: str, ops: list) -> None:
    """Odczyt częściowy uprawnia do edycji przez old_string; operacje na numerach wierszy wymagają odczytanych zakresów."""
    ranges = entry.get("ranges")
    lines = text_lines(text)
    for op in ops:
        if op.kind == "lines":
            first, last = op.line_range
        elif op.kind == "insert":
            if op.anchor:
                try:
                    first = last = anchor_line(text, lines, op) + 1
                except EditProblem:
                    continue
            elif op.at_line is not None:
                first = last = min(op.at_line, len(lines))
            else:
                continue
        else:
            continue
        if not covered(ranges, first, last):
            _fail("stale", f"Wiersze {first}–{last} nie były odczytane w tej sesji (odczyt częściowy).",
                  f"Odczytaj te wiersze narzędziem {core.read_tool_hint()} albo użyj old_string.")


@dataclasses.dataclass
class TextDocument:
    """Klasa opisuje plik tekstowy: surowe bajty, tekst roboczy (EOL CRLF sprowadzone do LF), kodowanie, BOM i styl końców wierszy."""

    raw: bytes
    text: str          # Pole zawiera tekst roboczy; dla plików z samym CRLF kod zamienia końce wierszy na LF.
    encoding: str
    byte_order_mark: bytes
    eol: str           # Lf | crlf | mixed | none.

    def encode(self, work: str) -> bytes:
        """Zwraca bajty pliku dla tekstu roboczego: EOL, kodowanie i BOM jak w pliku wejściowym."""
        body = work.replace("\n", "\r\n") if self.eol == "crlf" else work
        try:
            return self.byte_order_mark + body.encode(self.encoding)
        except UnicodeEncodeError:
            _fail("invalid_argument", f"Treść zawiera znaki niedostępne w kodowaniu {self.encoding} pliku.",
                  "Zmień treść albo zapisz plik w utf-8 narzędziem Write z encoding=utf-8.")


def detect_eol(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    cr = text.count("\r") - crlf
    if not (crlf or lf or cr):
        return "none"
    if crlf and not lf and not cr:
        return "crlf"
    if lf and not crlf and not cr:
        return "lf"
    return "mixed"


def _split_byte_order_mark(raw: bytes) -> tuple[bytes, str, bytes]:
    """Zwraca krotkę (BOM, kodowanie, treść bez BOM); bez BOM przyjmuje kodowanie utf-8."""
    for mark, name in BYTE_ORDER_MARKS:
        if raw.startswith(mark):
            return mark, name, raw[len(mark):]
    return b"", "utf-8", raw


def _reject_binary(body: bytes) -> None:
    head = body[:8192]
    controls = sum(1 for b in head if b < 9 or 13 < b < 32)
    if b"\x00" in head or (head and controls / len(head) > 0.1):
        _fail("binary", "Plik jest binarny; narzędzie edytuje wyłącznie pliki tekstowe.",
              "Do zapisu bajtów użyj Write z encoding=base64.")


def decode_bytes(raw: bytes) -> tuple[str, str, bytes]:
    """Zwraca krotkę (tekst, kodowanie, BOM); plik binarny kończy się błędem ToolError(binary)."""
    mark_bytes, encoding, body = _split_byte_order_mark(raw)
    if encoding == "utf-8":
        _reject_binary(body)
    if mark_bytes:
        candidates = [encoding]
    else:
        configured = _opt("READ_ENCODING_FALLBACK", kind="list") or DEFAULT_ENCODINGS
        candidates = ["utf-8"] + [name for name in configured if name != "utf-8"]
    for candidate in candidates:
        try:
            return body.decode(candidate), candidate, mark_bytes
        except (UnicodeDecodeError, LookupError):
            continue
    _fail("binary", "Plik nie jest poprawnym tekstem w znanym kodowaniu (utf-8, cp1250, iso-8859-2).",
          "Do zapisu bajtów użyj Write z encoding=base64.")


def load_doc(raw: bytes) -> TextDocument:
    text, encoding, mark_bytes = decode_bytes(raw)
    eol = detect_eol(text)
    return TextDocument(raw, text.replace("\r\n", "\n") if eol == "crlf" else text, encoding, mark_bytes, eol)


def read_error(error: OSError) -> NoReturn:
    if isinstance(error, PermissionError):
        _fail("permission", "Brak prawa odczytu pliku.")
    if isinstance(error, (FileNotFoundError, NotADirectoryError)):
        _fail("not_found", "Plik nie istnieje.")
    _fail("invalid_argument", f"Nie można odczytać pliku: {error.strerror or error.__class__.__name__}.")


def read_file(path: str, max_bytes: int) -> tuple[bytes, os.stat_result] | None:
    """Bajty i stat istniejącego pliku zwykłego; None, gdy pliku nie ma."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return None
    except OSError as error:
        read_error(error)
    if stat.S_ISDIR(st.st_mode):
        _fail("invalid_argument", "Ścieżka wskazuje katalog, a nie plik.")
    if not stat.S_ISREG(st.st_mode):
        _fail("invalid_argument", "Ścieżka wskazuje obiekt, który nie jest plikiem zwykłym.")
    if st.st_size > max_bytes:
        _fail("too_large", f"Plik ma {st.st_size} B i przekracza limit {max_bytes} B (DANACO_CODE_MCP_FILES_MAX_BYTES).")
    try:
        with open(path, "rb") as stream:
            return stream.read(), st
    except OSError as error:
        read_error(error)


def check_result_size(size: int) -> None:
    if size > max_bytes():
        _fail("too_large", f"Wynik ma {size} B i przekracza limit {max_bytes()} B (DANACO_CODE_MCP_FILES_MAX_BYTES).")


def max_bytes() -> int:
    return int(_opt("MAX_BYTES", default=DEFAULT_MAX_BYTES, kind="int"))


def resolve_target(tool: str, file_path: str) -> str:
    """Ścieżka rozwiązana po `mcp_guard.check_path("write", …)` i kontroli korzeni `DANACO_CODE_MCP_FILES_ROOTS_ALLOWED`."""
    real = mcp_guard.check_path("write", file_path, tool=tool)
    roots = _opt("ROOTS_ALLOWED", kind="list")
    if roots and not any(_under(real, os.path.realpath(os.path.expanduser(root))) for root in roots):
        mcp_guard.audit({"event": "path", "tool": tool, "op": "write", "decision": "deny", "reason": "outside_roots"})
        raise mcp_guard.PolicyDenied("Zapis poza katalogami dozwolonymi (DANACO_CODE_MCP_FILES_ROOTS_ALLOWED).")
    return real


def _copy_xattrs(source: str, target: str) -> None:
    try:
        names = os.listxattr(source)
    except (OSError, AttributeError):
        return
    for name in names:
        try:
            os.setxattr(target, name, os.getxattr(source, name))
        except OSError:
            continue


def _sync_directory(directory: str) -> None:
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def process_umask() -> int:
    """Zwraca maskę tworzenia plików procesu, odczytaną bez jej zmiany."""
    try:
        with open("/proc/self/status", encoding="ascii") as stream:
            for line in stream:
                if line.startswith("Umask:"):
                    return int(line.split()[1], 8)
    except (OSError, ValueError):
        pass
    return 0o022


@contextlib.contextmanager
def permission_errors(action: str):
    """Zamienia PermissionError operacji `action` na ToolError z kodem `permission` (bez surowego komunikatu Pythona)."""
    try:
        yield
    except PermissionError:
        _fail("permission", f"Brak uprawnień: {action}.", "Sprawdź prawa pliku i katalogu albo użyj innej ścieżki.")


def verify_unchanged(current: os.stat_result, existing: os.stat_result) -> None:
    if (current.st_mtime_ns, current.st_size, current.st_ino) != (existing.st_mtime_ns, existing.st_size, existing.st_ino):
        _fail("stale", "Plik zmienił się w trakcie operacji; nic nie zapisano.", "Odczytaj plik ponownie i powtórz zmianę.")


def needs_in_place_write(existing: os.stat_result) -> bool:
    """Podmiana pliku zerwałaby twarde dowiązania albo zmieniłaby konto pliku, którego proces nie może przywrócić."""
    return existing.st_nlink > 1 or (existing.st_uid != os.geteuid() and os.geteuid() != 0)


def write_in_place(path: str, data: bytes, existing: os.stat_result, mode: int | None) -> os.stat_result:
    """Zapisuje w istniejącym pliku: kontroluje niezmienność i zmienia prawa przed zapisem treści, potem zapisuje od pozycji 0 i skraca plik."""
    with permission_errors("zapis do pliku"):
        fd = os.open(path, os.O_RDWR)
    try:
        verify_unchanged(os.fstat(fd), existing)
        if mode is not None:
            with permission_errors("zmiana praw pliku"):
                os.fchmod(fd, mode)
        view, offset = memoryview(data), 0
        while offset < len(data):
            offset += os.pwrite(fd, view[offset:], offset)
        os.ftruncate(fd, len(data))
        os.fsync(fd)
    finally:
        os.close(fd)
    return os.stat(path)


def publish_new_file(temporary: str, path: str) -> None:
    """Publikacja nowego pliku przez twarde dowiązanie: błąd, gdy cel już istnieje."""
    try:
        os.link(temporary, path)
    except FileExistsError:
        _fail("stale", "Plik został utworzony równolegle; nic nie zapisano.", "Odczytaj plik i powtórz zmianę.")
    except OSError as error:
        if error.errno not in LINK_UNSUPPORTED:
            raise
        if os.path.lexists(path):
            _fail("stale", "Plik został utworzony równolegle; nic nie zapisano.", "Odczytaj plik i powtórz zmianę.")
        os.replace(temporary, path)
        return
    os.unlink(temporary)


def atomic_write(path: str, data: bytes, existing: os.stat_result | None, mode: int | None = None) -> tuple[os.stat_result, bool]:
    with permission_errors("zapis pliku w tym katalogu"):
        return write_file(path, data, existing, mode)


def write_file(path: str, data: bytes, existing: os.stat_result | None, mode: int | None) -> tuple[os.stat_result, bool]:
    """Zapis przez plik tymczasowy w katalogu docelowym; zwraca (stat nowego pliku, czy zapis był atomowy).

    Istniejący plik jest podmieniany przez `os.replace` z zachowaniem praw, konta i grupy oraz atrybutów rozszerzonych, po kontroli, że nie
    zmienił się od odczytu (mtime, rozmiar, inode). Nowy plik jest publikowany przez `os.link`, więc zapis kończy się błędem, gdy cel
    już istnieje. Plik z wieloma twardymi dowiązaniami, plik cudzego konta i katalog bez prawa zapisu dają zapis w miejscu."""
    if existing is not None and needs_in_place_write(existing):
        return write_in_place(path, data, existing, mode), False
    directory = os.path.dirname(path) or "."
    try:
        fd, temporary = tempfile.mkstemp(prefix=".dcc-tmp-", dir=directory)
    except PermissionError:
        if existing is None or not os.access(path, os.W_OK):
            raise
        return write_in_place(path, data, existing, mode), False
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if existing is not None:
            _copy_xattrs(path, temporary)
            with contextlib.suppress(OSError):
                os.chown(temporary, existing.st_uid, existing.st_gid)
            os.chmod(temporary, stat.S_IMODE(existing.st_mode))
        else:
            os.chmod(temporary, 0o666 & ~process_umask())
        if mode is not None:
            os.chmod(temporary, mode)
        if existing is None:
            publish_new_file(temporary, path)
        else:
            try:
                verify_unchanged(os.stat(path), existing)
            except FileNotFoundError:
                _fail("stale", "Plik zmienił się w trakcie operacji; nic nie zapisano.", "Odczytaj plik ponownie i powtórz zmianę.")
            os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise
    _sync_directory(directory)
    return os.stat(path), True


def state_dir() -> str:
    return _opt("STATE_DIR", default="") or os.path.join(mcp_environment.temp_dir(), "danaco-tools", "files-state")


def safe_session_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name or "")[:80] or "session"


def backup_file(path: str, data: bytes, directory: str) -> str:
    """Kopia `.bak` (0600) przed zmianą; zwraca ścieżkę albo pusty napis, gdy zapis się nie powiódł."""
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        target = os.path.join(directory, f"{os.path.basename(path)}.{time.strftime('%Y%m%dT%H%M%S')}.{_sha(data)[:8]}.bak")
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        return target
    except OSError:
        return ""


def backup_directory() -> str:
    return _opt("BACKUP_DIR", default="") or os.path.join(state_dir(), "backups")


def backup_requested(arg: dict) -> bool:
    """Jedna polityka kopii dla wszystkich narzędzi: pole `backup`, a bez niego zmienna DANACO_CODE_MCP_FILES_BACKUP (domyślnie false)."""
    return bool(_opt("BACKUP", core.boolean_argument(arg, "backup", None, allow_none=True), False, kind="bool"))


# Poniżej leży nagłówek producenta w plikach zapisywanych na polecenie.

HASH_COMMENT = frozenset({".py", ".sh", ".bash", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".conf"})
MARKUP_COMMENT = frozenset({".md", ".html", ".htm", ".xml", ".svg"})
SLASH_COMMENT = frozenset({".js", ".mjs", ".cjs", ".ts", ".mts", ".cts", ".jsx", ".tsx", ".scss", ".go", ".rs", ".c", ".h", ".cpp", ".java", ".kt", ".swift", ".php"})
DASH_COMMENT = frozenset({".sql", ".lua"})
MARK_SCAN_LINES = 10
CODING_LINE = re.compile(r"^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+")
LOCK_FILES = frozenset({"package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "cargo.lock"})
LICENSE_PREFIXES = ("license", "notice", "copying")
PRAGMA_BUN = re.compile(r"^//\s*@bun\b")
BYTECODE_LINE = re.compile(r"^\s*//.*@bytecode\b")
#: Stała zawiera znaczniki pliku wygenerowanego w komentarzu pierwszych wierszy (wielkość liter bez znaczenia, także po polsku).
GENERATED_LINE = re.compile(r"^\s*(?:#|//|/\*+|\*|<!--|--)\s*.*(?:@generated\b|Code generated .* DO NOT EDIT|Plik wygenerowany|"
                            r"Wygenerowano automatycznie|Wygenerowane przez|Nie edytować|Nie edytuj ręcznie)", re.IGNORECASE)
#: Katalogi, w których nagłówek nie jest ani wstawiany, ani zastępowany (kod zewnętrzny, wyniki budowy, dane testowe).
SKIP_DIRECTORIES = frozenset({".git", "node_modules", "vendor", "third_party", "target", "dist", "build", "__pycache__", ".venv",
                              "testdata", "fixtures", "golden", "corpus", "snapshots", "__snapshots__"})
#: Jedyne miejsce z treścią nagłówka producenta: trzy wiersze, wyłącznie ASCII; `{year}` to rok UTC pierwszego wstawienia.
HEADER_TEMPLATE = """Copyright (c) {year} Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
https://github.com/DanacoOfficial | support@danaco-group.pl"""
HEADER_OWNER = "Danaco Holding Group Sp. z o.o."
FOREIGN_MARKERS = ("Copyright", "SPDX-License-Identifier")
PAIR_COPYRIGHT = re.compile(r"Copyright (?:\(c\) )?\d{4} Danaco Holding Group Sp\. z o\.o\.")
PAIR_LICENSE = "SPDX-License-Identifier: Apache-2.0"


@dataclasses.dataclass(frozen=True)
class HeaderState:
    """Opisuje nagłówek w pierwszych wierszach pliku: `missing` wymaga wstawienia, a `legacy` (wiersz `core.MARK_FULL`) i `pair`
    (para `Copyright … Danaco Holding Group` oraz `SPDX-License-Identifier: Apache-2.0` z projektu Danaco Nurt) wymagają zastąpienia
    wierszy `[start, end)`. Stany `present` i `foreign` (cudzy `Copyright` albo SPDX) nie zmieniają pliku, a `unsupported` oznacza
    format bez komentarza. Stan `skipped` oznacza plik wygenerowany albo skompilowany (powód w polu `reason`). Pole `redundant`
    oznacza, że nagłówek producenta już jest, więc wiersz `legacy` tylko znika."""

    kind: Literal["missing", "legacy", "pair", "present", "foreign", "unsupported", "skipped"]
    start: int = 0
    end: int = 0
    redundant: bool = False
    reason: str = ""


def current_year() -> int:
    return time.gmtime().tm_year


def comment_syntax(extension: str) -> tuple[str, str] | None:
    """(początek, koniec) komentarza jednowierszowego w składni rozszerzenia; None, gdy format nie ma komentarza."""
    if extension in HASH_COMMENT:
        return "# ", ""
    if extension in MARKUP_COMMENT:
        return "<!-- ", " -->"
    if extension in SLASH_COMMENT:
        return "// ", ""
    if extension == ".css":
        return "/* ", " */"
    if extension in DASH_COMMENT:
        return "-- ", ""
    return None


def header_lines(extension: str, year: int) -> list[str]:
    """Zwraca trzy wiersze nagłówka producenta, każdy jako osobny komentarz w składni rozszerzenia (pusta lista bez komentarza)."""
    syntax = comment_syntax(extension)
    if syntax is None:
        return []
    return [f"{syntax[0]}{text}{syntax[1]}" for text in HEADER_TEMPLATE.format(year=year).split("\n")]


def _comment_body(syntax: tuple[str, str], line: str) -> str:
    """Zwraca treść wiersza będącego komentarzem w danej składni (bez znaczników); pusty napis dla wiersza innego rodzaju."""
    opening, closing = syntax[0].strip(), syntax[1].strip()
    text = line.strip()
    if not text.startswith(opening) or not text.endswith(closing):
        return ""
    return text[len(opening):len(text) - len(closing)].strip()


def _insert_position(extension: str, lines: list[str]) -> int:
    """Indeks wiersza, przed którym wchodzi oznaczenie: po shebangu i wierszu kodowania, frontmatter, DOCTYPE, `<?xml`, `<?php`."""
    first = lines[0] if lines else ""
    has_shebang = first.startswith("#!") and extension not in MARKUP_COMMENT and extension != ".css"
    index = 1 if has_shebang else 0
    line = lines[index] if index < len(lines) else ""
    if extension == ".py" and CODING_LINE.match(line):
        return index + 1
    if extension in SLASH_COMMENT and PRAGMA_BUN.match(line):
        return index + 1
    if extension == ".php" and line.lstrip().startswith("<?php"):
        return index + 1
    if extension == ".md" and first.strip() == "---":
        for position in range(1, len(lines)):
            if lines[position].strip() in ("---", "..."):
                return position + 1
        return 0
    if extension in (".html", ".htm") and first.lstrip().lower().startswith("<!doctype"):
        return 1
    if extension in (".xml", ".svg") and first.lstrip().startswith("<?xml"):
        return 1
    return index


def syntax_extension(extension: str, lines: list[str]) -> str:
    """Zwraca rozszerzenie rozstrzygające o składni komentarza: plik o rozszerzeniu z komentarzem `#`, którego treść jest XML-em
    (pierwszy niepusty wiersz zaczyna się od `<`), dostaje składnię XML."""
    first = next((line for line in lines if line.strip()), "")
    return ".xml" if extension in HASH_COMMENT and first.lstrip().startswith("<") else extension


def path_in_skipped_directory(path: str) -> bool:
    """Mówi, czy plik leży pod katalogiem z `SKIP_DIRECTORIES` (nazwa pliku nie jest sprawdzana)."""
    return any(part in SKIP_DIRECTORIES for part in os.path.normpath(os.path.dirname(path)).split(os.sep))


def name_skip_reason(name: str) -> str:
    """Zwraca powód pominięcia wynikający wyłącznie z nazwy pliku (`license`, `minified`, `lock`) albo pusty napis."""
    lower = name.lower()
    if lower.startswith(LICENSE_PREFIXES):
        return "license"
    if fnmatch.fnmatchcase(lower, "*.min.*"):
        return "minified"
    return "lock" if lower.endswith(".lock") or lower in LOCK_FILES else ""


def content_skip_reason(lines: list[str]) -> str:
    """Zwraca `generated` dla pliku wygenerowanego, `compiled` dla pliku z pragmą `@bytecode` i pusty napis dla pozostałych."""
    head = lines[:MARK_SCAN_LINES]
    if any(BYTECODE_LINE.match(line) for line in head):
        return "compiled"
    return "generated" if any(GENERATED_LINE.match(line) for line in head) else ""


def header_state(extension: str, lines: list[str]) -> HeaderState:
    """Ocenia nagłówek w pierwszych `MARK_SCAN_LINES` wierszach: cudzy `Copyright` albo SPDX zostaje nietknięty, własny nagłówek nie
    jest dublowany, a stare oznaczenie (`core.MARK_FULL`) oraz para z projektu Danaco Nurt podlegają zastąpieniu."""
    extension = syntax_extension(extension, lines)
    syntax = comment_syntax(extension)
    if syntax is None:
        return HeaderState("unsupported")
    skip = content_skip_reason(lines)
    if skip:
        return HeaderState("skipped", reason=skip)
    head = lines[:MARK_SCAN_LINES]
    bodies = [_comment_body(syntax, line) for line in head]
    legacy = next((i for i, body in enumerate(bodies) if body == core.MARK_FULL), None)
    pair = next((i for i in range(len(bodies) - 1) if PAIR_COPYRIGHT.fullmatch(bodies[i]) and bodies[i + 1] == PAIR_LICENSE), None)
    owned = {legacy} | ({pair, pair + 1} if pair is not None else set())
    others = [line for index, line in enumerate(head) if index not in owned]
    if any(HEADER_OWNER in line for line in others):
        return HeaderState("present") if legacy is None else HeaderState("legacy", legacy, legacy + 1, redundant=True)
    if any(marker in line for line in others for marker in FOREIGN_MARKERS):
        return HeaderState("foreign")
    if legacy is not None:
        return HeaderState("legacy", legacy, legacy + 1)
    if pair is not None:
        return HeaderState("pair", pair, pair + 2)
    index = _insert_position(extension, lines)
    return HeaderState("missing", index, index)


def apply_header(extension: str, text: str, year: int) -> tuple[HeaderState, str]:
    """Zwraca stan i tekst po zmianie: wstawia nagłówek albo zastępuje nim stare oznaczenie; w pozostałych stanach tekst bez zmian."""
    lines = text.split("\n")
    state = header_state(extension, lines)
    if state.kind not in ("missing", "legacy", "pair"):
        return state, text
    sample = lines[state.start:state.end] or lines[max(state.start - 1, 0):state.start + 1]
    carriage = "\r" if sample and sample[0].endswith("\r") else ""  # Przy mieszanych końcach wierszy nowe wiersze dostają taki koniec jak sąsiednie.
    header = [] if state.redundant else [line + carriage for line in header_lines(syntax_extension(extension, lines), year)]
    lines[state.start:state.end] = header
    return state, "\n".join(lines)


def stamp_header(extension: str, data: bytes) -> bytes:
    """Wstawia nagłówek producenta do pliku tekstowego z formatu z komentarzem albo zastępuje nim stare oznaczenie; idempotentnie,
    z zachowaniem kodowania, BOM i końców wierszy. Inne formaty, pliki binarne, niedekodowalne, wygenerowane i skompilowane wracają
    bez zmian."""
    if comment_syntax(extension) is None:
        return data
    try:
        doc = load_doc(data)
        _, text = apply_header(extension, doc.text, current_year())
        return data if text == doc.text else doc.encode(text)
    except core.ToolError:
        return data


def stamp_bytes(path: str, data: bytes) -> bytes:
    """Zwraca zawartość pliku z nagłówkiem producenta, gdy format dopuszcza komentarz; inne formaty i pliki pod katalogiem
    z `SKIP_DIRECTORIES` bez zmian (te same reguły co w poleceniu `danaco-header`)."""
    if path_in_skipped_directory(path) or name_skip_reason(os.path.basename(path)):
        return data
    return stamp_header(os.path.splitext(path)[1].lower(), data)


@dataclasses.dataclass
class WriteTarget:
    """Klasa opisuje cel zapisu: ścieżkę, dotychczasową treść i stat pliku (None dla nowego pliku) oraz sesja rejestru odczytów."""

    path: str
    raw: bytes | None
    existing: os.stat_result | None
    session: str


def commit_write(target: WriteTarget, data: bytes, backup: bool, mode: int | None = None) -> list[str]:
    """Kopia (gdy żądana), zapis atomowy i rejestracja odczytu; zwraca ostrzeżenia dla wyniku."""
    if backup and target.raw is not None and not backup_file(target.path, target.raw, backup_directory()):
        _fail("invalid_argument", "Kopia zapasowa nie powstała; zapis przerwany.", "Sprawdź katalog DANACO_CODE_MCP_FILES_BACKUP_DIR.")
    written, atomic = atomic_write(target.path, data, target.existing, mode)
    _register(target.session, target.path, data, written)
    return [] if atomic else ["warn: zapis nieatomowy (twarde dowiązania, cudze konto pliku albo katalog bez prawa zapisu)"]


def resolve_diff_mode(arg: dict, param: str, dry_run: bool) -> str:
    """Tryb diffu: pole `diff`, potem zmienna; dry_run bez jawnego pola daje diff unified."""
    if dry_run and not arg.get("diff"):
        return "unified"
    return _opt(param, core.choice_argument(arg, "diff", DIFF_MODES, ""), "stat", choices=DIFF_MODES)


def _undo_dir(session: str) -> str:
    return os.path.join(state_dir(), safe_session_name(session), "undo")


def undo_save(session: str, path: str, before: bytes | None, after: bytes) -> str:
    """Zapisuje migawkę sprzed zmiany; zwraca `undo_id` albo pusty napis (migawki wyłączone lub zapis się nie powiódł)."""
    keep = int(_opt("EDIT_UNDO_KEEP", default=20, kind="int"))
    if keep <= 0:
        return ""
    directory = _undo_dir(session)
    undo_id = secrets.token_hex(4)
    try:
        os.makedirs(directory, mode=0o700, exist_ok=True)
        if before is not None:
            fd = os.open(os.path.join(directory, undo_id + ".bin"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(before)
        meta = {"path": path, "existed": before is not None, "before_sha": _sha(before) if before is not None else "",
                "after_sha": _sha(after), "time": time.time()}
        fd = os.open(os.path.join(directory, undo_id + ".json"), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(meta, stream)
        entries = sorted((os.path.getmtime(os.path.join(directory, n)), n[:-5]) for n in os.listdir(directory) if n.endswith(".json"))
        for _, old in entries[: max(0, len(entries) - keep)]:
            for suffix in (".json", ".bin"):
                with contextlib.suppress(OSError):
                    os.unlink(os.path.join(directory, old + suffix))
    except OSError:
        return ""
    return undo_id


def undo_load(session: str, undo_id: str) -> tuple[dict, bytes | None]:
    if not re.fullmatch(r"[0-9a-f]{8}", undo_id or ""):
        _fail("invalid_argument", "Pole undo musi być identyfikatorem z wyniku poprzedniej edycji (8 znaków szesnastkowych).")
    directory = _undo_dir(session)
    try:
        with open(os.path.join(directory, undo_id + ".json"), encoding="utf-8") as stream:
            meta = json.load(stream)
        before = None
        if meta.get("existed"):
            with open(os.path.join(directory, undo_id + ".bin"), "rb") as stream:
                before = stream.read()
    except (OSError, ValueError):
        _fail("not_found", "Nie znaleziono migawki o tym undo_id (wygasła albo pochodzi z innej sesji).",
              "Migawki są trzymane w liczbie DANACO_CODE_MCP_FILES_EDIT_UNDO_KEEP na sesję.")
    return meta, before


def text_lines(text: str) -> list[str]:
    parts = text.split("\n")
    if parts and parts[-1] == "":
        parts.pop()
    return parts


def line_stat(old: str, new: str) -> tuple[int, int]:
    """Zwraca parę (wiersze dodane, wiersze usunięte)."""
    a, b = text_lines(old), text_lines(new)
    if a == b:
        return 0, 0
    head = 0
    while head < len(a) and head < len(b) and a[head] == b[head]:
        head += 1
    tail = 0
    while tail < len(a) - head and tail < len(b) - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    a, b = a[head:len(a) - tail], b[head:len(b) - tail]
    if len(a) + len(b) > STAT_EXACT_LINES:
        before, after = collections.Counter(a), collections.Counter(b)
        return sum((after - before).values()), sum((before - after).values())
    added = removed = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return added, removed


def unified_diff(old: str, new: str, name: str) -> str:
    base = os.path.basename(name) or name
    return "\n".join(difflib.unified_diff(text_lines(old), text_lines(new), f"a/{base}", f"b/{base}", lineterm="", n=3))


def is_secret_name(path: str) -> bool:
    """Czy nazwa bazowa pasuje do wzorców sekretów (.env, credentials, klucze); dla takich plików podgląd bez treści."""
    name = os.path.basename(path).lower()
    return any(fnmatch.fnmatch(name, pattern) for pattern in SECRET_NAME_PATTERNS)


def preview_withheld(path: str, old: str, new: str) -> str:
    """Powód pominięcia diffu w podglądzie albo pusty napis, gdy diff można zapisać."""
    if is_secret_name(path) or mcp_guard.is_protected(path):
        return "diff pominięty: plik chroniony"
    lines = len(text_lines(old)) + len(text_lines(new))
    if len(old) + len(new) > DIFF_MAX_CHARS or lines > DIFF_MAX_LINES or "\0" in old[:8192] or "\0" in new[:8192]:
        return "diff pominięty: rozmiar"
    return ""


def emit_change(tool: str, path: str, old: str, new: str, dry_run: bool = False, binary_size: int | None = None,
                stat_hint: tuple[int, int] | None = None) -> None:
    """Zgłasza zdarzenie podglądu po zmianie pliku: diff unified albo samo podsumowanie (plik chroniony, sekret, duży, binarny)."""
    if dry_run:
        return
    if binary_size is not None:
        events.change(tool, path, None, 0, 0, f"binarny: {binary_size} B")
        return
    if old == new:
        return
    added, removed = stat_hint or line_stat(old, new)
    reason = preview_withheld(path, old, new)
    events.change(tool, path, None if reason else unified_diff(old, new, path), added, removed, reason)


def context_view(old: str, new: str, context: int, limit: int = 200) -> str:
    """Zwraca zmienione fragmenty nowego tekstu z `context` wierszami otoczenia: `numer<TAB>tekst`, fragmenty rozdzielone wierszem „…”."""
    a, b = text_lines(old), text_lines(new)
    windows: list[list[int]] = []
    for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if tag == "equal":
            continue
        start, end = max(0, j1 - context), min(len(b), max(j2, j1 + 1) + context)
        if windows and start <= windows[-1][1]:
            windows[-1][1] = max(windows[-1][1], end)
        else:
            windows.append([start, end])
    rows: list[str] = []
    for index, (start, end) in enumerate(windows):
        if index:
            rows.append("…")
        rows.extend(f"{n + 1}\t{b[n]}" for n in range(start, end))
        if len(rows) >= limit:
            rows = rows[:limit] + ["…"]
            break
    return "\n".join(rows)


_XML_DECLARATION = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)", re.IGNORECASE)


def _validate_xml(text: str) -> str:
    """Sprawdza składnię XML parserem expat. Dane z deklaracją DOCTYPE albo ENTITY nie trafiają do parsera (rozwijanie encji
    z nieufnych danych); składnia takiego pliku pozostaje niesprawdzona, więc wynik jest pusty jak dla nieznanego typu."""
    if _XML_DECLARATION.search(text):
        return ""
    try:
        expat.ParserCreate().Parse(text.encode("utf-8"), True)
    except expat.ExpatError as error:
        return f"xml: wiersz {error.lineno}, kolumna {error.offset + 1}: {str(error).split(':')[0]}"
    return ""


def validate_syntax(path: str, text: str) -> str:
    """Zwraca pusty napis, gdy składnia jest poprawna albo typ pliku nieznany; w przeciwnym razie zwraca krótki opis błędu z numerem wiersza."""
    suffix = os.path.splitext(path)[1].lower()
    try:
        if suffix in (".json", ".ipynb"):
            json.loads(text)
        elif suffix == ".toml":
            tomllib.loads(text)
        elif suffix in (".xml", ".xsd", ".xsl", ".xslt", ".svg", ".xhtml"):
            return _validate_xml(text)
        elif suffix in (".py", ".pyi"):
            ast.parse(text, filename=os.path.basename(path))
    except json.JSONDecodeError as error:
        return f"json: wiersz {error.lineno}, kolumna {error.colno}: {error.msg}"
    except tomllib.TOMLDecodeError as error:
        return f"toml: {error}"
    except SyntaxError as error:
        return f"py: wiersz {error.lineno}, kolumna {error.offset or 0}: {error.msg}"
    except (ValueError, RecursionError) as error:
        return f"składnia: {error}"
    return ""


def validation_outcome(path: str, text: str, mode: str) -> list[str]:
    """Linie `warn:` (tryb warn) albo ToolError (tryb reject); tryb off nic nie sprawdza."""
    if mode == "off":
        return []
    problem = validate_syntax(path, text)
    if not problem:
        return []
    if mode == "reject":
        _fail("invalid_argument", f"Walidacja składni odrzuciła zapis, plik bez zmian: {problem}.",
              "Popraw treść albo użyj validate=warn.")
    return [f"warn: {_clip(problem, 190)}"]


class EditProblem(Exception):
    """Zmiana nie daje się zastosować; `code` z `mcp_core.ERROR_CODES`."""

    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code, self.message, self.hint = code, message, hint


@dataclasses.dataclass
class EditOperation:
    """Jedna zmiana: `replace` (old na new), `lines` (zakres wierszy) albo `insert` (względem kotwicy lub numeru wiersza)."""

    kind: str = "replace"
    old: str = ""
    new: str = ""
    replace_all: bool = False
    expected: int | None = None
    occurrence: int | None = None
    regex: bool = False
    whitespace: str = "exact"
    whole_word: bool = False
    on_missing: str = "error"
    in_lines: tuple[int, int] | None = None
    line_range: tuple[int, int] | None = None
    anchor: str = ""
    after: bool = True
    at_line: int | None = None


def line_starts(text: str) -> list[int]:
    return [0] + [m.end() for m in re.finditer("\n", text)]


def _ws_pattern(old: str, mode: str) -> str:
    if mode == "exact":
        return re.escape(old)
    if mode == "normalize":
        tokens = old.split()
        return r"\s+".join(re.escape(t) for t in tokens)
    lines = old.split("\n")
    if mode == "trailing":
        return "[ \\t\\r]*\\n".join(re.escape(line.rstrip(" \t\r")) for line in lines)
    parts = []  # Indent.
    for number, line in enumerate(lines):
        stripped = line.lstrip(" \t")
        lead = "[ \\t]*" if (number > 0 or stripped != line) else ""
        if number == 0 and stripped != line:
            lead = "(?m:^)[ \\t]*"
        parts.append(lead + re.escape(stripped.rstrip("\r")))
    return "\\n".join(parts)


def build_pattern(op: EditOperation) -> re.Pattern:
    body = op.old if op.regex else _ws_pattern(op.old, op.whitespace)
    if not body:
        raise EditProblem("invalid_argument", "old_string po normalizacji białych znaków jest pusty.")
    if op.whole_word:
        body = rf"(?<!\w)(?:{body})(?!\w)"
    try:
        return re.compile(body, re.MULTILINE)
    except re.error as error:
        raise EditProblem("invalid_argument", f"Niepoprawne wyrażenie regularne: {error}.", "Popraw wzorzec albo ustaw regex=false.") from None


def _leading(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def _spaces_to_tabs(line: str, width: int) -> str:
    lead = _leading(line)
    return "\t" * (len(lead) // width) + " " * (len(lead) % width) + line[len(lead):]


def _tabs_to_spaces(line: str, width: int) -> str:
    lead = _leading(line)
    return " " * (width * lead.count("\t")) + lead.replace("\t", "") + line[len(lead):]


def reindent(new: str, old: str, matched: str) -> str:
    """Dopasowanie wcięć new_string, gdy old_string miał inny rodzaj wcięcia (spacje/tabulatory) niż dopasowany fragment pliku."""
    old_lead = [_leading(line) for line in old.split("\n") if line.strip()]
    file_lead = [_leading(line) for line in matched.split("\n") if line.strip()]
    old_kind, file_kind = _indent_kind(old_lead), _indent_kind(file_lead)
    if file_kind == "tabs" and old_kind == "spaces":
        widths = [len(lead) for lead in old_lead if lead]
        convert = _spaces_to_tabs
    elif file_kind == "spaces" and old_kind == "tabs":
        widths = [len(lead) for lead in file_lead if lead]
        convert = _tabs_to_spaces
    else:
        return new
    width = min(widths) if widths else 4
    return "\n".join(convert(line, width) for line in new.split("\n"))


def _indent_kind(leads: list[str]) -> str:
    """`tabs` albo `spaces`, gdy wszystkie wcięcia używają wyłącznie jednego rodzaju znaku; inaczej `mixed` lub `none`."""
    tabs, spaces = any("\t" in lead for lead in leads), any(" " in lead for lead in leads)
    if tabs and not spaces:
        return "tabs"
    return "spaces" if spaces and not tabs else "mixed"


def _line_of(starts: list[int], position: int) -> int:
    return bisect.bisect_right(starts, position)


def _clip_region(text: str, starts: list[int], lines: tuple[int, int] | None) -> tuple[int, int]:
    if lines is None:
        return 0, len(text)
    total = len(text_lines(text))
    first, last = lines
    if first < 1 or last > total:
        raise EditProblem("invalid_argument", f"Zakres wierszy {first}–{last} wykracza poza plik ({total} wierszy).")
    return starts[first - 1], (starts[last] if last < len(starts) else len(text))


def _list_lines(starts: list[int], positions: list[int], limit: int = 6) -> str:
    numbers = [str(_line_of(starts, p)) for p in positions[:limit]]
    return ", ".join(numbers) + ("…" if len(positions) > limit else "")


def _whitespace_reason(text: str, op: EditOperation) -> tuple[str, str]:
    """(powód, wskazówka), gdy old_string pasuje po złagodzeniu porównania białych znaków (trailing, indent, normalize)."""
    for mode in ("trailing", "indent", "normalize"):
        try:
            found = re.search(build_pattern(dataclasses.replace(op, whitespace=mode)), text)
        except EditProblem:
            continue
        if found:
            tabs = ("\t" in found.group(0)) != ("\t" in op.old)
            reason = "pasuje po zignorowaniu różnic w białych znakach" + (" (tabulatory zamiast spacji lub odwrotnie)" if tabs else "")
            return reason, f"Ustaw whitespace={mode} albo wskaż wiersze przez line_range."
    return "", ""


def _mismatch_reason(text: str, op: EditOperation) -> tuple[str, str]:
    """(powód braku dopasowania, wskazówka); pusty powód, gdy nie udało się go ustalić."""
    old = op.old
    flat = old.replace("\r\n", "\n")
    reason, hint = "", ""
    if flat != old and flat in text:
        reason = "old_string zawiera CRLF, a plik ma końce wierszy LF"
    elif op.whitespace == "exact":
        reason, hint = _whitespace_reason(text, op)
    if not reason and re.search(re.escape(old), text, re.IGNORECASE):
        reason = "różni się wyłącznie wielkością liter"
    return reason, hint


def diagnose(text: str, op: EditOperation) -> tuple[str, str]:
    """Zwraca powód braku dopasowania z najbliższym fragmentem pliku (bez powtarzania old_string)."""
    if op.regex:
        return "Wyrażenie regularne nie pasuje do żadnego fragmentu pliku.", "Sprawdź wzorzec; flaga MULTILINE jest włączona."
    reason, hint = _mismatch_reason(text, op)
    closest = _closest(text_lines(text), text_lines(op.old))
    message = "Brak dopasowania old_string"
    if reason:
        message += "; " + reason
    if closest:
        first, last, ratio, number, column, shown = closest
        message += f". Najbliższy fragment: wiersze {first}–{last} ({ratio}%)"
        if number:
            message += f"; pierwsza różnica w wierszu {number}, kolumna {column}: «{_clip(shown, 70)}»"
        hint = hint or f"Skorzystaj z line_range=[{first},{last}] albo popraw old_string według pliku."
    return message + ".", hint or "Odczytaj aktualny fragment pliku i popraw old_string."


def _best_line(candidates: list[str], key: str) -> tuple[float, int]:
    """Zwraca parę (podobieństwo, indeks) wiersza najbardziej zbliżonego do `key`; indeks -1 oznacza brak wiersza niepustego."""
    best_ratio, best_index = 0.0, -1
    for index, line in enumerate(candidates):
        if not line:
            continue
        matcher = difflib.SequenceMatcher(None, key, line, autojunk=False)
        if matcher.real_quick_ratio() <= best_ratio or matcher.quick_ratio() <= best_ratio:
            continue
        ratio = matcher.ratio()
        if ratio > best_ratio:
            best_ratio, best_index = ratio, index
    return best_ratio, best_index


def _first_difference(wanted: list[str], window: list[str], lines: list[str], start: int) -> tuple[int, int, str]:
    """(numer wiersza, kolumna, wiersz pliku) pierwszej różnicy między oczekiwanym oknem a plikiem; zera, gdy okna są równe."""
    for index, (want, have) in enumerate(zip(wanted, window)):
        if want != have:
            column = next((i for i, (x, y) in enumerate(zip(want, have)) if x != y), min(len(want), len(have))) + 1
            return start + index + 1, column, lines[start + index]
    return 0, 0, ""


def _closest(lines: list[str], old_lines: list[str]) -> tuple[int, int, int, int, int, str] | None:
    candidates = [line.strip() for line in lines[:20000]]
    meaningful = [line.strip() for line in old_lines if line.strip()]
    if not candidates or not meaningful:
        return None
    key = max(meaningful, key=len)
    best_ratio, best_index = _best_line(candidates, key)
    if best_index < 0 or best_ratio < 0.5:
        return None
    stripped_old = [line.strip() for line in old_lines]
    offset = stripped_old.index(key) if key in stripped_old else 0
    start = max(0, best_index - offset)
    end = min(len(lines), start + max(1, len(old_lines)))
    window = candidates[start:end]
    ratio = int(difflib.SequenceMatcher(None, "\n".join(stripped_old), "\n".join(window), autojunk=False).ratio() * 100)
    number, column, shown = _first_difference(stripped_old, window, lines, start)
    return start + 1, end, ratio, number, column, shown


def _find_matches(text: str, op: EditOperation, starts: list[int]) -> list[re.Match[str]]:
    """Dopasowania old_string w obszarze `in_lines`; brak dopasowań albo niezgodność z `expected_count` to EditProblem."""
    pattern = build_pattern(op)
    begin, end = _clip_region(text, starts, op.in_lines)
    matches: list[re.Match[str]] = []
    for match in pattern.finditer(text, begin, end):
        matches.append(match)
        if len(matches) >= MAX_MATCHES:
            raise EditProblem("limit", f"Znaleziono ponad {MAX_MATCHES} dopasowań; zawęź old_string albo in_lines.")
    count = len(matches)
    if count == 0:
        message, hint = diagnose(text, op)
        raise EditProblem("no_match", message, hint)
    if op.expected is not None and count != op.expected:
        raise EditProblem("ambiguous" if count else "no_match",
                          f"Oczekiwano {op.expected} dopasowań (expected_count), znaleziono {count} (wiersze {_list_lines(starts, [m.start() for m in matches])}).",
                          "Popraw expected_count albo zawęź old_string.")
    return matches


def _choose_matches(op: EditOperation, matches: list[re.Match[str]], starts: list[int]) -> list[re.Match[str]]:
    """Dopasowania do zamiany według `occurrence`, `replace_all` i `expected_count`; wiele dopasowań bez wskazania to EditProblem."""
    count = len(matches)
    if op.occurrence is not None:
        if op.occurrence > count:
            raise EditProblem("no_match", f"occurrence={op.occurrence}, a dopasowań jest {count}.", "Podaj occurrence z zakresu 1…" + str(count) + ".")
        return [matches[op.occurrence - 1]]
    if op.replace_all or op.expected is not None or count == 1:
        return matches
    raise EditProblem("ambiguous", f"Znaleziono {count} dopasowań (wiersze {_list_lines(starts, [m.start() for m in matches])}).",
                      "Dodaj kontekst do old_string albo użyj occurrence, in_lines, replace_all, expected_count.")


def _replacement_for(op: EditOperation, match: re.Match[str]) -> str:
    """Zwraca tekst zastępczy dla jednego dopasowania: grupy regex albo new_string z dopasowaniem wcięć i brzegowych białych znaków."""
    if op.regex:
        try:
            return match.expand(op.new)
        except (re.error, IndexError) as error:
            raise EditProblem("invalid_argument", f"Niepoprawny new_string dla regex: {error}.", "Odwołania do grup zapisz jako \\1 lub \\g<nazwa>.") from None
    replacement = op.new
    if op.whitespace in ("indent", "normalize"):
        replacement = reindent(replacement, op.old, match.group(0))
        if op.whitespace == "normalize":
            if op.old[:1].isspace():
                replacement = replacement.lstrip()
            if op.old[-1:].isspace():
                replacement = replacement.rstrip()
    return replacement


def plan_replace(text: str, op: EditOperation) -> list[tuple[int, int, str]]:
    """Zakresy (początek, koniec, tekst zastępczy) dla zmiany old na new; rzuca EditProblem (brak, niejednoznaczność, asercja)."""
    if op.old == "":
        raise EditProblem("invalid_argument", "old_string nie może być pusty dla istniejącego pliku.",
                          "Użyj insert_after, insert_before albo line_range; nowy plik tworzy Write.")
    starts = line_starts(text)
    chosen = _choose_matches(op, _find_matches(text, op, starts), starts)
    return [(match.start(), match.end(), _replacement_for(op, match)) for match in chosen]


def plan_lines(text: str, op: EditOperation) -> list[tuple[int, int, str]]:
    first, last = op.line_range or (0, 0)
    total = len(text_lines(text))
    if first < 1 or last > total:
        raise EditProblem("invalid_argument", f"line_range [{first},{last}] wykracza poza plik ({total} wierszy).",
                          "Numeruj wiersze od 1; odczytaj plik, by sprawdzić ich liczbę.")
    starts = line_starts(text)
    begin = starts[first - 1]
    end = starts[last] if last < len(starts) else len(text)
    block, new = text[begin:end], op.new
    if new and not new.endswith("\n") and block.endswith("\n"):
        new += "\n"
    return [(begin, end, new)]


def anchor_line(text: str, lines: list[str], op: EditOperation) -> int:
    """Indeks (od 0) wiersza z kotwicą `insert_after`/`insert_before`; kotwica musi wskazywać jeden wiersz."""
    anchor = op.anchor.strip()
    scope: Sequence[int]
    if op.at_line is None:
        scope = range(len(lines))
    else:
        scope = [op.at_line - 1] if 1 <= op.at_line <= len(lines) else []
    hits = [i for i in scope if anchor in lines[i]]
    exact = [i for i in hits if lines[i].strip() == anchor]
    if len(exact) == 1 and op.occurrence is None:
        hits = exact
    if not hits:
        message, hint = diagnose(text, dataclasses.replace(op, old=op.anchor, regex=False, whitespace="exact"))
        raise EditProblem("no_match", message.replace("old_string", "kotwicy"), hint)
    if op.occurrence is not None:
        if op.occurrence > len(hits):
            raise EditProblem("no_match", f"occurrence={op.occurrence}, a wierszy z kotwicą jest {len(hits)}.")
        hits = [hits[op.occurrence - 1]]
    if len(hits) > 1:
        raise EditProblem("ambiguous", f"Kotwica występuje w {len(hits)} wierszach ({', '.join(str(h + 1) for h in hits[:6])}).",
                          "Podaj dłuższą kotwicę, at_line albo occurrence.")
    return hits[0]


def plan_insert(text: str, op: EditOperation) -> list[tuple[int, int, str]]:
    starts = line_starts(text)
    lines = text_lines(text)
    total = len(lines)
    if op.anchor:
        index = anchor_line(text, lines, op)
        if op.after:
            position = starts[index + 1] if index + 1 < len(starts) else len(text)
        else:
            position = starts[index]
    else:
        if op.at_line is None or not 1 <= op.at_line <= total + 1:
            raise EditProblem("invalid_argument", f"at_line musi mieścić się w zakresie 1…{total + 1}.")
        position = starts[op.at_line - 1] if op.at_line <= total else len(text)
    if position == len(text) and text and not text.endswith("\n"):
        return [(position, position, "\n" + op.new.rstrip("\n"))]
    return [(position, position, op.new if op.new.endswith("\n") else op.new + "\n")]


def plan(text: str, op: EditOperation) -> list[tuple[int, int, str]]:
    return {"replace": plan_replace, "lines": plan_lines, "insert": plan_insert}[op.kind](text, op)


def splice(text: str, spans: list[tuple[int, int, str]]) -> str:
    for start, end, replacement in sorted(spans, key=lambda s: (s[0], s[1]), reverse=True):
        text = text[:start] + replacement + text[end:]
    return text


@dataclasses.dataclass
class AppliedEdits:
    text: str
    counts: list[int]
    skipped: list[int]


def plan_or_record(text: str, op: EditOperation, number: int, failures: list, skipped: list) -> list[tuple[int, int, str]] | None:
    """Zakresy zmiany albo None (niepowodzenie zapisane w `failures`); brak dopasowania przy on_missing=skip daje pustą listę."""
    try:
        return plan(text, op)
    except EditProblem as problem:
        if op.on_missing == "skip" and problem.code == "no_match":
            skipped.append(number)
            return []
        failures.append((number, problem))
        return None


def reject_overlaps(planned: list[tuple[int, int, str, int]]) -> None:
    ordered = sorted(planned, key=lambda s: (s[0], s[1]))
    for previous, current in itertools.pairwise(ordered):
        if current[0] < previous[1]:
            _fail("invalid_argument", f"Zmiany {previous[3] + 1} i {current[3] + 1} nakładają się na ten sam fragment (apply=independent).",
                  "Użyj apply=sequential albo rozłącznych fragmentów.")


def raise_failures(failures: list[tuple[int, EditProblem]], total: int, batch: bool) -> None:
    first_index, first = failures[0]
    if not batch:
        raise core.ToolError(first.code, _clip(first.message, 400), _clip(first.hint, 200))
    numbers = ", ".join(str(n + 1) for n, _ in failures[:8])
    prefix = f"Zero zmian zapisano; nie pasuje zmiana {numbers} z {total}. Zmiana {first_index + 1}: "
    raise core.ToolError(first.code, _clip(prefix + first.message, 400), _clip(first.hint, 200))


def compute_edits(work: str, ops: list[EditOperation], apply: str, batch: bool) -> AppliedEdits:
    """Stosuje serię zmian na buforze w pamięci; przy jakimkolwiek niepowodzeniu rzuca ToolError (zero zmian na dysku)."""
    failures: list[tuple[int, EditProblem]] = []
    skipped: list[int] = []
    counts: list[int] = []
    result = work
    planned: list[tuple[int, int, str, int]] = []
    for number, op in enumerate(ops):
        spans = plan_or_record(work if apply == "independent" else result, op, number, failures, skipped)
        if spans is None:
            continue
        counts.append(len(spans))
        if apply == "independent":
            planned.extend((start, end, replacement, number) for start, end, replacement in spans)
        else:
            result = splice(result, spans)
    if failures:
        raise_failures(failures, len(ops), batch)
    if apply == "independent":
        reject_overlaps(planned)
        result = splice(work, [(start, end, replacement) for start, end, replacement, _ in planned])
    return AppliedEdits(result, counts, skipped)


WRITE_MODES = ("create", "overwrite", "append", "prepend")
WRITE_ENCODINGS = ("utf-8", "base64", "cp1250", "iso-8859-2")
DIFF_MODES = ("none", "stat", "unified")
VALIDATE_MODES = ("off", "warn", "reject")


def read_source_text(path: str) -> str:
    """Zwraca treść pliku wskazanego w `content_from` (po kontroli ścieżki odczytu)."""
    real = mcp_guard.check_path("read", path, tool="Write")
    loaded = read_file(real, max_bytes())
    if loaded is None:
        _fail("not_found", "Plik wskazany w content_from nie istnieje.")
    return decode_bytes(loaded[0])[0]


def convert_eol(text: str, eol: str, existing: TextDocument | None) -> str:
    """Końce wierszy treści: `lf`, `crlf` albo `keep` (styl istniejącego pliku, gdy używa CRLF)."""
    if eol == "keep" and (existing is None or existing.eol != "crlf"):
        return text
    unified = text.replace("\r\n", "\n")
    return unified.replace("\n", "\r\n") if eol in ("crlf", "keep") else unified


def existing_doc(raw: bytes | None) -> TextDocument | None:
    if raw is None:
        return None
    try:
        return load_doc(raw)
    except core.ToolError:
        return None


@dataclasses.dataclass
class WriteOutcome:
    new_bytes: bytes
    old_text: str
    new_text: str
    is_text: bool


def _base64_payload(payload: str, mode: str, base: bytes) -> WriteOutcome:
    try:
        body = base64.b64decode(payload, validate=True)
    except binascii.Error:
        _fail("invalid_argument", "Pole content nie jest poprawnym base64 (encoding=base64).")
    joined = {"prepend": body + base, "append": base + body}.get(mode, body)
    return WriteOutcome(joined, "", "", False)


def _final_newline(text: str, setting_value: str) -> str:
    if setting_value == "add" and text and not text.endswith("\n"):
        return text + "\n"
    return text.rstrip("\r\n") if setting_value == "strip" else text


def build_payload(arg: dict, mode: str, payload: str, current: bytes | None, existing: TextDocument | None) -> WriteOutcome:
    """Zwraca bajty pliku po zapisie dla trybu `mode` oraz teksty przed i po (do diffu i walidacji)."""
    encoding = core.choice_argument(arg, "encoding", WRITE_ENCODINGS, "")
    final_newline = core.choice_argument(arg, "final_newline", ("keep", "add", "strip"), "keep")
    eol = core.choice_argument(arg, "eol", ("keep", "lf", "crlf"), "keep")
    base = current or b""
    if encoding == "base64":
        return _base64_payload(payload, mode, base)
    text = convert_eol(_final_newline(payload, final_newline), eol, existing)
    codec = encoding if encoding in ("cp1250", "iso-8859-2") else (existing.encoding if existing and not encoding else "utf-8")
    mark_bytes = existing.byte_order_mark if existing and codec == existing.encoding else b""
    try:
        encoded = text.encode(codec)
    except UnicodeEncodeError:
        _fail("invalid_argument", f"Treść zawiera znaki niedostępne w kodowaniu {codec}.", "Zapisz w utf-8 albo zmień treść.")
    if mode == "append":
        joined = base + encoded
    elif mode == "prepend":
        joined = mark_bytes + encoded + base[len(mark_bytes):]
    else:
        joined = (b"" if text.startswith("\ufeff") else mark_bytes) + encoded
    return WriteOutcome(joined, existing.text if existing else "", "", True)


def write_confirmation(size: int, sha8: str, added: int, removed: int, identical: bool, dry_run: bool) -> dict:
    if identical:
        row = f"OK = {sha8}"
        return {"quiet": row, "compact": row}
    head = "DRY" if dry_run else "OK"
    return {"quiet": f"{head} {sha8} {size}B", "compact": f"{head} {sha8} {size}B +{added}-{removed}"}


@dataclasses.dataclass
class WriteRequest:
    """Klasa przechowuje argumenty `Write` po sprawdzeniu: cel, tryb, opcje zapisu i źródło treści."""

    file_path: str
    mode: str
    validate: str
    dry_run: bool
    diff_mode: str
    skip_identical: bool
    make_parents: bool
    keep_backup: bool
    permissions: int | None
    expect_sha: str
    content: str | None
    source: str | None


def parse_write_request(arg: dict) -> WriteRequest:
    file_path = _string(arg, "file_path", required=True, non_blank=True)
    mode = core.choice_argument(arg, "mode", WRITE_MODES, "overwrite")
    validate = _opt("WRITE_VALIDATE", core.choice_argument(arg, "validate", VALIDATE_MODES, ""), "warn", choices=VALIDATE_MODES)
    dry_run = core.boolean_argument(arg, "dry_run", False)
    diff_mode = resolve_diff_mode(arg, "WRITE_DIFF", dry_run)
    skip_identical = _opt("WRITE_SKIP_IDENTICAL", core.boolean_argument(arg, "skip_if_identical", None, allow_none=True), True, kind="bool")
    make_parents = core.boolean_argument(arg, "mkdir_parents", False)
    keep_backup = backup_requested(arg)
    permissions, expect_sha = _octal(arg), _hex_argument(arg, "expect_sha256")
    content, source = _string(arg, "content"), _string(arg, "content_from")
    if (content is None) == (source is None):
        raise core.ArgumentError("Podaj dokładnie jedno z pól: content albo content_from.")
    return WriteRequest(file_path, mode, validate, dry_run, diff_mode, skip_identical, make_parents, keep_backup, permissions,
                        expect_sha, content, source)


def check_write_state(ctx: core.Context, request: WriteRequest, path: str, raw: bytes | None) -> None:
    """Sprawdza zgodność trybu zapisu ze stanem pliku: `create`, `expect_sha256` i kontrola „zmieniony od odczytu”."""
    if raw is not None and request.mode == "create":
        _fail("exists", "Plik już istnieje (mode=create).", "Użyj mode=overwrite po odczycie pliku albo Edit.")
    if raw is None and request.expect_sha:
        _fail("stale", "Plik nie istnieje, a podano expect_sha256.", "Pomiń expect_sha256 przy tworzeniu pliku.")
    if raw is not None and (request.mode == "overwrite" or request.expect_sha):
        _check_fresh(ctx.session, path, raw, request.expect_sha)


def write_handler(arg: dict, ctx: core.Context) -> core.ToolResult:
    request = parse_write_request(arg)
    path = resolve_target("Write", request.file_path)
    payload = request.content if request.content is not None else read_source_text(request.source or "")
    with _path_lock(path):
        current = read_file(path, max_bytes())
        raw, existing_stat = current if current else (None, None)
        check_write_state(ctx, request, path, raw)
        existing = existing_doc(raw)
        outcome = build_payload(arg, request.mode, payload, raw, existing)
        if outcome.is_text:
            outcome.new_bytes = stamp_bytes(path, outcome.new_bytes)
        check_result_size(len(outcome.new_bytes))
        if outcome.is_text:
            outcome.new_text = load_doc(outcome.new_bytes).text
        warnings = validation_outcome(path, outcome.new_text, request.validate) if outcome.is_text else []
        added, removed = line_stat(outcome.old_text, outcome.new_text) if outcome.is_text else (0, 0)
        identical = raw is not None and outcome.new_bytes == raw
        if not request.dry_run and not (identical and request.skip_identical):
            if raw is None:
                prepare_parent(path, request.make_parents)
            warnings += commit_write(WriteTarget(path, raw, existing_stat, ctx.session), outcome.new_bytes, request.keep_backup,
                                     request.permissions)
    skipped = identical and request.skip_identical
    if not skipped:
        emit_change("Write", path, outcome.old_text, outcome.new_text, request.dry_run,
                    None if outcome.is_text else len(outcome.new_bytes), (added, removed))
    copy = write_backup_copy(path, raw) if request.keep_backup and raw is not None and not request.dry_run and not skipped else ""
    report = WriteReport(path, request.mode, raw is None, skipped, request.dry_run, added, removed,
                         request.diff_mode, warnings, copy)
    return write_result(report, outcome)


def write_backup_copy(path: str, raw: bytes) -> str:
    """Ścieżka kopii `.bak` utworzonej przez `commit_write` dla `raw` (najnowsza o nazwie `<plik>.<czas>.<sha8>.bak`); pusty napis, gdy brak."""
    suffix = f".{_sha(raw)[:8]}.bak"
    directory, base = backup_directory(), os.path.basename(path) + "."
    try:
        names = [name for name in os.listdir(directory) if name.startswith(base) and name.endswith(suffix)]
        return max((os.path.join(directory, name) for name in names), key=os.path.getmtime, default="")
    except OSError:
        return ""


def write_result_links(result: core.ToolResult, report: "WriteReport", size: int) -> None:
    """Odnośniki `resource_link` do zapisanego pliku (gdy istnieje) i do kopii sprzed zapisu (PW-34 Z1)."""
    if report.dry_run:
        if report.created:
            return
        description = "podgląd (dry_run)"
    else:
        description = "bez zmian" if report.identical else f"zapisano {size} B"
    result.add_link(report.path, description)
    if report.backup_copy:
        result.add_link(report.backup_copy, "kopia przed zapisem")


def prepare_parent(path: str, make_parents: bool) -> None:
    parent = os.path.dirname(path)
    if os.path.isdir(parent):
        return
    if not make_parents:
        _fail("not_found", "Katalog nadrzędny nie istnieje.", "Ustaw mkdir_parents=true.")
    with permission_errors("tworzenie katalogu"):
        os.makedirs(parent, exist_ok=True)


@dataclasses.dataclass
class WriteReport:
    """Klasa przechowuje podsumowanie zapisu do odpowiedzi `Write`."""

    path: str
    mode: str
    created: bool
    identical: bool
    dry_run: bool
    added: int
    removed: int
    diff_mode: str
    warnings: list[str]
    backup_copy: str = ""


def write_result(report: WriteReport, outcome: WriteOutcome) -> core.ToolResult:
    sha = _sha(outcome.new_bytes)
    size = len(outcome.new_bytes)
    data = {"sha256": sha, "bytes": size, "lines": len(text_lines(outcome.new_text)) if outcome.is_text else 0, "added": report.added,
            "removed": report.removed, "created": report.created, "identical": report.identical, "dry_run": report.dry_run}
    confirm = write_confirmation(size, sha[:8], report.added, report.removed, report.identical, report.dry_run)
    text, verbatim = None, []
    if report.diff_mode == "unified" and outcome.is_text and not report.identical:
        verbatim = [unified_diff(outcome.old_text, outcome.new_text, report.path)]
        text = confirm["compact"] + "\n" + verbatim[0]
    verb = "Utworzono" if report.created else {"append": "Dopisano do", "prepend": "Dopisano na początku"}.get(report.mode, "Zapisano")
    digest = ("Treść identyczna, zapis pominięto" if report.identical else
              f"{'Podgląd zapisu' if report.dry_run else verb}: {size} B (+{report.added} −{report.removed}), sha {sha[:8]}")
    result = core.ToolResult(data=data, confirm=confirm, text=text, verbatim=verbatim, digest=digest, control=report.warnings,
                             target=report.path, allow_save=False)
    write_result_links(result, report, size)
    return result


WHITESPACE_MODES = ("exact", "trailing", "indent", "normalize")
ITEM_FIELDS = ("old_string", "new_string", "replace_all", "expected_count", "occurrence", "regex", "on_missing", "whitespace", "whole_word")
SINGLE_MODE_FIELDS = ("old_string", "new_string", "replace_all", "expected_count", "occurrence", "regex", "line_range", "insert_after",
                      "insert_before", "at_line", "in_lines")


@dataclasses.dataclass
class EditOptions:
    expect_sha: str
    dry_run: bool
    diff_mode: str
    context_lines: int
    validate: str


def edit_options(arg: dict) -> EditOptions:
    dry_run = core.boolean_argument(arg, "dry_run", False)
    diff_mode = resolve_diff_mode(arg, "EDIT_DIFF", dry_run)
    context = _opt("EDIT_CONTEXT_LINES", _optional_int(arg, "context_lines", 0, 50), 0, kind="int")
    validate = _opt("EDIT_VALIDATE", core.choice_argument(arg, "validate", VALIDATE_MODES, ""), "warn", choices=VALIDATE_MODES)
    return EditOptions(_hex_argument(arg, "expect_sha256"), dry_run, diff_mode, int(context), validate)


def replace_op(source: dict, base: EditOperation) -> EditOperation:
    """Zmiana old na new z pól wejścia albo elementu `edits`; `base` niesie wartości domyślne (whitespace, on_missing, whole_word)."""
    old, new = _string(source, "old_string", required=True), _string(source, "new_string", required=True)
    regex = core.boolean_argument(source, "regex", False)
    whitespace = core.choice_argument(source, "whitespace", WHITESPACE_MODES, base.whitespace)
    replace_all = core.boolean_argument(source, "replace_all", False)
    occurrence = _optional_int(source, "occurrence", 1, MAX_MATCHES)
    if occurrence is not None and replace_all:
        raise core.ArgumentError("Pole occurrence wyklucza replace_all.")
    if regex and source.get("whitespace") is not None:
        raise core.ArgumentError("Pole regex wyklucza whitespace.")
    if old == new and not regex:
        raise core.ArgumentError("Pola old_string i new_string są identyczne.")
    return EditOperation(kind="replace", old=old, new=new, replace_all=replace_all, expected=_optional_int(source, "expected_count", 1, MAX_MATCHES),
              occurrence=occurrence, regex=regex, whitespace="exact" if regex else whitespace,
              whole_word=core.boolean_argument(source, "whole_word", base.whole_word),
              on_missing=core.choice_argument(source, "on_missing", ("error", "skip"), base.on_missing))


def single_op(arg: dict, base: EditOperation) -> EditOperation:
    old, new = _string(arg, "old_string"), _string(arg, "new_string")
    line_range = _int_pair(arg, "line_range")
    after, before = _string(arg, "insert_after", non_blank=True), _string(arg, "insert_before", non_blank=True)
    at_line = _optional_int(arg, "at_line", 1, 10**9)
    insert_mode = after is not None or before is not None or (at_line is not None and old is None and line_range is None)
    if sum([old is not None, line_range is not None, insert_mode]) != 1:
        raise core.ArgumentError("Podaj dokładnie jeden sposób zmiany: old_string, line_range, insert_after/insert_before/at_line, edits albo undo.")
    if new is None:
        raise core.ArgumentError("Pole new_string jest wymagane (pusty napis usuwa fragment).")
    if after is not None and before is not None:
        raise core.ArgumentError("Pola insert_after i insert_before wykluczają się.")
    if line_range is not None:
        return EditOperation(kind="lines", new=new, line_range=line_range, on_missing=base.on_missing)
    if insert_mode:
        return EditOperation(kind="insert", new=new, anchor=after if after is not None else before or "", after=before is None, at_line=at_line,
                  occurrence=_optional_int(arg, "occurrence", 1, MAX_MATCHES), on_missing=base.on_missing)
    return dataclasses.replace(replace_op(arg, base), in_lines=_int_pair(arg, "in_lines"))


def batch_ops(edits, base: EditOperation) -> list[EditOperation]:
    if not _opt("EDIT_BATCH", default=True, kind="bool"):
        raise core.ToolError("disabled", "Pole edits jest wyłączone (DANACO_CODE_MCP_FILES_EDIT_BATCH=0).", "Wykonuj zmiany osobnymi wywołaniami.")
    if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS:
        raise core.ArgumentError(f"Pole edits musi być listą od 1 do {MAX_EDITS} zmian.")
    ops = []
    for number, item in enumerate(edits, 1):
        if not isinstance(item, dict) or set(item) - set(ITEM_FIELDS):
            raise core.ArgumentError(f"Element edits[{number}] musi być obiektem z polami: {', '.join(ITEM_FIELDS)}.")
        try:
            ops.append(replace_op(item, base))
        except core.ArgumentError as error:
            raise core.ArgumentError(f"edits[{number}]: {error}") from None
    return ops


def build_ops(arg: dict) -> tuple[list[EditOperation], bool, str]:
    """Zwraca krotkę (zmiany, czy tryb wsadowy, semantyka serii) zbudowaną z pól wejścia."""
    whitespace = _opt("EDIT_WHITESPACE", core.choice_argument(arg, "whitespace", WHITESPACE_MODES, ""), "exact", choices=WHITESPACE_MODES)
    base = EditOperation(whitespace=whitespace, on_missing=core.choice_argument(arg, "on_missing", ("error", "skip"), "error"),
              whole_word=core.boolean_argument(arg, "whole_word", False))
    apply = core.choice_argument(arg, "apply", ("sequential", "independent"), "sequential")
    if arg.get("edits") is None:
        return [single_op(arg, base)], False, apply
    conflicting = [name for name in SINGLE_MODE_FIELDS if arg.get(name) is not None]
    if conflicting:
        raise core.ArgumentError(f"Pole edits wyklucza pola: {', '.join(conflicting)}.")
    return batch_ops(arg["edits"], base), True, apply


def normalize_line_endings(op: EditOperation) -> EditOperation:
    if op.regex:
        return op
    return dataclasses.replace(op, old=op.old.replace("\r\n", "\n"), new=op.new.replace("\r\n", "\n"), anchor=op.anchor.replace("\r\n", "\n"))


def edit_confirmation(replacements: int, sha8: str, added: int, removed: int, dry_run: bool, undo_id: str) -> dict:
    head = "DRY" if dry_run else "OK"
    quiet = f"{head} {replacements}x {sha8}"
    return {"quiet": quiet, "compact": f"{quiet} +{added}-{removed}" + (f" undo={undo_id}" if undo_id else "")}


@dataclasses.dataclass
class EditReport:
    """Klasa przechowuje podsumowanie edycji do odpowiedzi `Edit`: stan przed i po, wykonane zmiany, opcje, `undo_id` i ostrzeżenia."""

    path: str
    old_text: str
    new_text: str
    new_bytes: bytes
    computed: AppliedEdits
    options: EditOptions
    undo_id: str
    warnings: list[str]
    backup_source: bytes | None = None  # Bajty pliku sprzed zmiany, gdy `backup=true` i kopia powstała (do odnalezienia kopii `.bak`).


def edit_backup_path(path: str, source: bytes | None) -> str:
    """Zwraca najnowszą kopię `.bak` pliku `path` zrobioną z bajtów `source` (nazwa: `<plik>.<czas>.<sha8>.bak`); pusty napis oznacza brak kopii."""
    if source is None:
        return ""
    directory = backup_directory()
    prefix, suffix = os.path.basename(path) + ".", f".{_sha(source)[:8]}.bak"
    try:
        names = [name for name in os.listdir(directory) if name.startswith(prefix) and name.endswith(suffix)]
    except OSError:
        return ""
    found = [os.path.join(directory, name) for name in names]
    return max(found, key=lambda item: (os.stat(item).st_mtime_ns, item), default="") if found else ""


def edit_add_links(result: core.ToolResult, report: EditReport, added: int, removed: int, changed: bool) -> None:
    """Dodaje odnośniki `resource_link` wyniku edycji: zmieniony plik (`zmieniono: +A/−B wierszy`, przy `dry_run` `podgląd (dry_run)`) i kopia."""
    path = report.path
    if report.options.dry_run:
        if os.path.isfile(path):
            result.add_link(path, "podgląd (dry_run)")
        return
    if not changed or not os.path.isfile(path):
        return
    result.add_link(path, f"zmieniono: +{added}/−{removed} wierszy")
    backup = edit_backup_path(path, report.backup_source)
    if backup:
        result.add_link(backup, "kopia przed zmianą", "application/octet-stream")


def edit_result(report: EditReport, ctx: core.Context) -> core.ToolResult:
    old_text, new_text, options, path = report.old_text, report.new_text, report.options, report.path
    changed = new_text != old_text
    added, removed = line_stat(old_text, new_text)
    sha = _sha(report.new_bytes)
    if changed:
        emit_change("Edit", path, old_text, load_doc(report.new_bytes).text, options.dry_run)
    replacements = sum(report.computed.counts)
    confirm = edit_confirmation(replacements, sha[:8], added, removed, options.dry_run, report.undo_id)
    verbatim = []
    if options.diff_mode == "unified" and changed:
        verbatim.append(unified_diff(old_text, new_text, path))
    if options.context_lines > 0 and changed:
        verbatim.append(context_view(old_text, new_text, options.context_lines))
    text = "\n".join([confirm["compact"]] + verbatim) if verbatim else None
    if ctx.save_to and changed:
        verbatim = [unified_diff(old_text, new_text, path)]
        text = verbatim[0]
    data = {"sha256": sha, "bytes": len(report.new_bytes), "lines": len(text_lines(new_text)), "added": added, "removed": removed,
            "replacements": replacements, "skipped": [n + 1 for n in report.computed.skipped], "undo_id": report.undo_id,
            "dry_run": options.dry_run, "identical": not changed}
    digest = (f"{'Podgląd edycji' if options.dry_run else 'Edytowano'}: " +
              _plural(replacements, "zamiana", "zamiany", "zamian") + f" (+{added} −{removed}), sha {sha[:8]}")
    result = core.ToolResult(data=data, confirm=confirm, text=text, verbatim=verbatim, digest=digest, control=report.warnings, target=path)
    edit_add_links(result, report, added, removed, changed)
    return result


def create_from_edit(ctx: core.Context, path: str, ops: list[EditOperation], batch: bool, options: EditOptions) -> core.ToolResult:
    """Edycja nieistniejącego pliku z pustym old_string tworzy plik."""
    op = ops[0]
    if batch or op.kind != "replace" or op.old != "" or op.regex:
        _fail("not_found", "Plik nie istnieje.", "Nowy plik utwórz narzędziem Write albo edit z pustym old_string.")
    data = stamp_bytes(path, op.new.encode("utf-8"))
    check_result_size(len(data))
    warnings = validation_outcome(path, op.new, options.validate)
    undo_id = ""
    if not options.dry_run:
        prepare_parent(path, False)
        undo_id = undo_save(ctx.session, path, None, data)
        warnings += commit_write(WriteTarget(path, None, None, ctx.session), data, False)
    return edit_result(EditReport(path, "", op.new, data, AppliedEdits(op.new, [1], []), options, undo_id, warnings), ctx)


def undo_edit(ctx: core.Context, path: str, undo_id: str) -> core.ToolResult:
    meta, before = undo_load(ctx.session, undo_id)
    if os.path.realpath(meta["path"]) != path:
        _fail("invalid_argument", "Migawka dotyczy innego pliku niż file_path.")
    with _path_lock(path):
        loaded = read_file(path, max_bytes())
        if loaded is None or _sha(loaded[0]) != meta["after_sha"]:
            _fail("stale", "Plik został zmieniony po edycji; cofnięcie odrzucone.", "Odczytaj plik i popraw go ręcznie.")
        if before is None:
            os.unlink(path)
            sha8 = "-"
        else:
            written, _ = atomic_write(path, before, loaded[1])
            _register(ctx.session, path, before, written)
            sha8 = _sha(before)[:8]
    emit_change("Edit", path, loaded[0].decode("utf-8", "replace"), (before or b"").decode("utf-8", "replace"))
    row = f"OK undo {sha8}"
    result = core.ToolResult(data={"undone": True, "sha256": _sha(before) if before is not None else ""}, confirm={"quiet": row, "compact": row},
                             digest="Cofnięto edycję", target=path, allow_save=False)
    if before is not None and os.path.isfile(path):
        result.add_link(path, f"przywrócono (undo {undo_id})")
    return result


def edit_handler(arg: dict, ctx: core.Context) -> core.ToolResult:
    file_path = _string(arg, "file_path", required=True, non_blank=True)
    options = edit_options(arg)
    path = resolve_target("Edit", file_path)
    if arg.get("undo") is not None:
        return undo_edit(ctx, path, str(arg["undo"]))
    ops, batch, apply = build_ops(arg)
    with _path_lock(path):
        loaded = read_file(path, max_bytes())
        if loaded is None:
            return create_from_edit(ctx, path, ops, batch, options)
        raw, existing_stat = loaded
        doc = load_doc(raw)
        entry = _check_fresh(ctx.session, path, raw, options.expect_sha)
        if doc.eol == "crlf":
            ops = [normalize_line_endings(op) for op in ops]
        if entry and entry.get("partial"):
            require_read_lines(entry, doc.text, ops)
        computed = compute_edits(doc.text, ops, apply, batch)
        changed = computed.text != doc.text
        warnings = validation_outcome(path, computed.text, options.validate) if changed else []
        new_bytes = stamp_bytes(path, doc.encode(computed.text)) if changed else raw
        check_result_size(len(new_bytes))
        undo_id = ""
        if changed and not options.dry_run:
            undo_id = undo_save(ctx.session, path, raw, new_bytes)
            warnings += commit_write(WriteTarget(path, raw, existing_stat, ctx.session), new_bytes, backup_requested(arg))
    kept = raw if changed and not options.dry_run and backup_requested(arg) else None
    return edit_result(EditReport(path, doc.text, computed.text, new_bytes, computed, options, undo_id, warnings, kept), ctx)


NOTEBOOK_ACTIONS = ("read", "replace", "insert", "delete", "move", "clear_outputs", "normalize", "export", "copy", "ops")
CELL_TYPES = ("code", "markdown", "raw")
BATCH_ACTIONS = ("replace", "insert", "delete", "move", "clear_outputs", "copy")
OUTPUT_MODES = ("none", "summary", "text", "full")
NOISE_CELL_METADATA = ("collapsed", "scrolled", "ExecuteTime", "execution")
NOTEBOOK_FIELDS = ("action", "cell_id", "index", "new_index", "cell_type", "source")


class NotebookError(ValueError):
    """Notebook jest niepoprawny albo operacja nie daje się zastosować."""


def source_text(cell: dict) -> str:
    source = cell.get("source", "")
    return "".join(source) if isinstance(source, list) else source


def split_source(text: str) -> list[str]:
    return re.findall(r"[^\n]*\n|[^\n]+", text)


def validate_cell(position: int, cell) -> list[str]:
    if not isinstance(cell, dict):
        return [f"komórka {position} nie jest obiektem"]
    problems = []
    kind = cell.get("cell_type")
    source = cell.get("source")
    if kind not in CELL_TYPES:
        problems.append(f"komórka {position}: nieznany cell_type")
    if not (isinstance(source, str) or (isinstance(source, list) and all(isinstance(line, str) for line in source))):
        problems.append(f"komórka {position}: source musi być napisem albo listą napisów")
    if not isinstance(cell.get("metadata"), dict):
        problems.append(f"komórka {position}: brak metadata")
    if kind == "code":
        if not isinstance(cell.get("outputs"), list):
            problems.append(f"komórka {position}: brak outputs")
        if "execution_count" not in cell:
            problems.append(f"komórka {position}: brak execution_count")
    return problems


def faulty_id_positions(cells: list, minor: int) -> list[int]:
    """Pozycje komórek bez poprawnego albo z powtórzonym id (nbformat_minor >= 5); pierwsze wystąpienie id jest poprawne."""
    if minor < 5:
        return []
    seen: set = set()
    faulty = []
    for position, cell in enumerate(cells):
        identifier = cell.get("id") if isinstance(cell, dict) else None
        if isinstance(identifier, str) and CELL_ID.match(identifier) and identifier not in seen:
            seen.add(identifier)
        else:
            faulty.append(position)
    return faulty


def assign_cell_ids(notebook: dict) -> int:
    """Nadaje nowe id komórkom bez poprawnego albo z powtórzonym id; zwraca liczbę nadanych."""
    cells = notebook["cells"]
    faulty = faulty_id_positions(cells, notebook["nbformat_minor"])
    for position in faulty:
        cell = cells[position]
        identifier = unique_cell_id(cells)
        if "id" in cell:
            cell["id"] = identifier
            continue
        ordered: dict = {}
        for key, value in cell.items():
            if "id" not in ordered and key > "id":
                ordered["id"] = identifier
            ordered[key] = value
        ordered.setdefault("id", identifier)
        cell.clear()
        cell.update(ordered)
    return len(faulty)


def validate_notebook(notebook, check_ids: bool = True) -> list[str]:
    """Lista problemów struktury nbformat 4 (pusta = poprawny); check_ids=False pomija naprawialne id komórek."""
    if not isinstance(notebook, dict):
        return ["korzeń nie jest obiektem"]
    problems = []
    if notebook.get("nbformat") != 4:
        problems.append("obsługiwany jest wyłącznie nbformat 4")
    if not isinstance(notebook.get("nbformat_minor"), int):
        problems.append("brak nbformat_minor")
    if not isinstance(notebook.get("metadata"), dict):
        problems.append("brak metadata")
    cells = notebook.get("cells")
    if not isinstance(cells, list):
        return problems + ["brak listy cells"]
    minor: int = notebook["nbformat_minor"] if isinstance(notebook.get("nbformat_minor"), int) else 0
    for position, cell in enumerate(cells):
        problems.extend(validate_cell(position, cell))
    if check_ids:
        problems.extend(f"komórka {position}: brak poprawnego albo unikalnego id (nbformat_minor >= 5)"
                        for position in faulty_id_positions(cells, minor))
    return problems


@dataclasses.dataclass
class NotebookFormat:
    """Klasa opisuje styl zapisu pliku notebooka, który kod odtwarza przy zapisie."""

    indent: int | None
    final_newline: bool
    byte_order_mark: bool
    crlf: bool


def parse_notebook(raw: bytes) -> tuple[dict, NotebookFormat]:
    """Zwraca parę (notebook, styl zapisu); niepoprawna struktura kończy się błędem NotebookError."""
    try:
        text = raw.decode("utf-8-sig")
        notebook = json.loads(text)
    except (UnicodeDecodeError, ValueError) as error:
        raise NotebookError(f"Plik nie jest poprawnym JSON w utf-8: {error}") from None
    problems = validate_notebook(notebook, check_ids=False)
    if problems:
        raise NotebookError("Niepoprawny notebook: " + "; ".join(problems[:3]))
    found = re.search(r"\n( +)\"", text)
    indent = len(found.group(1)) if found else (None if "\n" not in text.strip() else 1)
    return notebook, NotebookFormat(indent, text.endswith("\n"), raw.startswith(codecs.BOM_UTF8), detect_eol(text) == "crlf")


def dump_notebook(notebook: dict, style: NotebookFormat) -> bytes:
    text = json.dumps(notebook, indent=style.indent, ensure_ascii=False) + ("\n" if style.final_newline else "")
    if style.crlf:
        text = text.replace("\n", "\r\n")
    return (codecs.BOM_UTF8 if style.byte_order_mark else b"") + text.encode("utf-8")


def unique_cell_id(cells: list) -> str:
    used = {cell.get("id") for cell in cells}
    while True:
        candidate = secrets.token_hex(4)
        if candidate not in used:
            return candidate


def new_cell(notebook: dict, cell_type: str, source: str) -> dict:
    cell: dict = {"cell_type": cell_type}
    if cell_type == "code":
        cell["execution_count"] = None
    if notebook["nbformat_minor"] >= 5:
        cell["id"] = unique_cell_id(notebook["cells"])
    cell["metadata"] = {}
    if cell_type == "code":
        cell["outputs"] = []
    cell["source"] = split_source(source)
    return cell


def select_cell(cells: list, cell_id, index) -> int:
    if cell_id is not None:
        positions = [i for i, cell in enumerate(cells) if cell.get("id") == cell_id]
        if not positions:
            raise NotebookError(f"Brak komórki o id {cell_id}.")
        if index is not None and index != positions[0]:
            raise NotebookError("cell_id i index wskazują różne komórki.")
        return positions[0]
    if index is None:
        raise NotebookError("Podaj cell_id albo index (numeracja od 0).")
    if not 0 <= index < len(cells):
        raise NotebookError(f"index {index} poza zakresem: notebook ma {len(cells)} komórek (numeracja od 0).")
    return index


def set_cell_type(cell: dict, cell_type: str) -> None:
    if cell_type == "code":
        cell.setdefault("outputs", [])
        cell.setdefault("execution_count", None)
    else:
        cell.pop("outputs", None)
        cell.pop("execution_count", None)
    cell["cell_type"] = cell_type
    sorted_cell = dict(sorted(cell.items()))
    cell.clear()
    cell.update(sorted_cell)


def reset_outputs(cell: dict) -> bool:
    if cell.get("cell_type") != "code" or (not cell.get("outputs") and cell.get("execution_count") is None):
        return False
    cell["outputs"], cell["execution_count"] = [], None
    return True


def op_replace(notebook: dict, spec: dict) -> list[int]:
    cells = notebook["cells"]
    position = select_cell(cells, spec.get("cell_id"), spec.get("index"))
    source, cell_type = spec.get("source"), spec.get("cell_type")
    if source is None and cell_type is None:
        raise NotebookError("Akcja replace wymaga pola source albo cell_type.")
    if cell_type and cell_type != cells[position]["cell_type"]:
        set_cell_type(cells[position], cell_type)
    if source is not None:
        cells[position]["source"] = split_source(source)
        reset_outputs(cells[position])
    return [position]


def op_insert(notebook: dict, spec: dict) -> list[int]:
    cells = notebook["cells"]
    cell_type = spec.get("cell_type") or "code"
    if spec.get("cell_id") is not None and spec.get("index") is not None:
        raise NotebookError("Akcja insert przyjmuje cell_id (wstaw po komórce) albo index (pozycja nowej komórki), nie oba.")
    if spec.get("cell_id") is not None:
        position = select_cell(cells, spec["cell_id"], None) + 1
    elif spec.get("index") is not None:
        position = spec["index"]
        if not 0 <= position <= len(cells):
            raise NotebookError(f"index {position} poza zakresem wstawiania 0…{len(cells)}.")
    else:
        position = 0
    cells.insert(position, new_cell(notebook, cell_type, spec.get("source") or ""))
    return [position]


def op_delete(notebook: dict, spec: dict) -> list[int]:
    cells = notebook["cells"]
    position = select_cell(cells, spec.get("cell_id"), spec.get("index"))
    cells.pop(position)
    return [position]


def op_move(notebook: dict, spec: dict) -> list[int]:
    cells = notebook["cells"]
    position = select_cell(cells, spec.get("cell_id"), spec.get("index"))
    target = spec.get("new_index")
    if target is None or not 0 <= target < len(cells):
        raise NotebookError(f"Akcja move wymaga new_index z zakresu 0…{len(cells) - 1}.")
    cells.insert(target, cells.pop(position))
    return [target]


def op_duplicate(notebook: dict, spec: dict) -> list[int]:
    cells = notebook["cells"]
    position = select_cell(cells, spec.get("cell_id"), spec.get("index"))
    duplicate = json.loads(json.dumps(cells[position]))
    if "id" in duplicate:
        duplicate["id"] = unique_cell_id(cells)
    target = spec.get("new_index", position + 1)
    if not 0 <= target <= len(cells):
        raise NotebookError(f"new_index poza zakresem 0…{len(cells)}.")
    cells.insert(target, duplicate)
    return [target]


def op_clear_outputs(notebook: dict, spec: dict) -> list[int]:
    cells = notebook["cells"]
    if spec.get("cell_id") is None and spec.get("index") is None:
        return [i for i, cell in enumerate(cells) if reset_outputs(cell)]
    position = select_cell(cells, spec.get("cell_id"), spec.get("index"))
    if cells[position]["cell_type"] != "code":
        raise NotebookError("Tylko komórki code mają wyjścia.")
    reset_outputs(cells[position])
    return [position]


def op_normalize(notebook: dict, spec: dict) -> list[int]:
    """Usuwa wyjścia, numery wykonania i szum metadanych (kontrola wersji)."""
    changed = []
    for position, cell in enumerate(notebook["cells"]):
        touched = reset_outputs(cell)
        for key in NOISE_CELL_METADATA:
            touched = cell["metadata"].pop(key, None) is not None or touched
        if touched:
            changed.append(position)
    notebook["metadata"].pop("widgets", None)
    return changed


NOTEBOOK_OPS = {"replace": op_replace, "insert": op_insert, "delete": op_delete, "move": op_move, "copy": op_duplicate,
                "clear_outputs": op_clear_outputs, "normalize": op_normalize}


def count_lines(text: str) -> int:
    return len(text_lines(text))


def text_of(value) -> str:
    return "".join(value) if isinstance(value, list) else str(value)


def image_marker(mime: str, value) -> str:
    kib = max(1, round(len(text_of(value).strip()) * 3 / 4 / 1024))
    return f"[{mime} {kib} KB]"


def output_summary(output: dict) -> str:
    kind = output.get("output_type")
    if kind == "stream":
        return f"stream {output.get('name', 'stdout')} {count_lines(text_of(output.get('text', '')))}L"
    if kind in ("execute_result", "display_data"):
        parts = [image_marker(mime, value) if mime.startswith("image/") else f"{mime} {count_lines(text_of(value))}L"
                 for mime, value in output.get("data", {}).items()]
        return f"{kind} " + ", ".join(parts)
    if kind == "error":
        return f"error {output.get('ename', '')}: {_clip(str(output.get('evalue', '')), 80)}"
    return str(kind)


def output_lines(output: dict) -> list[str]:
    kind = output.get("output_type")
    if kind == "stream":
        return text_lines(text_of(output.get("text", "")))
    if kind in ("execute_result", "display_data"):
        data = output.get("data", {})
        rows = [image_marker(mime, value) for mime, value in data.items() if mime.startswith("image/")]
        return text_lines(text_of(data.get("text/plain", ""))) + rows
    if kind == "error":
        return [f"{output.get('ename', '')}: {output.get('evalue', '')}"]
    return []


def output_without_images(output: dict) -> dict:
    data = output.get("data")
    if not isinstance(data, dict):
        return output
    return {**output, "data": {mime: image_marker(mime, value) if mime.startswith("image/") else value for mime, value in data.items()}}


def _cell_header(position: int, cell: dict) -> str:
    header = f"[{position}] {cell['cell_type']}" + (f" {cell['id']}" if cell.get("id") else "")
    if cell["cell_type"] == "code" and cell.get("execution_count") is not None:
        header += f" exec={cell['execution_count']}"
    return header


def _cell_outline(header: str, source: str, cell_outputs: list[dict]) -> str:
    first = next((line.strip() for line in source.split("\n") if line.strip()), "")
    suffix = f" ({count_lines(source)}L" + (f", {len(cell_outputs)} out" if cell_outputs else "") + ")"
    return f"{header} {_clip(first, 60)}{suffix}".rstrip()


def _cell_outputs_rows(cell_outputs: list[dict], outputs: str, verbatim: list[str]) -> list[str]:
    """Wiersze wyjść komórki według trybu `outputs` (summary, text, full); wyjścia tekstowe trafiają też do `verbatim`."""
    if outputs == "summary":
        return [f"  out: {output_summary(o)}" for o in cell_outputs]
    if outputs == "text":
        rows: list[str] = []
        for output in cell_outputs:
            block = ["  out> " + line for line in output_lines(output)]
            rows.extend(block)
            verbatim.extend(block)
        return rows
    if outputs == "full" and cell_outputs:
        return ["  out: " + json.dumps([output_without_images(o) for o in cell_outputs], ensure_ascii=False, separators=(",", ":"))]
    return []


def render_cell(position: int, cell: dict, view: str, outputs: str, source_limit: int, verbatim: list[str]) -> list[str]:
    """Wiersze komórki; źródła i wyjścia tekstowe trafiają też do `verbatim` (treść dosłowna pomijana przez lint)."""
    source = source_text(cell)
    header = _cell_header(position, cell)
    cell_outputs = cell.get("outputs") or []
    if view == "outline":
        return [_cell_outline(header, source, cell_outputs)]
    lines = [header]
    shown = source if source_limit <= 0 or len(source) <= source_limit else source[:source_limit]
    if source:
        block = [("  " + line) if line else "" for line in shown.split("\n")]  # Puste wiersze zostają bez wcięcia, więc nie mają spacji końcowych.
        lines.extend(block)
        verbatim.append("\n".join(block))
    if len(shown) < len(source):
        lines.append(f"  …[+{len(source) - len(shown)} znaków; source_max_chars]")
    return lines + _cell_outputs_rows(cell_outputs, outputs, verbatim)


def select_cells(notebook: dict, arg: dict) -> list[int]:
    cells = notebook["cells"]
    chosen = list(range(len(cells)))
    index_range = _int_pair(arg, "index_range")
    if index_range:
        chosen = [i for i in chosen if index_range[0] <= i <= index_range[1]]
    ids = arg.get("cell_ids")
    if ids is not None:
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise core.ArgumentError("Pole cell_ids musi być listą napisów.")
        chosen = [i for i in chosen if cells[i].get("id") in ids]
    needle = _string(arg, "find")
    if needle:
        chosen = [i for i in chosen if needle in source_text(cells[i])]
    return chosen


def notebook_read(notebook: dict, arg: dict, ctx: core.Context, fmt: str, path: str) -> core.ToolResult:
    view = core.choice_argument(arg, "view", ("full", "outline"), "full")
    outputs = _opt("NOTEBOOK_OUTPUTS", core.choice_argument(arg, "outputs", OUTPUT_MODES, ""), "summary", choices=OUTPUT_MODES)
    limit = int(_opt("NOTEBOOK_SOURCE_MAX_CHARS", _optional_int(arg, "source_max_chars", 0, 10**7), 2000, kind="int"))
    chosen = select_cells(notebook, arg)
    rows: list[str] = []
    verbatim: list[str] = []
    for position in chosen:
        rows.extend(render_cell(position, notebook["cells"][position], view, outputs, limit, verbatim))
    text = "\n".join(rows) if rows else "0"
    data: dict = {"count": len(notebook["cells"]), "shown": len(chosen)}
    if fmt == "json":
        data["items"] = [{"index": i, "cell_type": notebook["cells"][i]["cell_type"], "id": notebook["cells"][i].get("id", ""),
                          "source": source_text(notebook["cells"][i])} for i in chosen]
    return core.ToolResult(data=data, text=text, verbatim=verbatim, etag=cache.etag(text),
                           digest=f"Odczytano {len(chosen)} z {data['count']} komórek", target=path)


def export_notebook(notebook: dict, export_format: str, path: str) -> core.ToolResult:
    language = (notebook["metadata"].get("language_info") or {}).get("name") or "python"
    blocks = []
    for position, cell in enumerate(notebook["cells"]):
        source = source_text(cell).rstrip("\n")
        if export_format == "py":
            body = source if cell["cell_type"] == "code" else "\n".join("# " + line for line in source.split("\n"))
            blocks.append(f"# %% [{cell['cell_type']}] {position}\n{body}")
        else:
            blocks.append(f"```{language}\n{source}\n```" if cell["cell_type"] == "code" else source)
    text = ("\n\n" if export_format == "md" else "\n").join(blocks) or "0"
    return core.ToolResult(data={"count": len(notebook["cells"])}, text=text, verbatim=text if blocks else [], etag=cache.etag(text),
                           digest=f"Wyeksportowano {len(blocks)} komórek jako {export_format}", target=path)


def syntax_warnings(notebook: dict, positions: list[int]) -> list[str]:
    language = (notebook["metadata"].get("language_info") or {}).get("name") or (notebook["metadata"].get("kernelspec") or {}).get("language")
    if language not in (None, "python"):
        return []
    problems = []
    for position in positions:
        if not 0 <= position < len(notebook["cells"]) or notebook["cells"][position]["cell_type"] != "code":
            continue
        lines = ["pass" if line.lstrip().startswith(("%", "!")) else line for line in source_text(notebook["cells"][position]).split("\n")]
        try:
            ast.parse("\n".join(lines))
        except SyntaxError as error:
            problems.append(f"komórka {position}: wiersz {error.lineno}: {error.msg}")
    return [f"warn: {_clip('; '.join(problems[:3]), 190)}"] if problems else []


def notebook_specs(arg: dict, action: str) -> list[dict]:
    """Operacje do wykonania: jedna z pól wejścia albo lista `ops`."""
    if action == "ops":
        items = arg.get("ops")
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_EDITS:
            raise core.ArgumentError(f"Pole ops musi być listą od 1 do {MAX_EDITS} operacji.")
        specs = []
        for number, item in enumerate(items, 1):
            if not isinstance(item, dict) or set(item) - set(NOTEBOOK_FIELDS) or item.get("action") not in BATCH_ACTIONS:
                raise core.ArgumentError(f"Element ops[{number}] musi być obiektem z polami {', '.join(NOTEBOOK_FIELDS)} i action z: {', '.join(BATCH_ACTIONS)}.")
            specs.append(validate_spec(item, f"ops[{number}]: "))
        return specs
    return [validate_spec({**{name: arg.get(name) for name in NOTEBOOK_FIELDS if name != "action"}, "action": action})]


def validate_spec(spec: dict, label: str = "") -> dict:
    try:
        clean = {"action": spec["action"]}
        if spec.get("cell_id") is not None:
            if not isinstance(spec["cell_id"], str) or not CELL_ID.match(spec["cell_id"]):
                raise core.ArgumentError("Pole cell_id musi być identyfikatorem komórki.")
            clean["cell_id"] = spec["cell_id"]
        for name in ("index", "new_index"):
            if spec.get(name) is not None:
                clean[name] = core.integer_argument(spec, name, 0, 0, 10**7)
        if spec.get("cell_type") is not None:
            clean["cell_type"] = core.choice_argument(spec, "cell_type", CELL_TYPES, "code")
        if spec.get("source") is not None:
            clean["source"] = _string(spec, "source")
    except core.ArgumentError as error:
        raise core.ArgumentError(label + str(error)) from None
    return clean


def notebook_confirmation(action: str, count: int, sha8: str, dry_run: bool) -> dict:
    head = "DRY" if dry_run else "OK"
    label = f"{count}ops" if action == "ops" else action
    row = f"{head} {label} {sha8}"
    return {"quiet": row, "compact": row}


def notebook_text_exceeds_limit(text: str, ctx: core.Context) -> bool:
    """Czy tekst wyniku przekracza limit rdzenia (`result_limit()` albo budżet tokenów) i zostanie ucięty z nadwyżką w pliku."""
    limit = core.result_limit()
    budget = getattr(ctx, "budget_tokens", 0) or 0
    if budget > 0 and max(200, budget * 4) < limit:
        limit = max(200, budget * 4)
    return len(text) > limit


def notebook_backup_path(path: str, raw: bytes) -> str:
    """Zwraca najnowszą kopię `.bak` pliku `path` o skrócie `raw` w katalogu kopii (nazwa: `<plik>.<czas>.<sha8>.bak`); pusty napis oznacza brak kopii."""
    pattern = os.path.join(glob.escape(backup_directory()), glob.escape(os.path.basename(path)) + ".*." + _sha(raw)[:8] + ".bak")
    found = glob.glob(pattern)
    return max(found, key=lambda item: os.stat(item).st_mtime) if found else ""


def _notebook_view(ctx: core.Context, arg: dict, notebook: dict, path: str, loaded: tuple[bytes, os.stat_result]) -> core.ToolResult:
    """Odczyt (`read`) albo eksport (`export`) notebooka; odczyt ostrzega o komórkach bez poprawnego id."""
    _register(ctx.session, path, loaded[0], loaded[1])
    if arg.get("action") == "export":
        return export_notebook(notebook, core.choice_argument(arg, "export_format", ("py", "md"), "py"), path)
    result = notebook_read(notebook, arg, ctx, ctx.fmt, path)
    if notebook_text_exceeds_limit(result.text or "", ctx):
        result.add_link(path, "notatnik")  # Wynik zostanie ucięty (nadwyżka), więc odnośnik do samego pliku.
    missing = len(faulty_id_positions(notebook["cells"], notebook["nbformat_minor"]))
    if missing:
        result.data["ids_missing"] = missing
        result.control.append(f"warn: komórki bez poprawnego id: {missing}; zapis albo normalize nada id")
    return result


def _apply_notebook_specs(notebook: dict, specs: list[dict]) -> list[int]:
    """Wykonuje operacje na notebooku w pamięci; zwraca pozycje zmienionych komórek, niepoprawny wynik to NotebookError."""
    changed: list[int] = []
    for spec in specs:
        changed.extend(NOTEBOOK_OPS[spec["action"]](notebook, spec))
    problems = validate_notebook(notebook)
    if problems:
        raise NotebookError("Wynik nie jest poprawnym notebookiem: " + "; ".join(problems[:3]))
    return changed


def notebook_handler(arg: dict, ctx: core.Context) -> core.ToolResult:
    file_path = _string(arg, "file_path", required=True, non_blank=True)
    action = core.choice_argument(arg, "action", NOTEBOOK_ACTIONS, "")
    if not action:
        raise core.ArgumentError("Pole action jest wymagane.")
    expect_sha = _hex_argument(arg, "expect_sha256")
    dry_run = core.boolean_argument(arg, "dry_run", False)
    export_format = core.choice_argument(arg, "export_format", ("py", "md"), "py")
    reading = action in ("read", "export")
    specs = [] if reading else notebook_specs(arg, action) if action != "normalize" else [{"action": "normalize"}]
    path = mcp_guard.check_path("read", file_path, tool="NotebookEdit") if reading else resolve_target("NotebookEdit", file_path)
    with _path_lock(path):
        loaded = read_file(path, max_bytes())
        if loaded is None:
            _fail("not_found", "Notebook nie istnieje.")
        raw, existing_stat = loaded
        try:
            notebook, style = parse_notebook(raw)
            if reading:
                return _notebook_view(ctx, {**arg, "action": action, "export_format": export_format}, notebook, path, loaded)
            _check_fresh(ctx.session, path, raw, expect_sha)
            assigned = assign_cell_ids(notebook)
            changed = _apply_notebook_specs(notebook, specs)
        except NotebookError as error:
            _fail("invalid_argument", str(error))
        new_raw = dump_notebook(notebook, style)
        check_result_size(len(new_raw))
        warnings = [f"warn: nadano id komórek: {assigned}" + (" (podgląd, bez zapisu)" if dry_run else "")] if assigned else []
        if _opt("NOTEBOOK_SYNTAX_CHECK", core.boolean_argument(arg, "syntax_check", None, allow_none=True), False, kind="bool"):
            warnings += syntax_warnings(notebook, changed)
        if not dry_run:
            warnings += commit_write(WriteTarget(path, raw, existing_stat, ctx.session), new_raw, backup_requested(arg))
    sha = _sha(new_raw)
    emit_change("NotebookEdit", path, raw.decode("utf-8", "replace"), new_raw.decode("utf-8", "replace"), dry_run)
    data = {"sha256": sha, "bytes": len(new_raw), "count": len(notebook["cells"]), "changed_cells": sorted(set(changed)), "dry_run": dry_run}
    if assigned:
        data["ids_assigned"] = assigned
    digest = f"{'Podgląd zmiany notebooka' if dry_run else 'Zmieniono notebook'}: {action}, komórek {len(notebook['cells'])}, sha {sha[:8]}"
    result = core.ToolResult(data=data, confirm=notebook_confirmation(action, len(specs), sha[:8], dry_run), digest=digest, control=warnings,
                             target=path, allow_save=False)
    result.add_link(path, "podgląd (dry_run)" if dry_run else f"zapisano: {len(notebook['cells'])} komórek")
    if not dry_run and backup_requested(arg):
        backup = notebook_backup_path(path, raw)
        if backup:
            result.add_link(backup, "kopia")
    return result


def text_field(description: str) -> dict:
    return {"type": "string", "description": description}


def schema_boolean(description: str) -> dict:
    return {"type": "boolean", "description": description}


def schema_integer(description: str, minimum: int = 0) -> dict:
    return {"type": "integer", "minimum": minimum, "description": description}


def schema_enum(values: tuple, description: str) -> dict:
    return {"type": "string", "enum": list(values), "description": description}


def schema_pair(description: str, minimum: int = 0) -> dict:
    return {"type": "array", "items": {"type": "integer", "minimum": minimum}, "minItems": 2, "maxItems": 2, "description": description}


WRITE_DESCRIPTION = """Zapisuje plik atomowo: tworzy, nadpisuje albo dopisuje treść na końcu lub na początku; wynik zawiera sha256, rozmiar i liczbę zmienionych wierszy.

# Instrukcje
- Treść pochodzi z dokładnie jednego z pól content i content_from.
- Nadpisanie istniejącego pliku wymaga odczytu pliku w sesji przed zapisem albo zgodnego expect_sha256; plik zmieniony po odczycie jest odrzucany.
- mode=create kończy się błędem exists, gdy plik istnieje.

NIE należy używać do zmiany fragmentu istniejącego pliku; służy do tego Edit. NIE należy zapisywać sekretów ani plików w ścieżkach chronionych.

Przykład: file_path „/ścieżka/plik.txt”, content „treść”, mode „create”."""

EDIT_DESCRIPTION = """Edytuje plik: zamienia fragment, zastępuje zakres wierszy albo wstawia tekst; zapis atomowy; wynik zawiera sha256, liczbę zamian i identyfikator undo.

# Instrukcje
- Sposób zmiany to dokładnie jedno z: old_string z new_string, line_range, insert_after albo insert_before (z at_line), {batch}undo.
- old_string musi pasować jednoznacznie; przy wielu dopasowaniach działają replace_all, occurrence, in_lines i expected_count.
{batch_line}- Edycja wymaga odczytu pliku w sesji przed zmianą albo zgodnego expect_sha256; brak dopasowania zwraca błąd z najbliższym fragmentem pliku.

NIE należy używać do zapisu całego pliku; służy do tego Write. NIE należy edytować plików w ścieżkach chronionych ani powtarzać odrzuconej zmiany bez poprawki.

Przykład: file_path „/ścieżka/plik.py”, old_string „a = 1”, new_string „a = 2”."""

NOTEBOOK_DESCRIPTION = """Odczytuje i zmienia notebook Jupyter (nbformat 4): komórki, wyjścia, eksport; zapis atomowy.

# Instrukcje
- Komórkę wskazuje cell_id albo index (numeracja od 0); insert wstawia po komórce cell_id albo na pozycji index.
- action=read zwraca źródła i podsumowanie wyjść (obraz jako znacznik rozmiaru); action=ops wykonuje listę operacji w jednym zapisie.
- Zmiana wymaga odczytu pliku .ipynb w sesji (action=read) przed zmianą albo zgodnego expect_sha256.
- Komórki bez poprawnego albo z powtórzonym id (nbformat_minor od 5) dostają nowe id przy zapisie i przy normalize.

NIE należy używać do uruchamiania komórek ani do plików innych niż .ipynb; służą do tego Bash oraz Read, Write i Edit. NIE należy zmieniać notebook w ścieżce chronionej.

Przykład: file_path „/ścieżka/analiza.ipynb”, action „replace”, index 2, source „print(1)”."""

WRITE_RESULT = {"sha256": {"type": "string"}, "bytes": {"type": "integer"}, "lines": {"type": "integer"}, "added": {"type": "integer"},
                "removed": {"type": "integer"}, "created": {"type": "boolean"}, "identical": {"type": "boolean"},
                "dry_run": {"type": "boolean"}}
EDIT_RESULT = {**WRITE_RESULT, "replacements": {"type": "integer"}, "skipped": {"type": "array", "items": {"type": "integer"}},
               "undo_id": {"type": "string"}, "undone": {"type": "boolean"}}
NOTEBOOK_RESULT = {"sha256": {"type": "string"}, "bytes": {"type": "integer"}, "count": {"type": "integer"}, "shown": {"type": "integer"},
                   "changed_cells": {"type": "array", "items": {"type": "integer"}}, "items": {"type": "array", "items": {"type": "object"}},
                   "dry_run": {"type": "boolean"}, "ids_assigned": {"type": "integer"}, "ids_missing": {"type": "integer"}}
WRITE_ANNOTATIONS = {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": False}


def write_spec() -> core.ToolSpec:
    properties = {
        "file_path": text_field("Ścieżka pliku do zapisu. Domyślnie brak (wymagany)."),
        "content": text_field("Treść do zapisania; wyklucza content_from. Domyślnie brak."),
        "mode": schema_enum(WRITE_MODES, "Tryb zapisu: create, overwrite, append albo prepend. Domyślnie overwrite."),
        "expect_sha256": text_field("Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zapis. Domyślnie brak."),
        "mkdir_parents": schema_boolean("Tworzy brakujące katalogi nadrzędne. Domyślnie false."),
        "mode_octal": text_field("Prawa pliku w zapisie ósemkowym (0644). Domyślnie prawa istniejącego pliku; nowy plik 0666 bez bitów umask."),
        "eol": schema_enum(("keep", "lf", "crlf"), "Końce wierszy treści: keep, lf albo crlf. Domyślnie keep (CRLF tylko, gdy istniejący plik używa CRLF)."),
        "skip_if_identical": schema_boolean("Pomija zapis, gdy treść jest identyczna z plikiem. Domyślnie true."),
        "content_from": text_field("Ścieżka pliku z treścią do zapisania; wyklucza content. Domyślnie brak."),
        "diff": schema_enum(DIFF_MODES, "Diff w wyniku: none, stat albo unified. Domyślnie stat (unified przy dry_run=true)."),
        "validate": schema_enum(VALIDATE_MODES, "Kontrola składni json, toml, xml i py: off, warn albo reject. Domyślnie warn."),
        "dry_run": schema_boolean("Zwraca diff, walidację i rozmiar bez zapisu. Domyślnie false."),
        "encoding": schema_enum(WRITE_ENCODINGS, "Kodowanie treści: utf-8, base64, cp1250 albo iso-8859-2. Domyślnie kodowanie istniejącego pliku, a dla nowego utf-8."),
        "backup": schema_boolean("Zapisuje kopię nadpisywanego pliku w katalogu kopii. Domyślnie false."),
        "final_newline": schema_enum(("keep", "add", "strip"), "Końcowy znak końca wiersza: keep, add albo strip. Domyślnie keep."),
    }
    levels = {name: "S" for name in ("skip_if_identical", "content_from", "diff", "validate", "dry_run")}
    levels.update({name: "F" for name in ("encoding", "backup", "final_newline")})
    return core.ToolSpec("Write", write_handler, "Zapis pliku", WRITE_DESCRIPTION, properties, ["file_path"], WRITE_ANNOTATIONS,
                         WRITE_RESULT, "write", levels=levels)


def edit_spec(batch: bool) -> core.ToolSpec:
    item = {"type": "object", "additionalProperties": False, "required": ["old_string", "new_string"],
            "properties": {"old_string": {"type": "string"}, "new_string": {"type": "string"}, "replace_all": {"type": "boolean"},
                           "expected_count": {"type": "integer"}, "occurrence": {"type": "integer"}, "regex": {"type": "boolean"},
                           "on_missing": {"type": "string", "enum": ["error", "skip"]},
                           "whitespace": {"type": "string", "enum": list(WHITESPACE_MODES)}, "whole_word": {"type": "boolean"}}}
    properties = {
        "file_path": text_field("Ścieżka pliku do edycji. Domyślnie brak (wymagany)."),
        "old_string": text_field("Fragment do zastąpienia; pusty napis w nieistniejącym pliku tworzy plik. Domyślnie brak."),
        "new_string": text_field("Tekst zastępczy; pusty napis usuwa fragment. Domyślnie brak."),
        "replace_all": schema_boolean("Zastępuje wszystkie dopasowania old_string; wyklucza occurrence. Domyślnie false."),
        "dry_run": schema_boolean("Zwraca diff bez zapisu. Domyślnie false."),
        "expect_sha256": text_field("Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak."),
        "occurrence": schema_integer("Numer dopasowania do zastąpienia; wyklucza replace_all. Domyślnie brak.", 1),
        "regex": schema_boolean("Traktuje old_string jako wyrażenie regularne, a new_string może zawierać grupy; wyklucza whitespace. Domyślnie false."),
        "expected_count": schema_integer("Wymagana liczba dopasowań; inna liczba odrzuca zmianę. Domyślnie brak.", 1),
        "diff": schema_enum(DIFF_MODES, "Diff w wyniku: none, stat albo unified. Domyślnie stat (unified przy dry_run=true)."),
        "context_lines": schema_integer("Liczba wierszy kontekstu wokół zmiany w wyniku, 0–50. Domyślnie 0."),
        "line_range": schema_pair("Zakres wierszy [od, do] zastępowany przez new_string. Domyślnie brak.", 1),
        "insert_after": text_field("Wiersz kotwicy, po którym wstawiany jest new_string. Domyślnie brak."),
        "insert_before": text_field("Wiersz kotwicy, przed którym wstawiany jest new_string. Domyślnie brak."),
        "at_line": schema_integer("Numer wiersza: pozycja wstawienia albo zawężenie kotwicy. Domyślnie brak.", 1),
        "in_lines": schema_pair("Zakres wierszy [od, do], w którym szukany jest old_string. Domyślnie cały plik.", 1),
        "whitespace": schema_enum(WHITESPACE_MODES, "Tolerancja białych znaków: exact, trailing, indent albo normalize. Domyślnie exact."),
        "undo": text_field("Identyfikator undo z wyniku edycji; przywraca poprzednią treść. Domyślnie brak."),
        "on_missing": schema_enum(("error", "skip"), "Zachowanie przy braku dopasowania: error albo skip. Domyślnie error."),
        "validate": schema_enum(VALIDATE_MODES, "Kontrola składni json, toml, xml i py: off, warn albo reject. Domyślnie warn."),
        "apply": schema_enum(("sequential", "independent"), "Semantyka edits: sequential (po kolei) albo independent (na tekście wyjściowym). Domyślnie sequential."),
        "whole_word": schema_boolean("Dopasowuje wyłącznie całe słowa. Domyślnie false."),
        "backup": schema_boolean("Zapisuje kopię pliku przed zmianą w katalogu kopii. Domyślnie false."),
    }
    if batch:
        properties["edits"] = {"type": "array", "minItems": 1, "maxItems": MAX_EDITS, "items": item,
                               "description": "Zmiany wykonywane transakcyjnie (wszystkie albo żadna); wyklucza pola pojedynczej zmiany. Domyślnie brak."}
    levels = {name: "S" for name in ("diff", "context_lines", "line_range", "insert_after", "insert_before", "at_line", "in_lines",
                                      "whitespace", "undo", "on_missing", "validate")}
    levels.update({"apply": "F", "whole_word": "F", "backup": "F"})
    description = EDIT_DESCRIPTION.format(batch="edits, " if batch else "",
                                          batch_line="- edits wykonuje serię zmian transakcyjnie: wszystko albo nic; błąd wskazuje niepasującą zmianę.\n" if batch else "")
    return core.ToolSpec("Edit", edit_handler, "Edycja pliku", description, properties, ["file_path"], WRITE_ANNOTATIONS,
                         EDIT_RESULT, "write", levels=levels)


def notebook_spec() -> core.ToolSpec:
    operation = {"type": "object", "additionalProperties": False, "required": ["action"],
                 "properties": {"action": {"type": "string", "enum": list(BATCH_ACTIONS)}, "cell_id": {"type": "string"},
                                "index": {"type": "integer"}, "new_index": {"type": "integer"},
                                "cell_type": {"type": "string", "enum": list(CELL_TYPES)}, "source": {"type": "string"}}}
    properties = {
        "file_path": text_field("Ścieżka pliku .ipynb. Domyślnie brak (wymagany)."),
        "action": schema_enum(NOTEBOOK_ACTIONS, "Operacja: read, replace, insert, delete, move, copy, clear_outputs, normalize, export albo ops. Domyślnie brak (wymagany)."),
        "cell_id": text_field("Identyfikator komórki (litery, cyfry, _ i -; do 64 znaków). Domyślnie brak."),
        "index": schema_integer("Numer komórki od 0; dla insert pozycja nowej komórki. Domyślnie brak."),
        "new_index": schema_integer("Docelowa pozycja komórki dla move i copy. Domyślnie brak (copy wstawia po oryginale)."),
        "cell_type": schema_enum(CELL_TYPES, "Typ komórki: code, markdown albo raw. Domyślnie code przy insert."),
        "source": text_field("Nowa treść komórki. Domyślnie brak."),
        "view": schema_enum(("full", "outline"), "Widok odczytu: full albo outline (zarys). Domyślnie full."),
        "index_range": schema_pair("Zakres numerów komórek [od, do] w odczycie. Domyślnie wszystkie komórki."),
        "cell_ids": {"type": "array", "items": {"type": "string"}, "description": "Identyfikatory komórek do odczytu. Domyślnie wszystkie komórki."},
        "outputs": schema_enum(OUTPUT_MODES, "Wyjścia w odczycie: none, summary, text albo full. Domyślnie summary."),
        "find": text_field("Tekst wyszukiwany w źródłach komórek przy odczycie; zwraca tylko komórki zawierające tekst. Domyślnie brak."),
        "source_max_chars": schema_integer("Najwyższa liczba znaków źródła komórki w odczycie; 0 oznacza brak limitu. Domyślnie 2000."),
        "ops": {"type": "array", "minItems": 1, "maxItems": MAX_EDITS, "items": operation,
                "description": "Operacje wykonywane w jednym zapisie, gdy action=ops. Domyślnie brak."},
        "expect_sha256": text_field("Oczekiwany sha256 pliku (8–64 znaki szesnastkowe); niezgodny odrzuca zmianę. Domyślnie brak."),
        "export_format": schema_enum(("py", "md"), "Format eksportu: py albo md. Domyślnie py."),
        "syntax_check": schema_boolean("Sprawdza składnię zmienionych komórek code. Domyślnie false."),
        "dry_run": schema_boolean("Zwraca podgląd zmiany bez zapisu. Domyślnie false."),
        "backup": schema_boolean("Zapisuje kopię pliku przed zmianą w katalogu kopii. Domyślnie false."),
    }
    levels = {name: "S" for name in ("view", "index_range", "cell_ids", "outputs", "find", "source_max_chars", "ops", "expect_sha256",
                                      "export_format")}
    levels.update({"syntax_check": "F", "dry_run": "F", "backup": "F"})
    return core.ToolSpec("NotebookEdit", notebook_handler, "Notebook Jupyter", NOTEBOOK_DESCRIPTION, properties,
                         ["file_path", "action"], WRITE_ANNOTATIONS, NOTEBOOK_RESULT, "write", levels=levels)


def build_tools() -> list[core.ToolSpec]:
    return [write_spec(), edit_spec(bool(_opt("EDIT_BATCH", default=True, kind="bool"))), notebook_spec()]


TOOLS = build_tools()


def tool_specs() -> dict:
    """Zwraca interfejs modułów narzędzi używany przez `program.py`: {nazwa: ToolSpec}."""
    return {spec.name: spec for spec in TOOLS}

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
