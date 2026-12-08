#!/usr/bin/env python3
# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/languages/python_rules.py
# Responsibility:   Own rules of the Python suite above the linters: leaked resources, swallowed exceptions and async functions without await.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/compat.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Własne reguły zestawu Pythona ponad lintery, oparte na drzewie składni (bez programów zewnętrznych): `python.resource-leak` (open, Popen, socket, connect poza `with`
i bez zamknięcia), `python.swallowed-exception` (wyjątek połknięty bez obsługi, rejestrowania i ponownego zgłoszenia) i `python.async-without-await` (funkcja async bez
await, async for i async with). Reguły podają plik, wiersz, kolumnę i wyjaśnienie."""
from __future__ import annotations

import ast

from danaco_git_test.techniques.compat import Finding

ECOSYSTEM = "python"
TECHNIQUE = "python-rules"
RESOURCE_CALLS = {"open", "io.open", "subprocess.Popen", "socket.socket", "sqlite3.connect", "tempfile.NamedTemporaryFile", "urllib.request.urlopen", "tarfile.open", "zipfile.ZipFile"}
CLOSERS = {"close", "terminate", "kill", "shutdown", "__exit__", "detach"}
BROAD = {"Exception", "BaseException"}
LOGGING = {"debug", "info", "warning", "warn", "error", "exception", "critical", "log", "print", "write"}


def dotted(node: ast.AST) -> str:
    """Funkcja zwraca nazwę kropkową wywoływanego obiektu, na przykład `subprocess.Popen`, albo pusty napis."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else ""
    return ""


def own_nodes(function: ast.AST) -> list[ast.AST]:
    """Funkcja zwraca węzły ciała funkcji bez ciał funkcji zagnieżdżonych (ich zasób i await liczą się osobno)."""
    result: list[ast.AST] = []
    stack = list(ast.iter_child_nodes(function))
    while stack:
        node = stack.pop()
        result.append(node)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))
    return result


def scopes(tree: ast.Module) -> list[ast.AST]:
    """Funkcja zwraca zakresy do analizy: moduł i każda funkcja."""
    return [tree] + [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]


def resource_leaks(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca wycieki zasobów: wywołanie otwierające zasób, którego wynik nie trafia do `with`, nie jest zwracany ani przekazywany i nie ma zamknięcia."""
    found = []
    for scope in scopes(tree):
        nodes = own_nodes(scope)
        managed = {id(item.context_expr) for node in nodes if isinstance(node, (ast.With, ast.AsyncWith)) for item in node.items}
        closed = {dotted(node.func.value) for node in nodes if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in CLOSERS}
        escaped = {node.value.id for node in nodes if isinstance(node, (ast.Return, ast.Yield)) and isinstance(node.value, ast.Name)}
        entered = {dotted(arg) for node in nodes if isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] in ("closing", "enter_context", "callback") for arg in node.args}
        direct = {id(node.value) for node in nodes if isinstance(node, (ast.Return, ast.Yield)) and node.value is not None}
        direct |= {id(arg) for node in nodes if isinstance(node, ast.Call) and dotted(node.func).split(".")[-1] in ("closing", "enter_context") for arg in node.args}
        owners = {id(node.value): node for node in nodes if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)}
        for node in nodes:
            if not isinstance(node, ast.Call) or dotted(node.func) not in RESOURCE_CALLS or id(node) in managed or id(node) in direct:
                continue
            assign = owners.get(id(node))
            name = dotted(assign.targets[0]) if assign is not None else ""
            if name and (name in closed or name in escaped or name in entered or name.startswith("self.")):
                continue
            found.append(Finding("python.resource-leak", path, node.lineno, node.col_offset + 1, f"zasób z `{dotted(node.func)}(...)` nie jest zamykany: brak `with` i wywołania zamknięcia, więc przy wyjątku lub zwykłym zakończeniu uchwyt wycieka.",
                                 "Otwórz zasób w instrukcji `with` albo zamknij go w bloku `finally`.", TECHNIQUE, ECOSYSTEM))
    return found


def handles(body: list[ast.stmt]) -> bool:
    """Funkcja zwraca prawdę, gdy ciało obsługi wyjątku coś z nim robi: zgłasza ponownie, rejestruje, zwraca wartość albo przypisuje."""
    for statement in body:
        for node in ast.walk(statement):
            if isinstance(node, ast.Raise):
                return True
            if isinstance(node, ast.Call) and (dotted(node.func).split(".")[-1] in LOGGING):
                return True
            if isinstance(node, (ast.Return, ast.Assign, ast.AugAssign, ast.AnnAssign)):
                return True
    return False


def swallowed_exceptions(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca wyjątki połknięte: obsługa szeroka (`except:`, Exception, BaseException) albo dowolna, której ciało nic z wyjątkiem nie robi (samo `pass`, `continue`, `...`)."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ExceptHandler):
            continue
        names = [dotted(item) for item in (node.type.elts if isinstance(node.type, ast.Tuple) else [node.type])] if node.type is not None else []
        broad = node.type is None or any(name in BROAD for name in names)
        empty = all(isinstance(item, (ast.Pass, ast.Continue, ast.Break)) or (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant)) for item in node.body)
        if empty or (broad and not handles(node.body)):
            kind = "pusta obsługa" if empty else "szeroka obsługa bez reakcji"
            found.append(Finding("python.swallowed-exception", path, node.lineno, node.col_offset + 1, f"wyjątek jest połknięty ({kind}): błąd znika bez śladu i program działa dalej na błędnym stanie.",
                                 "Obsłuż wyjątek konkretnego typu, zarejestruj go z `logging.exception` albo zgłoś ponownie przez `raise`.", TECHNIQUE, ECOSYSTEM))
    return found


def async_without_await(path: str, tree: ast.Module) -> list[Finding]:
    """Funkcja zwraca funkcje `async def` bez await, async for i async with oraz bez yield; atrapy (samo `pass`, `...`, docstring, `raise`) i metody abstrakcyjne są pomijane."""
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.AsyncFunctionDef):
            continue
        decorators = {dotted(item.func if isinstance(item, ast.Call) else item).split(".")[-1] for item in node.decorator_list}
        if decorators & {"abstractmethod", "overload"}:
            continue
        body = node.body[1:] if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) else node.body
        if all(isinstance(item, (ast.Pass, ast.Raise)) or (isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant)) for item in body):
            continue
        if any(isinstance(item, (ast.Await, ast.AsyncFor, ast.AsyncWith, ast.Yield, ast.YieldFrom)) for item in own_nodes(node)):
            continue
        found.append(Finding("python.async-without-await", path, node.lineno, node.col_offset + 1, f"funkcja `{node.name}` jest `async`, ale nie czeka na nic: wywołanie bez await nie wykona pracy, a wywołanie z await blokuje pętlę zdarzeń.",
                             "Usuń `async` albo wywołaj w ciele operację z `await`.", TECHNIQUE, ECOSYSTEM))
    return found


def analyze_source(path: str, text: str) -> list[Finding]:
    """Funkcja zwraca ustalenia wszystkich reguł dla tekstu pliku; plik z błędem składni daje ustalenie `python.syntax-error`."""
    try:
        tree = ast.parse(text, filename=path)
    except SyntaxError as error:
        return [Finding("python.syntax-error", path, error.lineno or 1, (error.offset or 0), f"plik nie parsuje się: {error.msg}.", "Popraw składnię.", TECHNIQUE, ECOSYSTEM)]
    found = resource_leaks(path, tree) + swallowed_exceptions(path, tree) + async_without_await(path, tree)
    return sorted(found, key=lambda item: (item.line, item.column, item.rule))

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
