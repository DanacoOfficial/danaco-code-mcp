# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_configurability_corpus.py
# Responsibility:   Corpus of the configurability rules: at least five injected defects at the exact line and three correct sources not reported, per rule.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/configurability.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł konfigurowalności: host, port, domena, rozmiar, limit czasu i liczby, odczyt zmiennej środowiska poza modułem konfiguracji oraz nazwa zmiennej bez wzorca
DANACO_<PROJEKT>_<NAZWA>. Przypadek `bug` podaje plik, źródło i wiersz ustalenia; przypadek `ok` nie może dać ustalenia tej reguły."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401,E402
from danaco_git_test.techniques import configurability  # noqa: E402

SETTINGS = {"env_prefix": "DANACO_APP_"}

# Tabela ma kolumny: reguła, ścieżka, źródło i wiersz.
BUGS = [
    ("host", "src/app.py", 'import socket\nhost = "localhost"\n', 2),
    ("host", "src/app.ts", 'const a = 1;\nconst b = 2;\nconst host = "localhost:5432";\n', 3),
    ("host", "src/app.go", 'package app\n\nvar Host = "localhost"\n', 3),
    ("host", "src/app.rs", 'fn host() -> &\'static str {\n    "localhost"\n}\n', 2),
    ("host", "src/app.py", "def f():\n    return connect('localhost')\n", 2),
    ("port", "src/app.py", "import x\nport = 8080\n", 2),
    ("port", "src/app.ts", "export const cfg = {\n  port: 3000,\n};\n", 2),
    ("port", "src/app.go", "package app\n\nvar Port = 8080\n", 3),
    ("port", "src/app.rs", "fn main() {\n    let port = 9000;\n}\n", 2),
    ("port", "src/app.py", "def run(app):\n    app.run(port=5000)\n", 2),
    ("domain", "src/app.py", 'import x\nAPI = "api.danaco-group.pl"\n', 2),
    ("domain", "src/app.ts", 'const a = 1;\nconst mail = "mail.example.net";\n', 2),
    ("domain", "src/app.go", 'package app\n\nvar Domain = "shop.firma.com"\n', 3),
    ("domain", "src/app.rs", 'const D: &str = "cdn.firma.eu";\n', 1),
    ("domain", "src/app.py", "def f():\n    return 'panel.firma.io'\n", 2),
    ("size-literal", "src/app.py", "import x\nbuffer_size = 65536\n", 2),
    ("size-literal", "src/app.ts", "const a = 1;\nconst bufferSize = 8192;\n", 2),
    ("size-literal", "src/app.go", "package app\n\nvar BufferSize = 8192\n", 3),
    ("size-literal", "src/app.rs", "const BUFFER_SIZE: usize = 4096;\n", 1),
    ("size-literal", "src/app.py", "def f():\n    chunk_bytes = 4096\n    return chunk_bytes\n", 2),
    ("magic-number", "src/app.py", "import x\ntimeout = 30\n", 2),
    ("magic-number", "src/app.py", "import x\nretries = 5\n", 2),
    ("magic-number", "src/app.ts", "const a = 1;\nconst pollInterval = 5000;\n", 2),
    ("magic-number", "src/app.go", "package app\n\nvar Timeout = 30\n", 3),
    ("magic-number", "src/app.rs", "const MAX_RETRIES: u32 = 5;\n", 1),
    ("variable-read-outside-config", "src/app.py", 'import os\nvalue = os.environ.get("DANACO_APP_X", "a")\n', 2),
    ("variable-read-outside-config", "src/app.py", 'import os\nvalue = os.getenv("DANACO_APP_X")\n', 2),
    ("variable-read-outside-config", "src/app.ts", "const a = 1;\nconst v = process.env.DANACO_APP_X;\n", 2),
    ("variable-read-outside-config", "src/app.go", 'package app\n\nvar V = os.Getenv("DANACO_APP_X")\n', 3),
    ("variable-read-outside-config", "src/app.rs", 'fn v() {\n    let x = std::env::var("DANACO_APP_X");\n}\n', 2),
    ("variable-name", "src/config.py", 'import os\nvalue = os.environ["DATABASE_URL"]\n', 2),
    ("variable-name", "src/config.ts", "const a = 1;\nexport const v = process.env.API_KEY_VALUE;\n", 2),
    ("variable-name", "src/config.go", 'package app\n\nvar V = os.Getenv("APP_MODE")\n', 3),
    ("variable-name", "src/config.rs", 'fn v() {\n    let x = std::env::var("MODE_X");\n}\n', 2),
    ("variable-name", "src/config.py", 'import os\nvalue = os.getenv("DANACO_OTHER_X")\n', 2),
]
# Tabela ma kolumny: reguła, ścieżka i źródło.
OKS = [
    ("host", "src/config.py", 'host = "localhost"\n'),
    ("host", "tests/test_a.py", 'host = "localhost"\n'),
    ("host", "src/app.py", '# polaczenie z "localhost" w komentarzu\nx = 1\n'),
    ("port", "src/config.py", "port = 8080\n"),
    ("port", "src/app.py", "import os\nport = int(value)\n"),
    ("port", "tests/test_a.py", "port = 8080\n"),
    ("domain", "src/app.py", 'import x\nSITE = "www.danaco-group.pl"\n'),
    ("domain", "src/config.py", 'API = "api.danaco-group.pl"\n'),
    ("domain", "src/app.ts", 'import io from "socket.io";\nconst docs = "github.com";\n'),
    ("size-literal", "src/app.py", "buffer_size = 512\n"),
    ("size-literal", "src/app.py", "font_size = 12\n"),
    ("size-literal", "src/config.py", "buffer_size = 65536\n"),
    ("magic-number", "src/app.py", "timeout = 1\n"),
    ("magic-number", "src/config.py", "timeout = 30\n"),
    ("magic-number", "src/app.py", "timeout = settings.timeout\n"),
    ("variable-read-outside-config", "src/config.py", 'import os\nvalue = os.environ["DANACO_APP_X"]\n'),
    ("variable-read-outside-config", "src/app.py", 'import os\nvalue = os.environ.get("HOME")\n'),
    ("variable-read-outside-config", "tests/test_a.py", 'import os\nvalue = os.environ["DANACO_APP_X"]\n'),
    ("variable-name", "src/config.py", 'import os\nvalue = os.environ["DANACO_APP_PORT"]\n'),
    ("variable-name", "src/config.py", 'import os\nvalue = os.environ.get("HOME")\n'),
    ("variable-name", "src/config.py", 'import os\nvalue = os.environ["TMPDIR"]\n'),
]


def places(path, source, rule):
    """Funkcja zwraca wiersze ustaleń reguły dla jednego pliku."""
    found, _ = configurability.scan({path: source}, None, SETTINGS)
    return [item.line for item in found if item.rule == rule]


class Corpus(unittest.TestCase):
    def test_every_rule_has_at_least_five_bugs_and_three_correct_cases(self):
        for rule in {item[0] for item in BUGS}:
            self.assertGreaterEqual(sum(1 for item in BUGS if item[0] == rule), 5, rule)
            self.assertGreaterEqual(sum(1 for item in OKS if item[0] == rule), 3, rule)

    def test_fix_hint_names_the_remedy(self):
        found, _ = configurability.scan({"src/app.py": "port = 8080\n"}, None, SETTINGS)
        self.assertTrue(found and "zmiennej" in found[0].hint)


for _index, (_rule, _path, _source, _line) in enumerate(BUGS):
    setattr(Corpus, f"test_bug_{_rule.replace('-', '_')}_{_index}", (lambda r, p, s, n: lambda self: self.assertIn(n, places(p, s, r), f"{r}: brak ustalenia w {p}:{n}"))(_rule, _path, _source, _line))
for _index, (_rule, _path, _source) in enumerate(OKS):
    setattr(Corpus, f"test_ok_{_rule.replace('-', '_')}_{_index}", (lambda r, p, s: lambda self: self.assertEqual(places(p, s, r), [], f"{r}: fałszywe ustalenie w {p}"))(_rule, _path, _source))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
