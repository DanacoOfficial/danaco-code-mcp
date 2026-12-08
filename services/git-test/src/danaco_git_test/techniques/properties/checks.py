# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
#
# Module:           services/git-test/src/danaco_git_test/techniques/properties/checks.py
# Responsibility:   Finds typed pure Python functions and parsers and runs a short Hypothesis fuzz on each with an exception, hang and return type check.
# Dependencies:     services/git-test/src/danaco_git_test/techniques/properties/go_fuzz.py, services/git-test/src/danaco_git_test/techniques/properties/rust_fuzz.py, services/git-test/src/danaco_git_test/techniques/properties/typescript_fuzz.py, services/git-test/src/danaco_git_test/techniques/properties/settings.py, services/git-test/src/danaco_git_test/techniques/migrations/programs.py, services/git-test/src/danaco_git_test/techniques/findings.py
# Author:           Danaco Official
# Version:          1.0.0
# License:          see the LICENSE file or https://www.danaco-group.pl
"""Testy właściwości na danych losowych dla Pythona (Hypothesis, uruchamiane programem pytest przez dostawcę programów). Kandydaci: funkcje najwyższego poziomu z adnotacjami
typów prostych (str, int, float, bool, bytes, list, dict), bez skutków ubocznych (bez wejścia-wyjścia, modułów systemowych, generatorów i metod), w modułach bez kodu wykonywanego
przy imporcie; parsery to funkcje `parse_*`, `load_*`, `decode_*`, `from_*` i `deserialize_*`. Reguły: `properties.unexpected-exception` (wyjątek, którego funkcja nie zgłasza
jawnie i nie opisuje w komentarzu; parser może zgłaszać ValueError), `properties.hang` (wywołanie dłuższe niż limit) i `properties.return-type` (wynik niezgodny z deklarowanym typem).
Pozostałe ekosystemy obsługują moduły `typescript_fuzz` (fast-check), `rust_fuzz` (cargo fuzz) i `go_fuzz` (natywny fuzzing, reguła `properties.fuzz-crash`); brak programu
daje ustalenie środowiskowe `environment.properties-<ekosystem>`."""
from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field

from danaco_git_test.providers import ProgramMissing
from danaco_git_test.techniques.compat import Finding, ToolFailure, read_text
from danaco_git_test.techniques.migrations.programs import run_program

from . import go_fuzz, rust_fuzz, settings, typescript_fuzz

STRATEGIES = {"str": "st.text(max_size=40)", "int": "st.integers(min_value=-10**6, max_value=10**6)", "float": "st.floats(allow_nan=False, allow_infinity=False)", "bool": "st.booleans()",
              "bytes": "st.binary(max_size=40)", "list[str]": "st.lists(st.text(max_size=10), max_size=8)", "list[int]": "st.lists(st.integers(-1000, 1000), max_size=8)",
              "dict[str, str]": "st.dictionaries(st.text(max_size=5), st.text(max_size=5), max_size=5)"}
CHECKED = {"int": "int", "str": "str", "float": "(int, float)", "bool": "bool", "bytes": "bytes", "list": "list", "dict": "dict", "tuple": "tuple"}
IMPURE_CALLS = {"open", "print", "input", "exec", "eval", "__import__", "compile", "exit", "quit"}
IMPURE_MODULES = {"os", "sys", "subprocess", "requests", "socket", "shutil", "random", "time", "logging", "urllib", "http", "sqlite3", "threading", "asyncio", "pathlib", "tempfile", "datetime"}
PARSER = re.compile(r"^(?:parse|load|decode|deserialize|from)(?:_\w+)?$")


@dataclass
class Candidate:
    """Klasa Candidate opisuje funkcję wybraną do testu: nazwę, wiersz definicji, parametry ze strategiami, deklarowany typ wyniku i dozwolone wyjątki."""

    name: str
    line: int
    column: int
    params: list[tuple[str, str]]
    returns: str
    allowed: set[str] = field(default_factory=set)
    parser: bool = False


def annotation(node: ast.expr | None) -> str:
    """Funkcja zwraca adnotację w postaci tekstu (pusty napis, gdy jej nie ma)."""
    return ast.unparse(node).replace("typing.", "") if node is not None else ""


def impure(function: ast.FunctionDef) -> bool:
    """Funkcja zwraca prawdę, gdy ciało funkcji ma skutki uboczne albo nie jest zwykłą funkcją (generator, await, global, wywołanie wejścia-wyjścia, moduł systemowy)."""
    for node in ast.walk(function):
        if isinstance(node, (ast.Global, ast.Nonlocal, ast.Await, ast.Yield, ast.YieldFrom, ast.AsyncFunctionDef, ast.Lambda)) and node is not function:
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in IMPURE_CALLS:
            return True
        if isinstance(node, ast.Name) and node.id in IMPURE_MODULES:
            return True
        if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store):
            return True
    return False


def importable(tree: ast.Module) -> bool:
    """Funkcja zwraca prawdę, gdy moduł nie wykonuje kodu przy imporcie poza definicjami, importami, przypisaniami i osłoną `__main__`."""
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign, ast.Try)):
            continue
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if isinstance(node, ast.If) and "__name__" in ast.unparse(node.test):
            continue
        return False
    return True


def candidates(text: str) -> list[Candidate]:
    """Funkcja zwraca kandydatów do testu właściwości z kodu modułu; moduł z kodem wykonywanym przy imporcie albo błędem składni nie ma kandydatów."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    if not importable(tree):
        return []
    found = []
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or node.decorator_list or impure(node):
            continue
        arguments = node.args
        positional = arguments.posonlyargs + arguments.args
        if not positional or arguments.vararg or arguments.kwarg or arguments.kwonlyargs or len(positional) > len(arguments.defaults) + len(positional):
            continue
        required = positional[:len(positional) - len(arguments.defaults)]
        strategies = [(item.arg, STRATEGIES.get(annotation(item.annotation))) for item in required]
        if not required or any(strategy is None for _, strategy in strategies):
            continue
        returns = annotation(node.returns)
        parser = bool(PARSER.match(node.name))
        allowed = {name for child in ast.walk(node) if isinstance(child, ast.Raise) and child.exc is not None for name in re.findall(r"[A-Za-z_]\w*", ast.unparse(child.exc))[:1]}
        allowed |= set(re.findall(r"\b\w+(?:Error|Exception)\b", ast.get_docstring(node) or ""))
        if parser:
            allowed.add("ValueError")
        found.append(Candidate(node.name, node.lineno, node.col_offset + 1, [(name, strategy) for name, strategy in strategies if strategy], returns, allowed, parser))
    return found


def harness(path: str, root: str, items: list[Candidate], examples: int, seconds: int) -> str:
    """Funkcja zwraca tekst pliku testowego pytest z jednym testem Hypothesis na kandydata; dozwolone wyjątki są rozwiązywane w czasie przebiegu (wbudowane albo z modułu)."""
    full = os.path.join(root, path)
    lines = ["import builtins, importlib.util, signal, sys", "from hypothesis import HealthCheck, Phase, given, settings, strategies as st", "",
             "class Hang(Exception):", "    pass", "", "def alarm(number, frame):", f"    raise Hang('wywołanie trwa dłużej niż {seconds} s')", "",
             f"for entry in ({os.path.dirname(full)!r}, {root!r}):", "    sys.path.insert(0, entry)",
             f"spec = importlib.util.spec_from_file_location('verify_target', {full!r})", "module = importlib.util.module_from_spec(spec)", "sys.modules['verify_target'] = module", "spec.loader.exec_module(module)", "",
             "def resolve(names):", "    found = (getattr(builtins, name, None) or getattr(module, name, None) for name in names)", "    return tuple(item for item in found if isinstance(item, type))", ""]
    for index, item in enumerate(items):
        arguments = ", ".join(f"{name}={strategy}" for name, strategy in item.params)
        names = ", ".join(name for name, _ in item.params)
        lines += [f"@settings(max_examples={examples}, deadline=None, database=None, phases=(Phase.explicit, Phase.generate), suppress_health_check=list(HealthCheck))", f"@given({arguments})",
                  f"def test_{index}_{item.name}({names}):", "    signal.signal(signal.SIGALRM, alarm)", f"    signal.alarm({seconds})", "    try:", f"        result = module.{item.name}({names})",
                  f"    except resolve({sorted(item.allowed)!r}):", "        return", "    finally:", "        signal.alarm(0)"]
        base = item.returns.replace(" | None", "").replace("Optional[", "").rstrip("]").split("[")[0]
        if base in CHECKED:
            optional = "None" in item.returns
            lines += [f"    assert {'result is None or ' if optional else ''}isinstance(result, {CHECKED[base]}), 'wynik typu ' + type(result).__name__ + ' zamiast {item.returns}'"]
        lines.append("")
    return "\n".join(lines) + "\n"

def parse_output(output: str, items: list[Candidate], path: str) -> list[Finding]:
    """Funkcja zamienia wyjście pytest na ustalenia: wyjątek, zawieszenie albo niezgodność typu wyniku wraz z przykładem danych."""
    found = []
    for match in re.finditer(r"^FAILED \S+::test_(\d+)_(\w+) - (?:[\w.]+\.)?(\w+)(?:: (.*))?$", output, re.MULTILINE):
        item = items[int(match.group(1))]
        kind, message = match.group(3), (match.group(4) or "").strip()
        if kind in ("ModuleNotFoundError", "ImportError"):
            continue
        example = re.search(rf"Falsifying example: test_{match.group(1)}_{item.name}\((.*?)\n\)", output, re.DOTALL)
        sample = " ".join(example.group(1).split()) if example else ""
        reproduction = f"{item.name}({', '.join(value.strip().split('=', 1)[-1] for value in sample.split(', ')) if sample else '...'})" if sample else ""
        if kind == "Hang":
            rule, text = "properties.hang", f"funkcja {item.name} nie kończy się w ustalonym czasie dla danych {sample or 'losowych'}."
        elif kind == "AssertionError":
            rule, text = "properties.return-type", f"funkcja {item.name} zwraca wartość niezgodną z deklarowanym typem {item.returns}: {message}."
        else:
            rule, text = "properties.unexpected-exception", f"funkcja {item.name} zgłasza {kind}{': ' + message if message else ''} dla danych {sample or 'losowych'}, a nie opisuje tego wyjątku ani nie zgłasza go jawnie."
        found.append(Finding(rule, path, item.line, item.column, text, "obsłuż taki przypadek, zgłoś wyjątek jawnie (raise) i opisz go w komentarzu albo popraw typ wyniku", "properties", "python", False, reproduction))
    return found


def analyze_file(root: str, path: str, text: str, config: dict, workdir: str) -> list[Finding]:
    """Funkcja uruchamia krótkie fuzzowanie kandydatów jednego pliku i zwraca ustalenia; brak pytest zgłasza ToolMissing, a awaria przebiegu ustalenie środowiskowe."""
    items = candidates(text)
    if not items:
        return []
    target = os.path.join(workdir, f"test_properties_{abs(hash(path))}.py")
    with open(target, "w", encoding="utf-8") as stream:
        stream.write(harness(path, root, items, settings.value(config, "max_examples"), settings.value(config, "call_seconds")))
    try:
        code, out, err = run_program("pytest", ["-q", "-p", "no:cacheprovider", "-rf", "--tb=line", target], workdir, settings.value(config, "file_timeout"), {"COLUMNS": "1000"})
    except ToolFailure as error:
        return [Finding("environment.properties-run", path, 1, 1, f"przebieg testów właściwości nie zakończył się: {error}")]
    found = parse_output(out + "\n" + err, items, path)
    if code not in (0, 1) or (code == 1 and not found):
        return [Finding("environment.properties-run", path, 1, 1, "pytest z Hypothesis nie wykonał testów właściwości (brak biblioteki hypothesis albo błąd importu modułu): " + (out + err).strip().splitlines()[-1][:160] if (out + err).strip() else "pytest nie zwrócił wyniku")]
    return found


def analyze(root: str, names: list[str], config: dict, workdir: str) -> list[Finding]:
    """Funkcja zwraca ustalenia testów właściwości dla plików Pythona repozytorium (z limitem liczby plików) oraz ustalenia środowiskowe dla pozostałych ekosystemów."""
    found: list[Finding] = []
    limit = settings.value(config, "max_files")
    python = [name for name in sorted(names) if name.endswith(".py") and "test" not in os.path.basename(name) and "/tests/" not in name and os.path.isfile(os.path.join(root, name))]
    for name in python[:limit]:
        found += analyze_file(root, name, read_text(os.path.join(root, name)), config, workdir)
    for ecosystem, module in (("typescript", typescript_fuzz), ("rust", rust_fuzz), ("go", go_fuzz)):
        try:
            found += module.analyze(root, names, config, workdir)
        except ProgramMissing as error:
            found.append(Finding(f"environment.properties-{ecosystem}", ".", 1, 1, f"testy właściwości dla ekosystemu {ecosystem} są niesprawdzone: {error}"))
    return found

# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# Support: support@danaco-group.pl
