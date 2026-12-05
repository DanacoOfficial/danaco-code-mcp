# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/src/danaco_web/http.py
# Responsibility:   Transport HTTP narzędzi `Fetch` i `SearchWeb`.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Transport HTTP narzędzi `Fetch` i `SearchWeb`: ochrona SSRF, połączenie z zatwierdzonym adresem IP, przekierowania,
pamięć podręczna z warunkowym GET, dekompresja z limitem. Tylko biblioteka standardowa.

Każdy adres (także po przekierowaniu) przechodzi kontrolę schematu, hosta i publicznego adresu IP; `allow_local` zdejmuje kontrolę IP.
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import http.client
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import threading
import time
import urllib.parse
import zlib
from collections.abc import Callable
from typing import Any, NamedTuple, TypedDict, Unpack

DEFAULT_USER_AGENT = "Danaco Code CLI"
DEFAULT_ACCEPT = "text/html,application/xhtml+xml,application/json;q=0.9,text/plain;q=0.8,*/*;q=0.5"
NO_BYPASS_HINT = "Nie należy szukać obejścia."
REDIRECT_STATUSES = (301, 302, 303, 307, 308)
RETRY_STATUSES = (429, 502, 503, 504)
#: Zbiór zawiera nagłówki żądania dozwolone w polu `headers` (bez Authorization, Cookie i podobnych).
ALLOWED_HEADERS = ("accept", "accept-language", "cache-control", "if-none-match", "if-modified-since", "range", "referer",
                   "user-agent")
METADATA_HOSTS = ("metadata.google.internal", "metadata.goog", "metadata", "instance-data", "instance-data.ec2.internal",
                  "metadata.azure.internal")
METADATA_NETWORKS = tuple(ipaddress.ip_network(n) for n in (
    "169.254.169.254/32", "169.254.170.2/32", "169.254.169.123/32", "100.100.100.200/32", "192.0.0.192/32", "168.63.129.16/32",
    "fd00:ec2::254/128", "fd00:ec2::23/128"))
NAT64_NETWORK = ipaddress.ip_network("64:ff9b::/96")


class WebError(Exception):
    """Wyjątek opisuje błąd operacji sieciowej. `code` pochodzi z listy kodów rdzenia: invalid_argument, ssrf_blocked, not_found, network,
    loop, binary, no_match."""

    def __init__(self, code: str, message: str, hint: str = "", retryable: bool = False):
        super().__init__(message)
        self.code, self.message, self.hint, self.retryable = code, message, hint, retryable


@dataclasses.dataclass
class FetchConfig:
    max_bytes: int = 2097152                 # DANACO_CODE_MCP_WEB_FETCH_MAX_BYTES: pobieranie z jednego adresu, po dekompresji.
    timeout_s: float = 30.0                  # DANACO_CODE_MCP_WEB_FETCH_TIMEOUT_S.
    cache_ttl_s: int = 900                   # DANACO_CODE_MCP_WEB_FETCH_CACHE_TTL_S, 0 wyłącza pamięć podręczną.
    allow_local: bool = False                # DANACO_CODE_MCP_WEB_LOCAL_ALLOWED.
    hosts_denied: tuple[str, ...] = ()       # DANACO_CODE_MCP_WEB_HOSTS_DENIED: nazwy, domeny, adresy i sieci CIDR.
    revalidate: bool = True                  # DANACO_CODE_MCP_WEB_FETCH_REVALIDATE.
    retries: int = 1                         # DANACO_CODE_MCP_WEB_FETCH_RETRIES.
    compression: bool = True                 # DANACO_CODE_MCP_WEB_FETCH_COMPRESSION.
    user_agent: str = DEFAULT_USER_AGENT     # DANACO_CODE_MCP_WEB_FETCH_USER_AGENT.
    max_redirects: int = 5
    cache_dir: str = ""                      # Pusty wyłącza pamięć podręczną.
    cache_max_bytes: int = 64 * 1024 * 1024


@dataclasses.dataclass
class Response:
    status: int
    reason: str
    url: str                                  # Pole zawiera adres końcowy po przekierowaniach.
    headers: dict[str, str]                   # Nazwy są zapisane małymi literami, a powtórzone nagłówki łączy przecinek.
    raw_headers: list[tuple[str, str]]
    body: bytes
    truncated: bool = False                   # Pole oznacza pobieranie przerwane limitem max_bytes.
    redirects: list[tuple[int, str]] = dataclasses.field(default_factory=list)   # Pole zawiera listę par [(status, adres)].
    cache: str = "miss"                       # Miss | hit | revalidated | bypass.
    elapsed_ms: int = 0
    version: str = "1.1"


@dataclasses.dataclass(frozen=True)
class Target:
    scheme: str
    host: str          # Pole zawiera host w ASCII (IDNA), małymi literami, bez nawiasów IPv6.
    port: int
    path_query: str
    url: str           # Pole zawiera postać znormalizowaną bez fragmentu.


_QUOTE_SAFE = "/%:@!$&'()*+,;=~-._[]"


def _split_url(url: Any) -> tuple[urllib.parse.SplitResult, int | None]:
    """Zwraca adres po kontroli długości, znaków sterujących, schematu, hosta i danych uwierzytelniających oraz jego port."""
    if not isinstance(url, str) or not url.strip():
        raise WebError("invalid_argument", "Pole url jest wymagane.", 'Podaj pełny adres, np. url="https://example.org/".')
    url = url.strip()
    if len(url) > 8192:
        raise WebError("invalid_argument", "Adres jest dłuższy niż 8192 znaki.")
    if re.search(r"[\x00-\x1f\x7f]", url):
        raise WebError("invalid_argument", "Adres zawiera znaki sterujące.")
    try:
        parts = urllib.parse.urlsplit(url.replace(" ", "%20"))
        port = parts.port
    except ValueError:
        raise WebError("invalid_argument", "Adres jest niepoprawny.") from None
    if parts.scheme.lower() not in ("http", "https"):
        raise WebError("invalid_argument", "Dozwolone są wyłącznie adresy http i https.")
    if not parts.hostname:
        raise WebError("invalid_argument", "Adres nie zawiera nazwy hosta.")
    if parts.username is not None or parts.password is not None:
        raise WebError("invalid_argument", "Adres z danymi uwierzytelniającymi jest niedozwolony.")
    return parts, port


def _ascii_host(hostname: str) -> str:
    """Zwraca nazwę hosta małymi literami, bez końcowej kropki, w postaci ASCII (IDNA)."""
    host = hostname.rstrip(".").lower()
    if not host:
        raise WebError("invalid_argument", "Adres nie zawiera nazwy hosta.")
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError:
        raise WebError("invalid_argument", "Nazwa hosta jest niepoprawna.") from None


def parse_url(url: str) -> Target:
    parts, port = _split_url(url)
    scheme = parts.scheme.lower()
    host = _ascii_host(parts.hostname or "")
    if port is None:
        port = 443 if scheme == "https" else 80
    path = urllib.parse.quote(parts.path or "/", safe=_QUOTE_SAFE)
    query = urllib.parse.quote(parts.query, safe=_QUOTE_SAFE + "?") if parts.query else ""
    path_query = path + ("?" + query if query else "")
    default = 443 if scheme == "https" else 80
    shown_host = f"[{host}]" if ":" in host else host
    normal = f"{scheme}://{shown_host}{'' if port == default else ':' + str(port)}{path_query}"
    return Target(scheme, host, port, path_query, normal)


def _embedded_addresses(ip) -> list:
    """Adresy IPv4 ukryte w IPv6 (mapowany IPv4, 6to4, Teredo, NAT64, zgodny z IPv4)."""
    found = []
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            found.append(ip.ipv4_mapped)
        if ip.sixtofour:
            found.append(ip.sixtofour)
        if ip.teredo:
            found.extend(ip.teredo)
        if ip in NAT64_NETWORK or int(ip) >> 32 == 0:
            found.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return found


def blocked_reason(ip) -> str:
    """Powód odrzucenia adresu IP albo pusty napis, gdy adres jest publiczny."""
    if isinstance(ip, str):
        ip = ipaddress.ip_address(ip)
    for candidate in [ip, *_embedded_addresses(ip)]:
        if any(candidate in net for net in METADATA_NETWORKS):
            return "adres metadanych chmury"
        if candidate.is_loopback:
            return "adres pętli zwrotnej"
        if candidate.is_link_local:
            return "adres link-local"
        if candidate.is_unspecified:
            return "adres nieokreślony"
        if candidate.is_multicast:
            return "adres multicast"
        if candidate.is_private:
            return "adres prywatny"
        if candidate.is_reserved:
            return "adres zarezerwowany"
        if not candidate.is_global:
            return "adres niepubliczny"
    return ""


def parse_denied(raw) -> tuple:
    """Zwraca listę odrzucanych hostów z napisu rozdzielonego przecinkami albo białymi znakami, albo z listy."""
    if isinstance(raw, str):
        raw = [item for item in re.split(r"[,\s]+", raw) if item]
    return tuple(str(item).strip().lower() for item in raw or () if str(item).strip())


def _is_network(entry: str) -> bool:
    try:
        ipaddress.ip_network(entry.lstrip("*"), strict=False)
        return True
    except ValueError:
        return False


def _denied_match(host: str, ips: list, denied: tuple) -> bool:
    for entry in denied:
        entry = entry.lstrip("*")
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            network = None
        if network is not None:
            if any(ipaddress.ip_address(ip) in network for ip in ips if ipaddress.ip_address(ip).version == network.version):
                return True
            continue
        bare = entry.strip(".")
        if bare and (host == bare or host.endswith("." + bare)):
            return True
    return False


def _getaddrinfo(host: str, port: int, timeout: float) -> list:
    """Rozwiązanie nazwy z limitem czasu (getaddrinfo nie ma własnego)."""
    box: dict = {}

    def run():
        try:
            box["v"] = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except Exception as error:  # noqa: BLE001 — każdy błąd rozwiązywania ma dla wywołującego to samo znaczenie
            box["e"] = error

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(timeout)
    if worker.is_alive():
        raise WebError("network", "Przekroczono czas rozwiązywania nazwy hosta.", retryable=True)
    if "e" in box:
        raise WebError("network", "Nie rozwiązano nazwy hosta.")
    ips: list = []
    for info in box["v"]:
        ip = info[4][0].split("%")[0]
        if ip not in ips:
            ips.append(ip)
    return ips


def _check_host_name(host: str, cfg: FetchConfig) -> None:
    """Nazwa hosta nie może być na liście odrzuconych ani wskazywać metadanych chmury albo hosta lokalnego."""
    denied = cfg.hosts_denied
    if denied and _denied_match(host, [], tuple(d for d in denied if not _is_network(d))):
        raise WebError("ssrf_blocked", "Host jest na liście odrzuconych (DANACO_CODE_MCP_WEB_HOSTS_DENIED).", NO_BYPASS_HINT)
    if not cfg.allow_local and (host in METADATA_HOSTS or host == "localhost" or host.endswith(".localhost")):
        raise WebError("ssrf_blocked", "Adres docelowy jest zablokowany przez politykę sieci.", NO_BYPASS_HINT)


def _check_addresses(host: str, ips: list[str], cfg: FetchConfig) -> None:
    """Adresy IP hosta nie mogą należeć do sieci odrzuconych ani być niepubliczne (chyba że `allow_local`)."""
    denied = cfg.hosts_denied
    if denied and _denied_match(host, ips, tuple(d for d in denied if _is_network(d))):
        raise WebError("ssrf_blocked", "Adres hosta jest na liście odrzuconych (DANACO_CODE_MCP_WEB_HOSTS_DENIED).", NO_BYPASS_HINT)
    if cfg.allow_local:
        return
    for ip in ips:
        reason = blocked_reason(ip)
        if reason:
            raise WebError("ssrf_blocked", f"Adres docelowy jest zablokowany przez politykę sieci ({reason}).", NO_BYPASS_HINT)


def resolve_host(host: str, port: int, cfg: FetchConfig, timeout: float | None = None) -> list[str]:
    """Zwraca adresy IP hosta zatwierdzone przez politykę sieci (lista niepusta) albo zgłasza WebError."""
    host = host.rstrip(".").lower()
    _check_host_name(host, cfg)
    try:
        ipaddress.ip_address(host)
        ips = [host]
    except ValueError:
        ips = _getaddrinfo(host, port, timeout if timeout is not None else cfg.timeout_s)
    if not ips:
        raise WebError("network", "Nie rozwiązano nazwy hosta.")
    _check_addresses(host, ips, cfg)
    return ips


_SSL_CONTEXT: ssl.SSLContext | None = None
_SSL_LOCK = threading.Lock()


def ssl_context() -> ssl.SSLContext:
    global _SSL_CONTEXT
    with _SSL_LOCK:
        if _SSL_CONTEXT is None:
            _SSL_CONTEXT = ssl.create_default_context()
        return _SSL_CONTEXT


def _connect_any(ips: list, port: int, timeout: float) -> socket.socket:
    last: OSError | None = None
    for ip in ips:
        try:
            sock = socket.create_connection((ip, port), timeout=timeout)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            return sock
        except OSError as error:
            last = error
    if isinstance(last, TimeoutError):
        raise WebError("network", "Przekroczono czas nawiązywania połączenia.", retryable=True)
    raise WebError("network", f"Brak połączenia z hostem ({getattr(last, 'strerror', None) or 'błąd sieci'}).", retryable=True)


class PinnedHTTPConnection(http.client.HTTPConnection):
    """Połączenie z zatwierdzonym adresem IP; nazwa hosta zostaje tylko w nagłówku Host."""

    def __init__(self, host, port, ips, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ips = list(ips)

    def connect(self):
        self.sock = _connect_any(self._ips, self.port, self.timeout)


class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Jak wyżej, z TLS: SNI i weryfikacja certyfikatu dotyczą nazwy hosta, nie adresu IP."""

    def __init__(self, host, port, ips, timeout, context):
        super().__init__(host, port, timeout=timeout, context=context)
        self._ips = list(ips)

    def connect(self):
        sock = _connect_any(self._ips, self.port, self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except ssl.SSLError as error:
            sock.close()
            raise WebError("network", f"Błąd TLS ({error.reason or 'nieudane uzgadnianie'}).") from None
        except OSError:
            sock.close()
            raise


def _write_private(path: str, data: bytes) -> None:
    """Zapis atomowy pliku 0600; po błędzie plik tymczasowy jest usuwany."""
    temp = f"{path}.{secrets.token_hex(3)}.tmp"
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
        os.replace(temp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.unlink(temp)
        raise


class DiskCache:
    """Klasa realizuje pamięć podręczną na dysku (pliki 0600 w katalogu 0700): dla klucza zapisuje plik metadanych JSON i plik treści."""

    def __init__(self, directory: str, max_bytes: int = 64 * 1024 * 1024):
        self.directory, self.max_bytes = directory, max_bytes
        self.usable = bool(directory)
        if self.usable:
            try:
                os.makedirs(directory, mode=0o700, exist_ok=True)
                info = os.lstat(directory)
                self.usable = os.path.isdir(directory) and not os.path.islink(directory) and info.st_uid == os.geteuid()
                if self.usable and info.st_mode & 0o077:
                    os.chmod(directory, 0o700)
            except OSError:
                self.usable = False

    def _paths(self, key: str) -> tuple:
        base = os.path.join(self.directory, key)
        return base + ".json", base + ".bin"

    def get(self, key: str) -> tuple[dict[str, Any], bytes] | None:
        if not self.usable:
            return None
        meta_path, body_path = self._paths(key)
        try:
            with open(meta_path, encoding="utf-8") as stream:
                meta = json.load(stream)
            with open(body_path, "rb") as stream:
                body = stream.read()
        except (OSError, ValueError):
            return None
        if not isinstance(meta, dict) or meta.get("size") != len(body):
            return None
        return meta, body

    def put(self, key: str, meta: dict, body: bytes) -> None:
        if not self.usable:
            return
        meta_path, body_path = self._paths(key)
        try:
            _write_private(body_path, body)
            _write_private(meta_path, json.dumps(dict(meta, size=len(body))).encode("utf-8"))
            self.prune()
        except OSError:
            return

    def touch(self, key: str, meta: dict) -> None:
        if not self.usable:
            return
        with contextlib.suppress(OSError):
            _write_private(self._paths(key)[0], json.dumps(meta).encode("utf-8"))

    def prune(self) -> None:
        try:
            entries = []
            total = 0
            for name in os.listdir(self.directory):
                path = os.path.join(self.directory, name)
                info = os.lstat(path)
                total += info.st_size
                entries.append((info.st_mtime, info.st_size, path))
            if total <= self.max_bytes:
                return
            for _, size, path in sorted(entries):
                os.unlink(path)
                total -= size
                if total <= self.max_bytes * 0.8:
                    break
        except OSError:
            return


def cache_key(method: str, url: str, allow_local: bool) -> str:
    return hashlib.sha256(f"{method}\0{url}\0{int(allow_local)}\0{DEFAULT_ACCEPT}".encode()).hexdigest()[:40]


def _cache_control(headers: dict) -> dict:
    result = {}
    for part in headers.get("cache-control", "").lower().split(","):
        name, _, value = part.strip().partition("=")
        if name:
            result[name] = value.strip('" ')
    return result


def sanitize_headers(headers) -> dict:
    """Nagłówki żądania z listy dozwolonej (nazwy małymi literami); inne powodują błąd, nie ciche pominięcie."""
    clean: dict = {}
    if headers in (None, {}):
        return clean
    if not isinstance(headers, dict):
        raise WebError("invalid_argument", "Pole headers musi być obiektem nazwa: wartość.")
    for name, value in headers.items():
        lowered = str(name).strip().lower()
        if lowered not in ALLOWED_HEADERS:
            raise WebError("invalid_argument", f"Nagłówek {name} nie jest dozwolony. Dozwolone: {', '.join(ALLOWED_HEADERS)}.")
        text = str(value)
        if re.search(r"[\x00-\x1f\x7f]", text) or len(text) > 1024:
            raise WebError("invalid_argument", f"Wartość nagłówka {name} jest niepoprawna.")
        clean[lowered] = text
    return clean


def _decoder(encoding: str):
    encoding = (encoding or "").strip().lower()
    if encoding in ("gzip", "x-gzip"):
        return zlib.decompressobj(zlib.MAX_WBITS | 16)
    if encoding == "deflate":
        return zlib.decompressobj(zlib.MAX_WBITS)
    if encoding in ("", "identity"):
        return None
    raise WebError("binary", f"Nieobsługiwane kodowanie treści ({encoding}).")


def _expired(plan: RequestPlan) -> bool:
    """Czy łączny limit czasu żądania upłynął albo został wymuszony przez wątek nadzorczy połączenia."""
    return plan.expired or time.monotonic() >= plan.deadline


def _read_chunk(resp: http.client.HTTPResponse, plan: RequestPlan) -> tuple[bytes, bool]:
    """(porcja treści, czy odpowiedź urwano z częściową treścią); przekroczenie czasu i przerwane połączenie to WebError.

    Jedno odczytanie gniazda (`read1`), więc powolne źródło nie blokuje odczytu do zapełnienia porcji; koniec strumienia wymuszony
    po upływie limitu czasu nie jest traktowany jako kompletna treść."""
    if _expired(plan):
        raise WebError("network", "Przekroczono czas pobierania.", retryable=True)
    try:
        chunk = resp.read1(65536)
    except TimeoutError:
        raise WebError("network", "Przekroczono czas pobierania.", retryable=True) from None
    except (http.client.HTTPException, OSError) as error:
        if isinstance(error, http.client.IncompleteRead) and error.partial and not _expired(plan):
            return error.partial, True
        message = "Przekroczono czas pobierania." if _expired(plan) else "Połączenie przerwane w trakcie pobierania."
        raise WebError("network", message, retryable=True) from None
    if not chunk and plan.expired:
        raise WebError("network", "Przekroczono czas pobierania.", retryable=True)
    return chunk, False


def _feed(decoder: Any, chunk: bytes, out: bytearray, limit: int) -> bool:
    """Dopisuje porcję do `out` (z dekompresją, najwyżej `limit` + 1 bajtów); False, gdy dekompresja zawiodła po odczycie części treści."""
    if decoder is None:
        out += chunk[: limit + 1 - len(out)]
        return True
    data = chunk
    try:
        while data and len(out) <= limit:
            out += decoder.decompress(data, limit - len(out) + 1)
            data = decoder.unconsumed_tail
    except zlib.error:
        if out:
            return False
        raise WebError("binary", "Treść ma niepoprawną kompresję.") from None
    return True


def _read_body(resp: http.client.HTTPResponse, encoding: str, plan: RequestPlan) -> tuple[bytes, bool]:
    """(treść po dekompresji, czy ucięto limitem). Limit dotyczy bajtów po dekompresji (ochrona przed bombą kompresji)."""
    limit = plan.max_bytes
    decoder = _decoder(encoding)
    out = bytearray()
    received = 0
    declared = resp.getheader("Content-Length", "") or ""
    total = int(declared) if declared.isdigit() else None
    while True:
        chunk, interrupted = _read_chunk(resp, plan)
        received += len(chunk)
        _notify(plan.on_progress, received, total)
        if interrupted:
            if decoder is None:
                out += chunk[: limit + 1 - len(out)]
            break
        if not chunk or not _feed(decoder, chunk, out, limit) or len(out) > limit:
            break
    if decoder is not None and len(out) <= limit:
        with contextlib.suppress(zlib.error):
            out += decoder.flush()[: limit + 1 - len(out)]
    truncated = len(out) > limit
    if truncated:
        del out[limit:]
    return bytes(out), truncated


@dataclasses.dataclass
class RequestPlan:
    """Klasa przechowuje parametry żądania wspólne dla wszystkich kroków przekierowań: metoda, nagłówki, limity i nagłówki warunkowego GET."""

    method: str
    headers: dict[str, str]
    follow: bool
    timeout: float
    max_bytes: int
    conditional: dict[str, str]
    deadline: float = 0.0     # Pole zawiera chwilę (time.monotonic) końca łącznego limitu czasu: połączenie, nagłówki, treść i powtórzenia.
    expired: bool = False     # Wątek nadzorczy ustawia to pole po wymuszeniu zamknięcia połączenia.
    on_progress: Callable[[int, int | None], None] | None = None  # Funkcja przyjmuje (odebrane bajty, Content-Length albo None) i wywołuje się po każdym odczycie treści.
    on_retry: Callable[[int, int, str], None] | None = None       # Funkcja przyjmuje (numer próby, liczba prób, przyczyna) i wywołuje się przed powtórzeniem.


def _notify(hook: Callable[..., None] | None, *args: Any) -> None:
    """Wywołuje hak postępu; błąd haka nie przerywa pobierania."""
    if hook is not None:
        with contextlib.suppress(Exception):
            hook(*args)


def _remaining(plan: RequestPlan) -> float:
    """Zwraca sekundy do końca łącznego limitu czasu; po jego upływie zgłasza WebError (bez powtórzenia)."""
    left = plan.deadline - time.monotonic()
    if left <= 0 or plan.expired:
        raise WebError("network", "Przekroczono czas pobierania.")
    return left


def _abort_connection(conn: http.client.HTTPConnection, plan: RequestPlan) -> None:
    """Wymusza koniec zablokowanego odczytu po upływie łącznego limitu czasu (zamyka gniazdo połączenia)."""
    plan.expired = True
    sock = getattr(conn, "sock", None)
    if sock is not None:
        with contextlib.suppress(OSError):
            sock.shutdown(socket.SHUT_RDWR)


def _open_connection(target: Target, ips: list[str], timeout: float) -> http.client.HTTPConnection:
    if target.scheme == "https":
        return PinnedHTTPSConnection(target.host, target.port, ips, timeout, ssl_context())
    return PinnedHTTPConnection(target.host, target.port, ips, timeout)


def _send_request(conn: http.client.HTTPConnection, plan: RequestPlan, target: Target, headers: dict[str, str]) -> http.client.HTTPResponse:
    """Wysyła żądanie i czyta nagłówki odpowiedzi; błędy sieci i TLS to WebError."""
    try:
        conn.request(plan.method, target.path_query, headers=headers)
        return conn.getresponse()
    except WebError:
        raise
    except TimeoutError:
        raise WebError("network", "Przekroczono czas oczekiwania na odpowiedź.", retryable=True) from None
    except ssl.SSLError as error:
        if _expired(plan):
            raise WebError("network", "Przekroczono czas oczekiwania na odpowiedź.", retryable=True) from None
        raise WebError("network", f"Błąd TLS ({error.reason or 'połączenie przerwane'}).") from None
    except (http.client.HTTPException, OSError) as error:
        if _expired(plan):
            raise WebError("network", "Przekroczono czas oczekiwania na odpowiedź.", retryable=True) from None
        raise WebError("network", f"Błąd połączenia ({error.__class__.__name__}).", retryable=True) from None


def _merge_headers(raw: list[tuple[str, str]]) -> dict[str, str]:
    """Zwraca nagłówki odpowiedzi (nazwy małymi literami); powtórzone łączone przecinkiem, `set-cookie` znakiem nowej linii."""
    merged: dict[str, str] = {}
    for name, value in raw:
        lowered = name.lower()
        separator = "\n" if lowered == "set-cookie" else ", "
        merged[lowered] = value if lowered not in merged else merged[lowered] + separator + value
    return merged


def _single_request(target: Target, ips: list[str], headers: dict[str, str], plan: RequestPlan) -> Response:
    """Jedno żądanie w granicach łącznego limitu czasu: połączenie, nagłówki i treść; wątek nadzorczy przerywa zawieszone połączenie."""
    remaining = _remaining(plan)
    conn = _open_connection(target, ips, remaining)
    abort_timer = threading.Timer(remaining, _abort_connection, args=(conn, plan))
    abort_timer.daemon = True
    abort_timer.start()
    started = time.monotonic()
    try:
        resp = _send_request(conn, plan, target, headers)
        raw = resp.getheaders()
        merged = _merge_headers(raw)
        body, truncated = b"", False
        redirecting = resp.status in REDIRECT_STATUSES and "location" in merged
        has_body = plan.method != "HEAD" and resp.status not in (204, 304) and not (redirecting and plan.follow)
        if has_body:
            body, truncated = _read_body(resp, merged.get("content-encoding", ""), plan)
        return Response(resp.status, resp.reason or "", target.url, merged, raw, body, truncated, [], "miss",
                        int((time.monotonic() - started) * 1000), {10: "1.0", 11: "1.1"}.get(resp.version, "1.1"))
    finally:
        abort_timer.cancel()
        conn.close()


def _chain_headers(cfg: FetchConfig, custom: dict[str, str], conditional: dict[str, str] | None) -> dict[str, str]:
    """Zwraca nagłówki jednego kroku: domyślne, pole `headers` (nazwy w zapisie Capitalized-Words) i nagłówki warunkowe pierwszego kroku."""
    request_headers = {
        "User-Agent": cfg.user_agent, "Accept": DEFAULT_ACCEPT, "Connection": "close",
        "Accept-Encoding": "gzip, deflate" if cfg.compression else "identity"}
    for name, value in custom.items():
        request_headers["-".join(part.capitalize() for part in name.split("-"))] = value
    request_headers.update(conditional or {})
    return request_headers


def _request_chain(url: str, plan: RequestPlan, cfg: FetchConfig, first_ips: list[str] | None = None) -> Response:
    """Żądanie z ręcznym przekierowywaniem; adres i host są sprawdzane od nowa po każdym przekierowaniu."""
    if not plan.deadline:
        plan.deadline = time.monotonic() + plan.timeout
    plan.expired = False
    current = parse_url(url)
    redirects: list[tuple[int, str]] = []
    base_headers = dict(plan.headers)
    for hop in range(cfg.max_redirects + 1):
        ips = first_ips if (hop == 0 and first_ips) else resolve_host(current.host, current.port, cfg, _remaining(plan))
        resp = _single_request(current, ips, _chain_headers(cfg, base_headers, plan.conditional if hop == 0 else None), plan)
        resp.redirects = redirects
        if resp.status not in REDIRECT_STATUSES or not resp.headers.get("location"):
            resp.url = current.url
            return resp
        if not plan.follow:
            return resp
        if hop >= cfg.max_redirects:
            break
        nxt = parse_url(urllib.parse.urljoin(current.url, resp.headers["location"].strip()))
        redirects.append((resp.status, nxt.url))
        if (nxt.host, nxt.scheme) != (current.host, current.scheme):
            base_headers = {k: v for k, v in base_headers.items() if k not in ("referer", "range")}
        current = nxt
    raise WebError("loop", f"Przekroczono limit przekierowań ({cfg.max_redirects}).")


class FetchOptions(TypedDict, total=False):
    """Klasa opisuje opcje `fetch` (argumenty nazwane)."""

    method: str
    headers: Any
    cfg: FetchConfig | None
    cache_mode: str
    follow_redirects: bool
    timeout: float | None
    max_bytes: int | None
    retries: int | None
    on_progress: Callable[[int, int | None], None] | None
    on_retry: Callable[[int, int, str], None] | None


class CacheQuery(NamedTuple):
    """Klasa opisuje warunki użycia wpisu pamięci podręcznej: tryb `cache`, limit bajtów żądania i chwila odniesienia."""

    mode: str
    limit: int
    now: float


def _cached_entry(entry: tuple[dict[str, Any], bytes] | None, cfg: FetchConfig, query: CacheQuery,
                  conditional: dict[str, str]) -> tuple[tuple[dict[str, Any], bytes] | None, Response | None]:
    """(użyteczny wpis pamięci podręcznej, odpowiedź z pamięci podręcznej albo None); uzupełnia nagłówki warunkowego GET."""
    if not entry:
        return None, None
    meta, body = entry
    if meta.get("truncated") and int(meta.get("limit", 0)) < query.limit:
        return None, None
    age = query.now - float(meta.get("fetched_at", 0))
    if query.mode == "only" or (query.mode == "use" and age <= float(meta.get("ttl", cfg.cache_ttl_s))):
        return entry, _from_cache(meta, body, "hit")
    if cfg.revalidate:
        if meta.get("etag"):
            conditional["If-None-Match"] = meta["etag"]
        if meta.get("last_modified"):
            conditional["If-Modified-Since"] = meta["last_modified"]
    return entry, None


def _pause(plan: RequestPlan, seconds: float) -> None:
    """Przerwa między powtórzeniami, nie dłuższa niż pozostały łączny limit czasu."""
    time.sleep(max(0.0, min(seconds, plan.deadline - time.monotonic() if plan.deadline else seconds)))


def _request_with_retries(url: str, plan: RequestPlan, cfg: FetchConfig, first_ips: list[str], retries: int) -> Response:
    """Żądanie z powtórzeniami po błędach przejściowych i odpowiedziach z `RETRY_STATUSES` (odstęp rośnie wykładniczo).

    Wszystkie próby dzielą jeden łączny limit czasu żądania (`plan.deadline`)."""
    attempts = 1 + max(0, retries)
    resp: Response | None = None
    for attempt in range(attempts):
        try:
            resp = _request_chain(url, plan, cfg, first_ips if attempt == 0 else None)
        except WebError as error:
            if error.retryable and attempt + 1 < attempts:
                _notify(plan.on_retry, attempt + 2, attempts, "błędzie sieci")
                _pause(plan, min(2.0, 0.5 * (2 ** attempt)))
                continue
            raise
        if resp.status in RETRY_STATUSES and attempt + 1 < attempts:
            _notify(plan.on_retry, attempt + 2, attempts, str(resp.status))
            wait = resp.headers.get("retry-after", "")
            _pause(plan, min(5.0, float(wait)) if wait.isdigit() else min(2.0, 0.5 * (2 ** attempt)))
            continue
        break
    if resp is None:
        raise WebError("network", "Nie uzyskano odpowiedzi.")
    return resp


def _cache_ttl(resp: Response, default: int) -> int | None:
    """Czas ważności wpisu według `Cache-Control` odpowiedzi; None, gdy odpowiedź zabrania zapisu (`no-store`)."""
    control = _cache_control(resp.headers)
    if "no-store" in control:
        return None
    if "no-cache" in control:
        return 0
    return min(default, int(control["max-age"])) if control.get("max-age", "").isdigit() else default


def _store_response(store: DiskCache, key: str, resp: Response, cfg: FetchConfig, limit: int, now: float) -> None:
    ttl = _cache_ttl(resp, cfg.cache_ttl_s)
    if ttl is None:
        return
    store.put(key, {"fetched_at": now, "ttl": ttl, "status": resp.status, "reason": resp.reason, "url": resp.url,
                    "headers": {k: v for k, v in resp.headers.items() if k != "set-cookie"},
                    "raw_headers": [list(h) for h in resp.raw_headers if h[0].lower() != "set-cookie"],
                    "etag": resp.headers.get("etag", ""), "last_modified": resp.headers.get("last-modified", ""),
                    "truncated": resp.truncated, "limit": limit, "version": resp.version}, resp.body)


def _check_modes(method: str, cache_mode: str) -> tuple[str, str]:
    if method not in ("GET", "HEAD"):
        raise WebError("invalid_argument", "Metoda musi być GET albo HEAD.")
    if cache_mode not in ("use", "revalidate", "bypass", "only"):
        raise WebError("invalid_argument", "Pole cache przyjmuje wartości: use, revalidate, bypass, only.")
    return method, cache_mode


def _effective_limits(options: FetchOptions, cfg: FetchConfig) -> tuple[float, int]:
    """(limit czasu w sekundach, limit bajtów) z opcji żądania i konfiguracji; limit bajtów nie przekracza konfiguracji."""
    timeout_value, max_bytes_value = options.get("timeout"), options.get("max_bytes")
    timeout = float(timeout_value if timeout_value is not None else cfg.timeout_s)
    return timeout, max(1, min(int(max_bytes_value if max_bytes_value is not None else cfg.max_bytes), cfg.max_bytes))


def fetch(url: str, **options: Unpack[FetchOptions]) -> Response:
    """Pobiera adres z ochroną SSRF, pamięcią podręczną (TTL, warunkowy GET) i powtórzeniami."""
    cfg = options.get("cfg") or FetchConfig()
    method, cache_mode = _check_modes(options.get("method", "GET"), options.get("cache_mode", "use"))
    custom = sanitize_headers(options.get("headers"))
    timeout, limit = _effective_limits(options, cfg)
    deadline = time.monotonic() + timeout
    retries_value = options.get("retries")
    target = parse_url(url)
    first_ips = resolve_host(target.host, target.port, cfg, timeout)   # Polityka sieci dotyczy też trafień z pamięci podręcznej.
    store = _active_store(cfg, method, bool(custom), cache_mode)
    key = cache_key(method, target.url, cfg.allow_local)
    conditional: dict[str, str] = {}
    query = CacheQuery(cache_mode, limit, time.time())
    entry, hit = _cached_entry(store.get(key) if store else None, cfg, query, conditional)
    if hit:
        return hit
    if cache_mode == "only" and not entry:
        raise WebError("not_found", "Brak adresu w pamięci podręcznej.", 'Użyj cache="use" albo cache="bypass".')
    plan = RequestPlan(method, custom, options.get("follow_redirects", True), timeout, limit, conditional, deadline,
                       on_progress=options.get("on_progress"), on_retry=options.get("on_retry"))
    resp = _request_with_retries(url, plan, cfg, first_ips, int(cfg.retries if retries_value is None else retries_value))
    if resp.status == 304 and entry and store:
        meta = dict(entry[0], fetched_at=query.now)
        store.touch(key, meta)
        return _from_cache(meta, entry[1], "revalidated", resp.redirects)
    return _record_miss(resp, store, key, cfg, query)


def _active_store(cfg: FetchConfig, method: str, has_custom_headers: bool, cache_mode: str) -> DiskCache | None:
    """Zwraca pamięć podręczną dla tego żądania albo None (wyłączona, niedostępna, metoda inna niż GET, własne nagłówki, `cache=bypass`)."""
    if not cfg.cache_dir or cfg.cache_ttl_s <= 0:
        return None
    store = DiskCache(cfg.cache_dir, cfg.cache_max_bytes)
    return store if store.usable and method == "GET" and not has_custom_headers and cache_mode != "bypass" else None


def _record_miss(resp: Response, store: DiskCache | None, key: str, cfg: FetchConfig, query: CacheQuery) -> Response:
    """Oznacza odpowiedź jako `miss` (pamięć podręczna użyta) albo `bypass`; zapisuje ją, gdy to status 200."""
    resp.cache = "miss" if store else "bypass"
    if store and resp.status == 200:
        _store_response(store, key, resp, cfg, query.limit, query.now)
    return resp


def _from_cache(meta: dict[str, Any], body: bytes, state: str, redirects: list[tuple[int, str]] | None = None) -> Response:
    return Response(int(meta.get("status", 200)), meta.get("reason", ""), meta.get("url", ""), dict(meta.get("headers", {})),
                    [tuple(h) for h in meta.get("raw_headers", [])], body, bool(meta.get("truncated")), redirects or [], state, 0,
                    meta.get("version", "1.1"))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
