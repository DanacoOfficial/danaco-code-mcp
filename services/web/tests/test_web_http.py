# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/web/tests/test_web_http.py
# Responsibility:   Testy modułu web_http.
# Dependencies:     none
# Author:           Danaco Official
# Version:          1.0.0, 2026-12-05
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy modułu web_http: ochrona SSRF, połączenie z zatwierdzonym adresem IP, przekierowania, pamięć podręczna, dekompresja,
TLS. Testy nie wymagają rdzenia MCP ani dostępu do sieci."""
from __future__ import annotations

import http.server
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import web_fixtures as fixtures
from danaco_web import http as web_http

Handler = fixtures.Handler


class BlockedAddressTests(unittest.TestCase):
    def test_blocked_ranges(self):
        # B104 jest tu fałszywym alarmem: "0.0.0.0" to adres sprawdzany jako zablokowany, żadne gniazdo nie jest wiązane.
        blocked = ["127.0.0.1", "10.1.2.3", "172.16.0.1", "192.168.1.1", "169.254.169.254", "169.254.1.1", "100.64.0.1",
                   "100.100.100.200", "0.0.0.0", "224.0.0.1",  # nosec B104 "240.0.0.1", "::1", "fe80::1", "fc00::1", "fd00:ec2::254",
                   "::ffff:127.0.0.1", "::ffff:169.254.169.254", "64:ff9b::7f00:1", "2002:7f00:1::", "::", "192.0.2.1"]
        for address in blocked:
            with self.subTest(address=address):
                self.assertTrue(web_http.blocked_reason(address), address)

    def test_public_addresses_pass(self):
        for address in ("93.184.216.34", "8.8.8.8", "2606:4700:4700::1111", "::ffff:8.8.8.8"):
            with self.subTest(address=address):
                self.assertEqual(web_http.blocked_reason(address), "")

    def test_numeric_host_forms_are_resolved_and_blocked(self):
        cfg = web_http.FetchConfig()
        for host in ("2130706433", "0x7f.1", "127.1", "0177.0.0.1", "[::1]", "localhost", "foo.localhost", "metadata.google.internal"):
            with self.subTest(host=host):
                with self.assertRaises(web_http.WebError) as caught:
                    web_http.fetch(f"http://{host}/", cfg=cfg)
                self.assertEqual(caught.exception.code, "ssrf_blocked")

    def test_public_name_resolving_to_private_address_is_blocked(self):
        with mock.patch.object(web_http, "_getaddrinfo", return_value=["93.184.216.34", "10.0.0.5"]), \
                self.assertRaises(web_http.WebError) as caught:
            web_http.resolve_host("mixed.test", 80, web_http.FetchConfig())
        self.assertEqual(caught.exception.code, "ssrf_blocked")

    def test_local_allowed_lifts_address_check(self):
        cfg = web_http.FetchConfig(allow_local=True)
        self.assertEqual(web_http.resolve_host("127.0.0.1", 80, cfg), ["127.0.0.1"])
        self.assertEqual(web_http.resolve_host("169.254.169.254", 80, cfg), ["169.254.169.254"])

    def test_denied_hosts_apply_even_when_local_allowed(self):
        cfg = web_http.FetchConfig(allow_local=True, hosts_denied=web_http.parse_denied("blocked.test, .evil.example, 192.168.0.0/16"))
        with mock.patch.object(web_http, "_getaddrinfo", return_value=["93.184.216.34"]):
            for host in ("blocked.test", "a.blocked.test", "x.evil.example"):
                with self.subTest(host=host), self.assertRaises(web_http.WebError) as caught:
                    web_http.resolve_host(host, 80, cfg)
                self.assertEqual(caught.exception.code, "ssrf_blocked")
        with self.assertRaises(web_http.WebError):
            web_http.resolve_host("192.168.4.4", 80, cfg)

    def test_config_has_no_bypass_of_address_check(self):
        self.assertNotIn("trusted", {field.name for field in web_http.dataclasses.fields(web_http.FetchConfig)})


class UrlTests(unittest.TestCase):
    def test_invalid_urls(self):
        for url in ("", "ftp://example.org/", "file:///etc/passwd", "http://", "http://user:pw@example.org/", "http://exa mple.org:99999/",
                    "http://example.org/\r\nX: y", "javascript:alert(1)", "http://example.org:abc/"):
            with self.subTest(url=url), self.assertRaises(web_http.WebError) as caught:
                web_http.parse_url(url)
            self.assertEqual(caught.exception.code, "invalid_argument")

    def test_normalization(self):
        target = web_http.parse_url("HTTPS://Example.ORG:443/a b/ę?q=zażółć#frag")
        self.assertEqual((target.scheme, target.host, target.port), ("https", "example.org", 443))
        self.assertNotIn("#", target.url)
        self.assertIn("%20", target.path_query)
        self.assertEqual(web_http.parse_url("http://[2001:db8::1]:8080/x").host, "2001:db8::1")
        idna_host = web_http.parse_url("http://zażółć.pl/").host
        self.assertTrue(idna_host.startswith("xn--") and idna_host.endswith(".pl"), idna_host)


class PinnedConnectionTests(fixtures.ServerCase):
    def fake_resolver(self, mapping):
        calls = []

        def resolver(host, port, timeout):
            calls.append(host)
            return list(mapping[host])

        return resolver, calls

    def patch_connect(self, recorded):
        original = socket.create_connection
        port = self.server.server_address[1]

        def connect(ips, target_port, timeout):
            recorded.append((list(ips), target_port))
            return original(("127.0.0.1", port), timeout=timeout)

        return mock.patch.object(web_http, "_connect_any", connect)

    def test_connection_uses_validated_address_and_original_host_header(self):
        resolver, calls = self.fake_resolver({"public.test": ["93.184.216.34"]})
        recorded: list = []
        cfg = web_http.FetchConfig(cache_ttl_s=0, retries=0)
        with mock.patch.object(web_http, "_getaddrinfo", resolver), self.patch_connect(recorded):
            resp = web_http.fetch("http://public.test:8080/headers", cfg=cfg)
        self.assertEqual(recorded, [(["93.184.216.34"], 8080)])
        self.assertEqual(json.loads(resp.body)["host"], "public.test:8080")
        self.assertEqual(calls, ["public.test"], "nazwa rozwiązana raz, bez ponownego rozwiązania")

    def test_redirect_target_is_checked_again(self):
        resolver, calls = self.fake_resolver({"public.test": ["93.184.216.34"], "internal.test": ["10.0.0.5"]})
        recorded: list = []
        cfg = web_http.FetchConfig(cache_ttl_s=0, retries=0)
        with mock.patch.object(web_http, "_getaddrinfo", resolver), self.patch_connect(recorded), \
                self.assertRaises(web_http.WebError) as caught:
            web_http.fetch("http://public.test/to-internal", cfg=cfg)
        self.assertEqual(caught.exception.code, "ssrf_blocked")
        self.assertEqual(calls, ["public.test", "internal.test"])
        self.assertEqual(len(recorded), 1, "połączenie tylko z pierwszym hostem")

    def test_redirect_to_metadata_address_is_blocked(self):
        resolver, _ = self.fake_resolver({"public.test": ["93.184.216.34"]})
        with mock.patch.object(web_http, "_getaddrinfo", resolver), self.patch_connect([]), \
                self.assertRaises(web_http.WebError) as caught:
            web_http.fetch("http://public.test/to-metadata", cfg=web_http.FetchConfig(cache_ttl_s=0, retries=0))
        self.assertEqual(caught.exception.code, "ssrf_blocked")

    def test_cache_hit_still_applies_host_policy(self):
        resolver, _ = self.fake_resolver({"public.test": ["93.184.216.34"]})
        cfg = web_http.FetchConfig(cache_dir=os.path.join(self.tmp.name, "cache"), retries=0)
        with mock.patch.object(web_http, "_getaddrinfo", resolver), self.patch_connect([]):
            web_http.fetch("http://public.test/article", cfg=cfg)
            cfg.hosts_denied = ("public.test",)
            with self.assertRaises(web_http.WebError) as caught:
                web_http.fetch("http://public.test/article", cfg=cfg)
        self.assertEqual(caught.exception.code, "ssrf_blocked")


class FetchTests(fixtures.ServerCase):
    def test_blocked_loopback_without_local_flag(self):
        with self.assertRaises(web_http.WebError) as caught:
            self.get("/article", cfg=web_http.FetchConfig())
        self.assertEqual(caught.exception.code, "ssrf_blocked")
        self.assertEqual(Handler.hits, [])

    def test_redirect_followed_and_recorded(self):
        resp = self.get("/redirect")
        self.assertEqual(resp.status, 200)
        self.assertTrue(resp.url.endswith("/article"))
        self.assertEqual(resp.redirects[0][0], 302)

    def test_redirect_not_followed(self):
        resp = self.get("/redirect", follow_redirects=False)
        self.assertEqual((resp.status, resp.headers["location"]), (302, "/article"))

    def test_redirect_limit(self):
        with self.assertRaises(web_http.WebError) as caught:
            self.get("/loop")
        self.assertEqual(caught.exception.code, "loop")
        self.assertEqual(len(Handler.hits), self.cfg.max_redirects + 1)

    def test_gzip_and_deflate_bomb_limit(self):
        resp = self.get("/gzip")
        self.assertEqual(resp.body.decode(), "zażółć gęślą jaźń" * 3)
        bomb = self.get("/bomb", max_bytes=10000)
        self.assertEqual((len(bomb.body), bomb.truncated), (10000, True))

    def test_timeout(self):
        with self.assertRaises(web_http.WebError) as caught:
            self.get("/slow", timeout=0.5)
        self.assertEqual(caught.exception.code, "network")

    def test_connection_refused_is_reported_as_network_error(self):
        free = socket.socket()
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        with self.assertRaises(web_http.WebError) as caught:
            web_http.fetch(f"http://127.0.0.1:{port}/", cfg=self.cfg)
        self.assertEqual(caught.exception.code, "network")

    def test_unresolvable_host_is_a_network_error(self):
        with self.assertRaises(web_http.WebError) as caught:
            web_http.fetch("http://no-such-host.invalid/", cfg=self.cfg)
        self.assertEqual(caught.exception.code, "network")

    def test_retry_after_server_error(self):
        resp = self.get("/flaky", retries=1)
        self.assertEqual(resp.status, 200)
        self.assertEqual(sum(1 for hit in Handler.hits if hit[1] == "/flaky"), 2)

    def test_request_headers(self):
        resp = self.get("/headers", headers={"Accept-Language": "pl", "Referer": "https://example.org/"})
        sent = json.loads(resp.body)
        self.assertEqual((sent["accept-language"], sent["user-agent"]), ("pl", web_http.DEFAULT_USER_AGENT))
        self.assertIn("gzip", sent["accept-encoding"])
        for name in ("Authorization", "Cookie", "X-Api-Token", "Host"):
            with self.subTest(header=name), self.assertRaises(web_http.WebError) as caught:
                self.get("/headers", headers={name: "x"})
            self.assertEqual(caught.exception.code, "invalid_argument")
        with self.assertRaises(web_http.WebError):
            self.get("/headers", headers={"Accept": "a\r\nX-Injected: 1"})

    def test_method_head_has_no_body(self):
        resp = self.get("/article", method="HEAD")
        self.assertEqual((resp.status, resp.body), (200, b""))
        self.assertEqual(Handler.hits[-1][0], "HEAD")

    def test_invalid_method_and_cache_mode(self):
        with self.assertRaises(web_http.WebError):
            self.get("/article", method="POST")
        with self.assertRaises(web_http.WebError):
            self.get("/article", cache_mode="always")


class CacheTests(fixtures.ServerCase):
    def test_second_fetch_comes_from_cache(self):
        first = self.get("/etag")
        second = self.get("/etag")
        self.assertEqual((first.cache, second.cache), ("miss", "hit"))
        self.assertEqual(second.body, first.body)
        self.assertEqual(len(Handler.hits), 1)

    def test_expired_entry_is_revalidated_with_conditional_get(self):
        self.get("/etag")
        with mock.patch.object(web_http.time, "time", return_value=time.time() + self.cfg.cache_ttl_s + 100):
            resp = self.get("/etag")
        self.assertEqual(resp.cache, "revalidated")
        self.assertEqual(Handler.hits[-1][2].get("if-none-match"), '"v1"')
        self.assertIn(b"ETag", resp.body)

    def test_revalidate_mode_sends_conditional_get_every_time(self):
        self.get("/etag")
        resp = self.get("/etag", cache_mode="revalidate")
        self.assertEqual(resp.cache, "revalidated")
        self.assertEqual(len(Handler.hits), 2)

    def test_bypass_and_only_modes(self):
        self.get("/etag")
        self.assertEqual(self.get("/etag", cache_mode="bypass").cache, "bypass")
        self.assertEqual(len(Handler.hits), 2)
        with self.assertRaises(web_http.WebError) as caught:
            self.get("/article", cache_mode="only")
        self.assertEqual(caught.exception.code, "not_found")
        self.assertEqual(self.get("/etag", cache_mode="only").cache, "hit")

    def test_no_store_and_custom_headers_are_not_cached(self):
        self.get("/nostore")
        self.get("/nostore")
        self.assertEqual(len(Handler.hits), 2)
        self.get("/article", headers={"Accept-Language": "pl"})
        self.get("/article", headers={"Accept-Language": "pl"})
        self.assertEqual(len(Handler.hits), 4)

    def test_truncated_entry_is_not_reused_for_larger_limit(self):
        self.get("/article", max_bytes=200)
        resp = self.get("/article", max_bytes=100000)
        self.assertEqual(resp.cache, "miss")
        self.assertFalse(resp.truncated)

    def test_cache_ttl_zero_disables_cache(self):
        cfg = web_http.FetchConfig(allow_local=True, cache_dir=self.cfg.cache_dir, cache_ttl_s=0, retries=0)
        self.get("/etag", cfg=cfg)
        self.get("/etag", cfg=cfg)
        self.assertEqual(len(Handler.hits), 2)

    def test_cache_files_are_private(self):
        self.get("/etag")
        directory = Path(self.cfg.cache_dir)
        self.assertEqual(directory.stat().st_mode & 0o777, 0o700)
        for item in directory.iterdir():
            self.assertEqual(item.stat().st_mode & 0o777, 0o600, item.name)

    def test_existing_open_directory_is_restricted(self):
        directory = Path(self.cfg.cache_dir)
        directory.mkdir(mode=0o755)
        directory.chmod(0o755)
        self.get("/etag")
        self.assertEqual(directory.stat().st_mode & 0o777, 0o700)

    def test_failed_write_leaves_no_temporary_file(self):
        with mock.patch.object(web_http.os, "replace", side_effect=OSError("brak miejsca")):
            self.get("/etag")
        self.assertEqual(list(Path(self.cfg.cache_dir).glob("*.tmp")), [])

    def test_cookies_are_not_stored(self):
        self.get("/cookie")
        stored = b"".join(item.read_bytes() for item in Path(self.cfg.cache_dir).glob("*.json"))
        self.assertTrue(stored)
        self.assertNotIn(b"abcdef123456", stored)

    def test_cache_is_pruned_to_size_limit(self):
        cfg = web_http.FetchConfig(allow_local=True, cache_dir=self.cfg.cache_dir, cache_max_bytes=1500, retries=0)
        for path in ("/article", "/nomain", "/etag", "/json"):
            self.get(path, cfg=cfg)
        size = sum(item.stat().st_size for item in Path(cfg.cache_dir).iterdir())
        self.assertLessEqual(size, 1500)

    def test_corrupt_entry_is_ignored(self):
        self.get("/etag")
        for item in Path(self.cfg.cache_dir).glob("*.bin"):
            item.write_bytes(b"x")
        self.assertEqual(self.get("/etag").cache, "miss")


class DripServer:
    """Klasa uruchamia serwer TCP, który wysyła odpowiedź po jednym bajcie w odstępach: osobno nagłówki i treść (powolne źródło)."""

    def __init__(self, header_delay: float = 0.0, body_delay: float = 0.3, body_length: int = 1000) -> None:
        self.header_delay, self.body_delay, self.body_length = header_delay, body_delay, body_length
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(4)
        self.port = self.listener.getsockname()[1]
        self.stop = threading.Event()
        threading.Thread(target=self.accept_loop, daemon=True).start()

    def accept_loop(self) -> None:
        while not self.stop.is_set():
            try:
                client, _ = self.listener.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(client,), daemon=True).start()

    def drip(self, client: socket.socket, data: bytes, delay: float) -> None:
        for index in range(len(data)):
            if self.stop.is_set():
                return
            client.sendall(data[index:index + 1])
            time.sleep(delay)

    def serve(self, client: socket.socket) -> None:
        try:
            client.recv(4096)
            head = f"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\nContent-Length: {self.body_length}\r\nConnection: close\r\n\r\n".encode()
            if self.header_delay:
                self.drip(client, head, self.header_delay)
            else:
                client.sendall(head)
            self.drip(client, b"x" * self.body_length, self.body_delay)
        except OSError:
            return
        finally:
            client.close()

    def close(self) -> None:
        self.stop.set()
        self.listener.close()


class TotalTimeoutTests(unittest.TestCase):
    """Limit czasu `timeout` obejmuje łącznie połączenie, nagłówki i treść, także gdy źródło wysyła dane po jednym bajcie."""

    def fetch_slowly(self, server: DripServer, timeout: float, retries: int = 0) -> tuple[float, web_http.WebError]:
        cfg = web_http.FetchConfig(allow_local=True, cache_ttl_s=0, retries=retries, timeout_s=30)
        started = time.monotonic()
        with self.assertRaises(web_http.WebError) as caught:
            web_http.fetch(f"http://127.0.0.1:{server.port}/", cfg=cfg, timeout=timeout)
        return time.monotonic() - started, caught.exception

    def test_slow_body_stops_at_the_total_limit(self):
        server = DripServer(body_delay=0.3)
        self.addCleanup(server.close)
        elapsed, error = self.fetch_slowly(server, 1.5)
        self.assertEqual(error.code, "network")
        self.assertIn("czas", error.message)
        self.assertLess(elapsed, 3.5)

    def test_slow_headers_stop_at_the_total_limit(self):
        server = DripServer(header_delay=0.2)
        self.addCleanup(server.close)
        elapsed, error = self.fetch_slowly(server, 1.5)
        self.assertEqual(error.code, "network")
        self.assertLess(elapsed, 3.5)

    def test_retries_share_one_total_limit(self):
        server = DripServer(body_delay=0.3)
        self.addCleanup(server.close)
        elapsed, _ = self.fetch_slowly(server, 1.5, retries=3)
        self.assertLess(elapsed, 3.5)

    def test_fast_response_within_the_limit_is_complete(self):
        server = DripServer(body_delay=0.0, body_length=2000)
        self.addCleanup(server.close)
        cfg = web_http.FetchConfig(allow_local=True, cache_ttl_s=0, retries=0, timeout_s=5)
        resp = web_http.fetch(f"http://127.0.0.1:{server.port}/", cfg=cfg)
        self.assertEqual(len(resp.body), 2000)


@unittest.skipUnless(shutil.which("openssl"), "brak programu openssl")
class TlsTests(unittest.TestCase):
    """Połączenie TLS z zatwierdzonym adresem IP: SNI i weryfikacja certyfikatu dotyczą nazwy hosta."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cert, key = os.path.join(cls.tmp.name, "cert.pem"), os.path.join(cls.tmp.name, "key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-keyout", key, "-out", cert, "-days", "1", "-nodes",
                        "-subj", "/CN=tls.test", "-addext", "subjectAltName=DNS:tls.test"], check=True, capture_output=True)
        cls.cert = cert
        cls.sni: list = []
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        context.sni_callback = lambda sock, name, ctx: cls.sni.append(name)
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.socket = context.wrap_socket(cls.server.socket, server_side=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def fetch(self, host):
        recorded: list = []
        original = socket.create_connection

        def connect(ips, port, timeout):
            recorded.append(list(ips))
            return original(("127.0.0.1", self.port), timeout=timeout)

        trusted = ssl.create_default_context(cafile=self.cert)
        cfg = web_http.FetchConfig(cache_ttl_s=0, retries=0, timeout_s=5)
        with mock.patch.object(web_http, "_getaddrinfo", return_value=["93.184.216.34"]), \
                mock.patch.object(web_http, "_connect_any", connect), mock.patch.object(web_http, "_SSL_CONTEXT", trusted):
            return web_http.fetch(f"https://{host}:{self.port}/headers", cfg=cfg), recorded

    def test_certificate_is_verified_against_host_name(self):
        resp, recorded = self.fetch("tls.test")
        self.assertEqual(resp.status, 200)
        self.assertEqual(recorded, [["93.184.216.34"]])
        self.assertEqual(self.sni[-1], "tls.test")
        self.assertEqual(json.loads(resp.body)["host"], f"tls.test:{self.port}")

    def test_certificate_for_other_name_is_rejected(self):
        with self.assertRaises(web_http.WebError) as caught:
            self.fetch("other.test")
        self.assertIn("TLS", caught.exception.message)
        self.assertEqual(caught.exception.code, "network")


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
