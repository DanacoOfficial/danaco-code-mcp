#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/python_concurrency.py
# Responsibility:   Own concurrency rules of the Python suite: blocking calls in async functions, coroutines never awaited and shared state changed by threads without a lock.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/languages/python_rules.py, services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Reguły współbieżności zestawu Pythona oparte na drzewie składni: `python.blocking-in-async` (wywołanie blokujące w funkcji `async def`: `time.sleep`, `requests`,
`subprocess.run`, `urlopen`), `python.missing-await` (wywołanie korutyny jako samodzielna instrukcja bez `await`) i `python.shared-state-unlocked` (funkcja uruchamiana
w wątku czyta i zapisuje zmienną modułu bez blokady, na przykład `+=`). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import ast

from danaco_git_test.techniques.compat import Finding
from danaco_git_test.techniques.languages.python_rules import dotted, own_nodes

ECOSYSTEM = "python"
TECHNIQUE = "python-concurrency"
BLOCKING_CALLS = {"time.sleep", "os.system", "subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output", "urllib.request.urlopen", "sqlite3.connect", "input"}
REQUEST_METHODS = {"get", "post", "put", "patch", "delete", "head", "request"}
COROUTINE_LIBRARY = {"asyncio.sleep", "asyncio.wait_for", "asyncio.wait", "asyncio.open_connection", "asyncio.start_server"}
THREAD_STARTERS = {"Thread", "Timer", "threading.Thread", "threading.Timer"}
SUBMITTERS = {"submit", "map", "apply_async", "run_in_executor", "start_new_thread"}
CONTAINER_CALLS = {"list", "dict", "set", "defaultdict", "Counter", "deque", "OrderedDict"}
LOCK_WORDS = ("lock", "semaphore", "condition", "mutex")


def is_blocking(name: str) -> bool:
    """Funkcja zwraca prawdę, gdy nazwa kropkowa wywołania oznacza operację blokującą wątek (sen, żądanie HTTP, proces, połączenie, wejście)."""
    return name in BLOCKING_CALLS or (name.startswith("requests.") and name.split(".")[-1] in REQUEST_METHODS)


def blocking_in_async(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca wywołania blokujące w ciele `async def`: blokują pętlę zdarzeń, więc wszystkie pozostałe zadania stoją przez czas wywołania."""
    found = []
    for function in ast.walk(tree):
        if not isinstance(function, ast.AsyncFunctionDef):
            continue
        for node in own_nodes(function):
            if isinstance(node, ast.Call) and is_blocking(dotted(node.func)):
                found.append(Finding("python.blocking-in-async", path, node.lineno, node.col_offset + 1, f"`{dotted(node.func)}(...)` blokuje pętlę zdarzeń w funkcji `{function.name}`: wszystkie inne zadania czekają do końca wywołania.",
                                     "Użyj odpowiednika asynchronicznego (`asyncio.sleep`, `httpx.AsyncClient`, `asyncio.create_subprocess_exec`) albo `await asyncio.to_thread(...)`.", TECHNIQUE, ECOSYSTEM))
    return found


def async_names(tree: ast.Module) -> set[str]:
    """Funkcja zwraca nazwy wszystkich funkcji i metod `async def` zadeklarowanych w pliku."""
    return {node.name for node in ast.walk(tree) if isinstance(node, ast.AsyncFunctionDef)}


def is_coroutine_call(call: ast.Call, names: set[str]) -> bool:
    """Funkcja zwraca prawdę, gdy wywołanie dotyczy korutyny: funkcji z biblioteki asyncio, funkcji `async def` pliku albo jej metody wołanej przez `self` lub `cls`."""
    name = dotted(call.func)
    if name in COROUTINE_LIBRARY or name in names:
        return True
    parts = name.split(".")
    return len(parts) == 2 and parts[0] in ("self", "cls") and parts[1] in names


def missing_await(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca instrukcje będące samym wywołaniem korutyny: wynik jest porzucany, więc korutyna nigdy się nie wykona, a Python zgłasza tylko ostrzeżenie."""
    names = async_names(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and is_coroutine_call(node.value, names):
            found.append(Finding("python.missing-await", path, node.lineno, node.col_offset + 1, f"korutyna `{dotted(node.value.func)}(...)` jest wywołana bez `await`: obiekt korutyny jest porzucany i praca się nie wykonuje.",
                                 "Dodaj `await` albo uruchom korutynę przez `asyncio.create_task(...)` i zachowaj zadanie.", TECHNIQUE, ECOSYSTEM))
    return found


def shared_names(tree: ast.Module) -> set[str]:
    """Funkcja zwraca nazwy zmiennych modułu, które mogą być współdzielone: liczby, kontenery literalne i wywołania konstruktorów kontenerów."""
    names = set()
    for statement in tree.body:
        if not isinstance(statement, ast.Assign) or len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
            continue
        value = statement.value
        container = isinstance(value, (ast.List, ast.Dict, ast.Set)) or (isinstance(value, ast.Call) and dotted(value.func).split(".")[-1] in CONTAINER_CALLS)
        if container or (isinstance(value, ast.Constant) and isinstance(value.value, (int, float))):
            names.add(statement.targets[0].id)
    return names


def call_targets(node: ast.Call) -> set[str]:
    """Funkcja zwraca nazwy funkcji przekazanych przez wywołanie do wątku: argument `target` i argumenty pozycyjne klas Thread i Timer albo pierwsze argumenty `submit`, `map` i podobnych."""
    if dotted(node.func) in THREAD_STARTERS:
        named = {item.value.id for item in node.keywords if item.arg == "target" and isinstance(item.value, ast.Name)}
        return named | {item.id for item in node.args if isinstance(item, ast.Name)}
    if isinstance(node.func, ast.Attribute) and node.func.attr in SUBMITTERS:
        return {item.id for item in node.args[:2] if isinstance(item, ast.Name)}
    return set()


def thread_targets(tree: ast.Module) -> set[str]:
    """Funkcja zwraca nazwy funkcji uruchamianych w wątkach w całym pliku."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            names |= call_targets(node)
    return names


def locked_ids(function: ast.AST) -> set[int]:
    """Funkcja zwraca identyfikatory węzłów leżących w instrukcji `with` nad blokadą, semaforem, warunkiem albo muteksem."""
    protected: set[int] = set()
    for node in ast.walk(function):
        if isinstance(node, (ast.With, ast.AsyncWith)) and any(any(word in dotted(item.context_expr.func if isinstance(item.context_expr, ast.Call) else item.context_expr).lower() for word in LOCK_WORDS) for item in node.items):
            protected |= {id(child) for statement in node.body for child in ast.walk(statement)}
    return protected


def shared_target(target: ast.AST, declared: set[str], shared: set[str]) -> str:
    """Funkcja zwraca nazwę współdzielonej zmiennej, do której odnosi się cel przypisania: zmienna z `global` albo element kontenera modułu; inaczej pusty napis."""
    if isinstance(target, ast.Name) and target.id in declared & shared:
        return target.id
    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and target.value.id in shared:
        return target.value.id
    return ""


def mutated(node: ast.AST, declared: set[str], shared: set[str]) -> str:
    """Funkcja zwraca nazwę współdzielonej zmiennej zmienianej przez węzeł w sposób czytający i zapisujący (`+=` albo przypisanie wartości obliczonej z tej samej zmiennej); inaczej pusty napis."""
    if isinstance(node, ast.AugAssign):
        return shared_target(node.target, declared, shared)
    if isinstance(node, ast.Assign):
        for target in node.targets:
            name = shared_target(target, declared, shared)
            if name and any(isinstance(child, ast.Name) and child.id == name for child in ast.walk(node.value)):
                return name
    return ""


def shared_state_unlocked(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca zmiany zmiennych modułu w funkcjach uruchamianych w wątkach poza instrukcją `with` nad blokadą: współbieżne zapisy gubią aktualizacje."""
    shared, targets = shared_names(tree), thread_targets(tree)
    found = []
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)) or function.name not in targets:
            continue
        declared = {name for node in ast.walk(function) if isinstance(node, ast.Global) for name in node.names}
        protected = locked_ids(function)
        for node in own_nodes(function):
            name = mutated(node, declared, shared)
            if name and id(node) not in protected:
                found.append(Finding("python.shared-state-unlocked", path, node.lineno, node.col_offset + 1, f"funkcja `{function.name}` działa w wątku i zmienia współdzieloną zmienną `{name}` bez blokady: równoległe zapisy gubią aktualizacje.",
                                     "Otocz zmianę instrukcją `with` nad `threading.Lock` albo użyj kolejki lub zmiennej lokalnej wątku.", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_tree(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł współbieżności dla drzewa pliku."""
    return blocking_in_async(path, tree) + missing_await(path, tree) + shared_state_unlocked(path, tree)

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
