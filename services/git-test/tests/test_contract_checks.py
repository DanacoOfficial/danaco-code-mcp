# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/tests/test_contract_checks.py
# Responsibility:   Corpus of the contract rules: at least five injected mismatches between OpenAPI and the implementation and three correct pairs, per rule.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/contracts/checks.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Korpus reguł kontraktów: `contracts.route-missing`, `contracts.route-undocumented`, `contracts.required-unhandled`, `contracts.version-mismatch`, `contracts.status-undeclared` i
`contracts.ref-unresolved`. Numery wierszy kontraktu wylicza test z treści JSON (indent 2), a przypadek `ok` nie może dać ustalenia tej reguły."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.dont_write_bytecode = True
import support  # noqa: F401
from danaco_git_test.techniques.contracts import checks  # noqa: E402

USER = {"User": {"type": "object", "required": ["email", "name"], "properties": {"email": {"type": "string"}, "name": {"type": "string"}}}}


def op(codes=("200",), body=None):
    """Funkcja zwraca operację OpenAPI z odpowiedziami o podanych kodach i opcjonalną treścią żądania wskazaną odwołaniem do schematu."""
    operation = {"responses": {code: {"description": "opis"} for code in codes}}
    if body:
        operation["requestBody"] = {"content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{body}"}}}}
    return operation


def spec(paths, version="1.0.0", schemas=None):
    """Funkcja zwraca kontrakt OpenAPI jako tekst JSON z wcięciem 2."""
    doc = {"openapi": "3.0.0", "info": {"title": "t", "version": version}, "paths": paths}
    if schemas:
        doc["components"] = {"schemas": schemas}
    return json.dumps(doc, indent=2) + "\n"


def line(text, needle, after=0):
    """Funkcja zwraca numer wiersza pierwszego wiersza zawierającego tekst, dodając przesunięcie."""
    return next(number for number, content in enumerate(text.splitlines(), 1) if needle in content) + after


def exact(text, needle):
    """Funkcja zwraca numer wiersza, którego treść po obcięciu jest równa tekstowi (element listy JSON)."""
    return next(number for number, content in enumerate(text.splitlines(), 1) if content.strip().rstrip(",") == needle)


GET_USERS = spec({"/users": {"get": op()}})
POST_USERS = spec({"/users": {"post": op(("201",), "User")}}, schemas=USER)
FASTAPI = '@app.get("/users")\ndef users():\n    return []\n'
EXPRESS = "app.get('/users', (req, res) => res.json([]));\n"
GO = 'func main() {\n\tr.Get("/users", users)\n}\n'
FLASK = '@app.route("/users", methods=["GET"])\ndef users():\n    return []\n'
CREATE = '@app.post("/users")\ndef create(body):\n    return body["email"], body["name"]\n'

# Tabela ma kolumny: nazwa, pliki, reguła, ścieżka i wiersz.
BUGS = [
    ("missing-fastapi", {"openapi.json": GET_USERS, "app.py": '@app.get("/items")\ndef items():\n    return []\n'}, "route-missing", "openapi.json", line(GET_USERS, '"/users"', 1)),
    ("missing-express", {"openapi.json": GET_USERS, "server.js": "app.get('/items', (req, res) => res.json([]));\n"}, "route-missing", "openapi.json", line(GET_USERS, '"/users"', 1)),
    ("missing-go", {"openapi.json": GET_USERS, "main.go": 'func main() {\n\tr.Get("/items", items)\n}\n'}, "route-missing", "openapi.json", line(GET_USERS, '"/users"', 1)),
    ("missing-flask-method", {"openapi.json": POST_USERS, "app.py": FLASK, "other.py": "email = name = 1\n"}, "route-missing", "openapi.json", line(POST_USERS, '"/users"', 1)),
    ("missing-method-mismatch", {"openapi.json": POST_USERS, "app.py": FASTAPI + "email = name = 1\n"}, "route-missing", "openapi.json", line(POST_USERS, '"/users"', 1)),
    ("undocumented-fastapi", {"openapi.json": GET_USERS, "app.py": FASTAPI + '\n@app.post("/admin")\ndef admin():\n    return 1\n'}, "route-undocumented", "app.py", 5),
    ("undocumented-express", {"openapi.json": GET_USERS, "server.js": EXPRESS + "app.delete('/admin/:id', (req, res) => res.end());\n"}, "route-undocumented", "server.js", 2),
    ("undocumented-go", {"openapi.json": GET_USERS, "main.go": GO.replace("}\n", '\tr.Post("/admin", admin)\n}\n')}, "route-undocumented", "main.go", 3),
    ("undocumented-flask", {"openapi.json": GET_USERS, "app.py": FLASK + '@app.route("/admin", methods=["POST"])\ndef admin():\n    return 1\n'}, "route-undocumented", "app.py", 4),
    ("undocumented-router", {"openapi.json": GET_USERS, "app.py": FASTAPI + '@router.delete("/users/{id}")\ndef remove(id):\n    return 1\n'}, "route-undocumented", "app.py", 4),
    ("required-python", {"openapi.json": POST_USERS, "app.py": '@app.post("/users")\ndef create(body):\n    return body["email"]\n'}, "required-unhandled", "openapi.json", exact(POST_USERS, '"name"')),
    ("required-typescript", {"openapi.json": POST_USERS, "server.js": "app.post('/users', (req, res) => res.json(req.body.email));\n"}, "required-unhandled", "openapi.json", exact(POST_USERS, '"name"')),
    ("required-go", {"openapi.json": POST_USERS, "main.go": 'func main() {\n\tr.Post("/users", create)\n}\nvar _ = "name"\n'.replace('"name"', '"mail"')}, "required-unhandled", "openapi.json", exact(POST_USERS, '"email"')),
    ("required-flask", {"openapi.json": POST_USERS, "app.py": '@app.route("/users", methods=["POST"])\ndef create():\n    return request.json["email"]\n'}, "required-unhandled", "openapi.json", exact(POST_USERS, '"name"')),
    ("required-both-missing", {"openapi.json": POST_USERS, "app.py": '@app.post("/users")\ndef create(body):\n    return body\n'}, "required-unhandled", "openapi.json", exact(POST_USERS, '"email"')),
    ("version-file", {"openapi.json": spec({"/users": {"get": op()}}, "1.0.0"), "VERSION": "2.0.0\n", "app.py": FASTAPI}, "version-mismatch", "openapi.json", line(GET_USERS, '"version"')),
    ("version-package", {"openapi.json": spec({"/users": {"get": op()}}, "1.0.0"), "package.json": '{"name": "x", "version": "1.2.0"}', "app.py": FASTAPI}, "version-mismatch", "openapi.json", line(GET_USERS, '"version"')),
    ("version-pyproject", {"openapi.json": spec({"/users": {"get": op()}}, "1.0.0"), "pyproject.toml": '[project]\nname = "x"\nversion = "1.0.1"\n', "app.py": FASTAPI}, "version-mismatch", "openapi.json", line(GET_USERS, '"version"')),
    ("version-short", {"openapi.json": spec({"/users": {"get": op()}}, "1.0"), "VERSION": "1.0.0\n", "app.py": FASTAPI}, "version-mismatch", "openapi.json", line(GET_USERS, '"version"')),
    ("version-older", {"openapi.json": spec({"/users": {"get": op()}}, "0.9.0"), "VERSION": "1.0.0\n", "app.py": FASTAPI}, "version-mismatch", "openapi.json", line(GET_USERS, '"version"')),
    ("status-python", {"openapi.json": GET_USERS, "app.py": FASTAPI + "def f():\n    raise HTTPException(status_code=409)\n"}, "status-undeclared", "app.py", 5),
    ("status-express", {"openapi.json": GET_USERS, "server.js": EXPRESS + "app.use((req, res) => res.status(404).end());\n"}, "status-undeclared", "server.js", 2),
    ("status-go-numeric", {"openapi.json": GET_USERS, "main.go": GO + "func f(w W) {\n\tw.WriteHeader(500)\n}\n"}, "status-undeclared", "main.go", 5),
    ("status-go-constant", {"openapi.json": GET_USERS, "main.go": GO + "func f(w W) {\n\thttp.Error(w, \"x\", http.StatusNotFound)\n}\n"}, "status-undeclared", "main.go", 5),
    ("status-python-decorator", {"openapi.json": GET_USERS, "app.py": '@app.get("/users", status_code=202)\ndef users():\n    return []\n'}, "status-undeclared", "app.py", 1),
    ("ref-local-missing", {"openapi.json": spec({"/users": {"post": op(("201",), "Missing")}}), "app.py": '@app.post("/users")\ndef c():\n    return 1\n'}, "ref-unresolved", "openapi.json", None),
    ("ref-file-missing", {"user.schema.json": '{\n  "type": "object",\n  "properties": {\n    "a": { "$ref": "./other.schema.json" }\n  }\n}\n'}, "ref-unresolved", "user.schema.json", 4),
    ("ref-pointer-missing", {"user.schema.json": '{\n  "definitions": {},\n  "properties": {\n    "a": { "$ref": "#/definitions/Nope" }\n  }\n}\n'}, "ref-unresolved", "user.schema.json", 4),
    ("ref-invalid-json", {"user.schema.json": '{\n  "type": \n}\n'}, "ref-unresolved", "user.schema.json", 1),
    ("ref-nested-directory", {"api/order.schema.json": '{\n  "properties": {\n    "u": { "$ref": "../common/user.schema.json" }\n  }\n}\n'}, "ref-unresolved", "api/order.schema.json", 3),
]
OKS = [
    ("missing-consistent", {"openapi.json": GET_USERS, "app.py": FASTAPI}, "route-missing"),
    ("missing-router-prefix", {"openapi.json": spec({"/v1/users": {"get": op()}}), "app.py": FASTAPI}, "route-missing"),
    ("missing-flask-methods", {"openapi.json": spec({"/users": {"get": op(), "post": op(("201",))}}), "app.py": '@app.route("/users", methods=["GET", "POST"])\ndef users():\n    return []\n'}, "route-missing"),
    ("undocumented-all-documented", {"openapi.json": GET_USERS, "app.py": FASTAPI, "server.js": EXPRESS}, "route-undocumented"),
    ("undocumented-parameter-styles", {"openapi.json": spec({"/users/{id}": {"get": op()}}), "server.js": "app.get('/users/:id', (req, res) => res.end());\n", "app.py": '@app.get("/users/{user_id}")\ndef f(user_id):\n    return 1\n'}, "route-undocumented"),
    ("undocumented-no-contract", {"app.py": FASTAPI}, "route-undocumented"),
    ("required-handled", {"openapi.json": POST_USERS, "app.py": CREATE}, "required-unhandled"),
    ("required-handled-elsewhere", {"openapi.json": POST_USERS, "app.py": '@app.post("/users")\ndef create(body):\n    return build(body)\n', "model.py": "class U:\n    email: str\n    name: str\n"}, "required-unhandled"),
    ("required-none", {"openapi.json": spec({"/users": {"post": op(("201",))}}), "app.py": '@app.post("/users")\ndef create():\n    return 1\n'}, "required-unhandled"),
    ("version-equal", {"openapi.json": GET_USERS, "VERSION": "1.0.0\n", "app.py": FASTAPI}, "version-mismatch"),
    ("version-no-project-version", {"openapi.json": GET_USERS, "app.py": FASTAPI}, "version-mismatch"),
    ("version-package-equal", {"openapi.json": GET_USERS, "package.json": '{"version": "1.0.0"}', "app.py": FASTAPI}, "version-mismatch"),
    ("status-declared", {"openapi.json": spec({"/users": {"get": op(("200", "404"))}}), "server.js": EXPRESS + "app.use((req, res) => res.status(404).end());\n"}, "status-undeclared"),
    ("status-default-declared", {"openapi.json": spec({"/users": {"get": op(("200", "default"))}}), "app.py": FASTAPI + "def f():\n    raise HTTPException(status_code=409)\n"}, "status-undeclared"),
    ("status-in-tests-ignored", {"openapi.json": GET_USERS, "app.py": FASTAPI, "test_app.py": "def test():\n    assert r.status_code == 409\n    raise HTTPException(status_code=409)\n"}, "status-undeclared"),
    ("ref-resolved", {"openapi.json": POST_USERS, "app.py": CREATE}, "ref-unresolved"),
    ("ref-relative-file-exists", {"order.schema.json": '{\n  "properties": {\n    "u": { "$ref": "./user.schema.json" }\n  }\n}\n', "user.schema.json": '{\n  "type": "object"\n}\n'}, "ref-unresolved"),
    ("ref-remote-url", {"user.schema.json": '{\n  "properties": {\n    "a": { "$ref": "https://json-schema.org/draft/2020-12/schema" }\n  }\n}\n'}, "ref-unresolved"),
]


def places(files, rule):
    """Funkcja zwraca pary (plik, wiersz) ustaleń reguły dla plików w pamięci."""
    return [(item.path, item.line) for item in checks.analyze_files(files, {}) if item.rule == f"contracts.{rule}"]


class Corpus(unittest.TestCase):
    def test_every_rule_has_five_bugs_and_three_correct_cases(self):
        for rule in {item[2] for item in BUGS}:
            self.assertGreaterEqual(sum(1 for item in BUGS if item[2] == rule), 5, rule)
            self.assertGreaterEqual(sum(1 for item in OKS if item[2] == rule), 3, rule)

    def test_status_rule_can_be_disabled_by_setting(self):
        files = {"openapi.json": GET_USERS, "app.py": FASTAPI + "def f():\n    raise HTTPException(status_code=409)\n"}
        self.assertEqual([item for item in checks.analyze_files(files, {"check_status": False}) if item.rule == "contracts.status-undeclared"], [])

    def test_path_normalization(self):
        self.assertEqual(checks.normalize("/users/{id}/"), "/users/{}")
        self.assertEqual(checks.normalize("/users/:id"), "/users/{}")
        self.assertEqual(checks.normalize("/users/<int:id>"), "/users/{}")


for _name, _files, _rule, _path, _line in BUGS:
    def _bug(files, rule, path, number):
        def test(self):
            result = places(files, rule)
            if number is None:
                self.assertTrue(any(item[0] == path for item in result), f"brak {rule} w {path}: {result}")
            else:
                self.assertIn((path, number), result, f"brak {rule} w {path}:{number}: {result}")
        return test
    setattr(Corpus, f"test_bug_{_name.replace('-', '_')}", _bug(_files, _rule, _path, _line))
for _name, _files, _rule in OKS:
    setattr(Corpus, f"test_ok_{_name.replace('-', '_')}", (lambda files, rule: lambda self: self.assertEqual(places(files, rule), []))(_files, _rule))


if __name__ == "__main__":
    unittest.main()

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
