#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/python_performance.py
# Responsibility:   Own performance rules of the Python suite: queries in loops, regular expressions compiled in loops, strings joined in loops and collections growing without a bound.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/python_rules.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły wydajności zestawu Pythona oparte na drzewie składni: `python.query-in-loop` (zapytanie do bazy w pętli, czyli N+1), `python.regex-in-loop` (`re.compile`
w pętli), `python.string-concat-in-loop` (napis składany operatorem `+=` w pętli) i `python.unbounded-growth` (kolekcja rosnąca w pętli `while True` bez opróżniania
i bez limitu). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import ast

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages.python_rules import dotted, own_nodes, scopes

ECOSYSTEM = "python"
TECHNIQUE = "python-performance"
LOOPS = (ast.For, ast.AsyncFor, ast.While)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
QUERY_METHODS = {"execute", "fetchone", "fetchall", "query", "get_or_create"}
QUERY_RECEIVERS = ("cur", "conn", "db", "session")
OBJECT_QUERY_METHODS = {"get", "filter", "first", "count", "exists"}
GROWTH_METHODS = {"append", "add", "extend", "insert"}
SHRINK_METHODS = {"pop", "popleft", "clear", "remove", "discard", "popitem"}
CONTAINER_CALLS = {"list", "dict", "set", "defaultdict"}


def repeated_nodes(scope: ast.AST) -> list[ast.AST]:
    """Funkcja zwraca węzły wykonywane wielokrotnie w zakresie: ciała pętli, warunek `while` i elementy składane (bez pierwszego iterowanego wyrażenia i bez funkcji zagnieżdżonych)."""
    seen: dict[int, ast.AST] = {}
    for node in own_nodes(scope):
        roots: list[ast.AST] = []
        if isinstance(node, (ast.For, ast.AsyncFor)):
            roots = [*node.body, *node.orelse]
        elif isinstance(node, ast.While):
            roots = [node.test, *node.body, *node.orelse]
        elif isinstance(node, COMPREHENSIONS):
            roots = [node.elt] if not isinstance(node, ast.DictComp) else [node.key, node.value]
            roots += [condition for generator in node.generators for condition in generator.ifs] + [generator.iter for generator in node.generators[1:]]
        for root in roots:
            for child in ast.walk(root):
                seen[id(child)] = child
    return list(seen.values())


def is_query(call: ast.Call) -> bool:
    """Funkcja zwraca prawdę, gdy wywołanie jest zapytaniem do bazy: metoda kursora, połączenia albo sesji albo zapytanie ORM przez `objects`."""
    if not isinstance(call.func, ast.Attribute):
        return False
    receiver = dotted(call.func.value).lower()
    if call.func.attr in QUERY_METHODS and any(word in receiver.split(".")[-1] for word in QUERY_RECEIVERS):
        return True
    return call.func.attr in OBJECT_QUERY_METHODS and "objects" in dotted(call.func.value).split(".")


def query_in_loop(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca zapytania do bazy wykonywane w pętli: każdy obrót to osobna wymiana z bazą, więc czas rośnie z liczbą elementów."""
    found = []
    for scope in scopes(tree):
        for node in repeated_nodes(scope):
            if isinstance(node, ast.Call) and is_query(node):
                found.append(Finding("python.query-in-loop", path, node.lineno, node.col_offset + 1, f"zapytanie `{dotted(node.func)}(...)` jest wykonywane w pętli: każdy obrót to osobna wymiana z bazą (wzorzec N+1).",
                                     "Pobierz dane jednym zapytaniem przed pętlą (`IN`, złączenie, `select_related`) albo użyj `executemany`.", TECHNIQUE, ECOSYSTEM))
    return found


def regex_in_loop(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca wywołania `re.compile` ze stałym wzorcem (literałem) w pętli wewnątrz funkcji: wzorzec jest przetwarzany w każdym obrocie, choć nie zależy od obrotu. Pętle poziomu modułu (tablice budowane raz przy imporcie) są pomijane."""
    found = []
    for scope in (item for item in scopes(tree) if not isinstance(item, ast.Module)):
        for node in repeated_nodes(scope):
            if isinstance(node, ast.Call) and dotted(node.func) == "re.compile" and node.args and isinstance(node.args[0], ast.Constant):
                found.append(Finding("python.regex-in-loop", path, node.lineno, node.col_offset + 1, "wyrażenie regularne o stałym wzorcu jest kompilowane w pętli: ten sam wzorzec jest przetwarzany w każdym obrocie.",
                                     "Skompiluj wzorzec raz, na poziomie modułu albo przed pętlą, i używaj skompilowanego obiektu.", TECHNIQUE, ECOSYSTEM))
    return found


def text_names(nodes: list[ast.AST]) -> set[str]:
    """Funkcja zwraca nazwy zmiennych, którym przypisano napis: literał, f-string albo wywołanie `str(...)`."""
    names = set()
    for node in nodes:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            text = isinstance(value, ast.JoinedStr) or (isinstance(value, ast.Constant) and isinstance(value.value, str)) or (isinstance(value, ast.Call) and dotted(value.func) == "str")
            names |= {target.id for target in targets if text and isinstance(target, ast.Name)}
    return names


def string_concat_in_loop(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca składanie napisu operatorem `+=` w pętli: każdy obrót kopiuje cały dotychczasowy napis, więc koszt rośnie kwadratowo."""
    found = []
    for scope in scopes(tree):
        names = text_names(own_nodes(scope))
        for node in repeated_nodes(scope):
            if isinstance(node, ast.AugAssign) and isinstance(node.op, ast.Add) and isinstance(node.target, ast.Name) and node.target.id in names:
                found.append(Finding("python.string-concat-in-loop", path, node.lineno, node.col_offset + 1, f"napis `{node.target.id}` jest składany operatorem `+=` w pętli: każdy obrót kopiuje cały dotychczasowy napis.",
                                     "Zbieraj części na liście i połącz je raz przez `''.join(...)` albo użyj `io.StringIO`.", TECHNIQUE, ECOSYSTEM))
    return found


def collection_names(nodes: list[ast.AST]) -> set[str]:
    """Funkcja zwraca nazwy zmiennych przypisanych do pustej kolekcji bez limitu: lista, słownik, zbiór albo ich konstruktory (nie `deque`)."""
    names = set()
    for node in nodes:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            value = node.value
            if isinstance(value, (ast.List, ast.Dict, ast.Set)) or (isinstance(value, ast.Call) and dotted(value.func).split(".")[-1] in CONTAINER_CALLS):
                names.add(node.targets[0].id)
    return names


def forever(loop: ast.AST) -> bool:
    """Funkcja zwraca prawdę dla pętli `while True` albo `while 1` bez wyjścia (`break`, `return`, `raise`), czyli pętli, która nigdy się nie kończy."""
    if not (isinstance(loop, ast.While) and isinstance(loop.test, ast.Constant) and bool(loop.test.value)):
        return False
    return not any(isinstance(child, (ast.Break, ast.Return, ast.Raise)) for statement in loop.body for child in ast.walk(statement))


def limits(node: ast.AST, name: str) -> bool:
    """Funkcja zwraca prawdę, gdy węzeł ogranicza kolekcję: usuwa jej elementy, kasuje ją instrukcją `del`, przypisuje ją od nowa albo sprawdza jej długość."""
    if isinstance(node, ast.Call):
        shrinks = isinstance(node.func, ast.Attribute) and node.func.attr in SHRINK_METHODS and dotted(node.func.value) == name
        measures = dotted(node.func) == "len" and bool(node.args) and dotted(node.args[0]) == name
        return shrinks or measures
    if isinstance(node, ast.Delete):
        return any(dotted(target.value if isinstance(target, ast.Subscript) else target) == name for target in node.targets)
    return isinstance(node, ast.Assign) and any(dotted(target) == name for target in node.targets)


def bounded(name: str, nodes: list[ast.AST]) -> bool:
    """Funkcja zwraca prawdę, gdy którykolwiek węzeł pętli ogranicza kolekcję."""
    return any(limits(node, name) for node in nodes)


def unbounded_growth(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca kolekcje rosnące w pętli `while True` bez żadnego opróżniania, usuwania i limitu długości: pamięć rośnie do wyczerpania."""
    found = []
    for scope in scopes(tree):
        names = collection_names(own_nodes(scope))
        for loop in (node for node in own_nodes(scope) if forever(node)):
            body = [child for statement in loop.body for child in ast.walk(statement)]
            for node in body:
                name = growth(node)
                if name in names and not bounded(name, body):
                    found.append(Finding("python.unbounded-growth", path, node.lineno, node.col_offset + 1, f"kolekcja `{name}` rośnie w pętli `while True` i nigdy się nie zmniejsza: zużycie pamięci rośnie bez końca.",
                                         "Ogranicz rozmiar (`collections.deque(maxlen=...)`, sprawdzenie `len` z usuwaniem najstarszych) albo opróżniaj kolekcję po przetworzeniu.", TECHNIQUE, ECOSYSTEM))
                    names.discard(name)
    return found


def growth(node: ast.AST) -> str:
    """Funkcja zwraca nazwę kolekcji powiększanej przez węzeł (wywołanie `append`, `add`, `extend`, `insert` albo przypisanie elementu) albo pusty napis."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in GROWTH_METHODS and isinstance(node.func.value, ast.Name):
        return node.func.value.id
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                return target.value.id
    return ""


def analyze_tree(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł wydajności dla drzewa pliku."""
    return query_in_loop(path, tree) + regex_in_loop(path, tree) + string_concat_in_loop(path, tree) + unbounded_growth(path, tree)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
