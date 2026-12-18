"""Ledger diff detection (T2, plan section 1.9).

Goal: when a new module-level constant or fixed enumeration appears in
the code without being recorded, CI should see it as a diff instead of
the assumptions ledger silently falling behind the code.

Method (first step): an inventory of the module-level constants that
existed when the check was introduced is committed as
``docs/assumptions_constant_inventory.json``.  A constant is "known"
when it is either in that inventory or named by a symbol anchor in
``docs/assumptions_ledger.json``.  ``scan()`` walks the top-level
``*.py`` modules with ``ast`` (nothing is imported or executed) and
collects module-level ``UPPER_CASE`` assignments whose value is a
literal (scalar, or a list/tuple/set/dict built from literals).
``uncovered()`` returns the constants that are neither in the
inventory nor anchored in the ledger: those are the diff to review.

Extension (audit problem 2, 2026-12-18): premises also live inside
expressions -- a numeric literal in the right-hand side of an
assignment such as ``base_accept = clamp(.35 + .45 * trust + ...)``
inside a function.  ``scan_expression_numbers()`` collects, for every
assignment whose value is not a pure literal, the numeric literals in
the value expression, keyed by the assignment target's name (the
anchor symbol for such a premise).  The inventory carries these
names in its ``expressions`` section, and
``uncovered_expressions()`` is the corresponding diff.

Usage:
    python3 tools/ledger_diff.py --write-inventory   # regenerate baseline
    python3 tools/ledger_diff.py                     # report uncovered
"""
import ast
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
LEDGER = BASE / "docs" / "assumptions_ledger.json"
INVENTORY = BASE / "docs" / "assumptions_constant_inventory.json"
CONST_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def _is_literal(node):
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return all(_is_literal(e) for e in node.elts)
    if isinstance(node, ast.Dict):
        return all(_is_literal(k) for k in node.keys if k is not None) and \
            all(_is_literal(v) for v in node.values)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return _is_literal(node.operand)
    return False


def scan_source(source):
    """Return {name: lineno} for literal module-level constants in source."""
    found = {}
    for node in ast.parse(source).body:
        targets, value = [], None
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        if value is None or not _is_literal(value):
            continue
        for target in targets:
            if isinstance(target, ast.Name) and CONST_NAME.match(target.id):
                found[target.id] = node.lineno
    return found


def scan_tree(base=BASE):
    """Return {filename: {name: lineno}} for top-level modules under base."""
    result = {}
    for path in sorted(base.glob("*.py")):
        try:
            found = scan_source(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        if found:
            result[path.name] = found
    return result


def _numbers_in(node):
    """Numeric literals in an expression, in source order."""
    found = []
    for child in ast.walk(node):
        if isinstance(child, ast.Constant) \
                and isinstance(child.value, (int, float)) \
                and not isinstance(child.value, bool):
            found.append((child.lineno, child.col_offset, child.value))
    found.sort()
    return [value for _line, _col, value in found]


def scan_expression_numbers(source):
    """Return {name: {'line': lineno, 'numbers': [...]}} for assignments
    whose value is not a pure literal but contains numeric literals.

    Any assignment target name qualifies (module level or inside a
    function); the name is the anchor symbol under which a premise
    stated as an expression can be recorded in the ledger.
    """
    found = {}
    for node in ast.walk(ast.parse(source)):
        targets, value = [], None
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        if value is None or _is_literal(value):
            continue
        numbers = _numbers_in(value)
        if not numbers:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                found[target.id] = {'line': node.lineno,
                                    'numbers': numbers}
    return found


def scan_expression_tree(base=BASE):
    """Return {filename: {name: {...}}} for top-level modules under base."""
    result = {}
    for path in sorted(base.glob("*.py")):
        try:
            found = scan_expression_numbers(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        if found:
            result[path.name] = found
    return result


def ledger_symbols(ledger_path=LEDGER):
    ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
    symbols = set()
    for entry in ledger["entries"]:
        for anchor in entry.get("anchors", []):
            symbols.add(anchor.get("symbol", ""))
    return symbols


def load_inventory(inventory_path=INVENTORY):
    data = json.loads(Path(inventory_path).read_text(encoding="utf-8"))
    return {name for names in data["constants"].values() for name in names}


def load_inventory_expressions(inventory_path=INVENTORY):
    data = json.loads(Path(inventory_path).read_text(encoding="utf-8"))
    return {name for names in data.get("expressions", {}).values()
            for name in names}


def uncovered(base=BASE, ledger_path=LEDGER, inventory_path=INVENTORY):
    """Constants present in code but in neither inventory nor ledger."""
    known = load_inventory(inventory_path) | ledger_symbols(ledger_path)
    diff = {}
    for filename, constants in scan_tree(base).items():
        new = {name: line for name, line in constants.items() if name not in known}
        if new:
            diff[filename] = new
    return diff


def uncovered_expressions(base=BASE, ledger_path=LEDGER,
                          inventory_path=INVENTORY):
    """Expression assignments carrying numeric literals that are in
    neither the inventory's expressions section nor the ledger."""
    known = load_inventory_expressions(inventory_path) \
        | ledger_symbols(ledger_path)
    diff = {}
    for filename, expressions in scan_expression_tree(base).items():
        new = {name: info for name, info in expressions.items()
               if name not in known}
        if new:
            diff[filename] = new
    return diff


def write_inventory(base=BASE, inventory_path=INVENTORY):
    scanned = scan_tree(base)
    expressions = scan_expression_tree(base)
    data = {
        "version": 0,
        "source": "tools/ledger_diff.py scan of module-level literal constants "
                  "at T2 introduction (plan section 1.9, unit T2). Constants "
                  "anchored in docs/assumptions_ledger.json are covered by the "
                  "ledger instead and may be absent here. The expressions "
                  "section (added 2026-12-18, audit problem 2) baselines the "
                  "assignment targets whose value expressions carry numeric "
                  "literals at the extension's introduction.",
        "constants": {name: sorted(names) for name, names in scanned.items()},
        "expressions": {name: sorted(names)
                        for name, names in expressions.items()},
    }
    Path(inventory_path).write_text(
        json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")
    return data


if __name__ == "__main__":
    if "--write-inventory" in sys.argv:
        data = write_inventory()
        total = sum(len(v) for v in data["constants"].values())
        total_expr = sum(len(v) for v in data["expressions"].values())
        print(f"inventory written: {total} constants in {len(data['constants'])} files; "
              f"{total_expr} expression assignments in {len(data['expressions'])} files")
    else:
        diff = uncovered()
        diff_expr = uncovered_expressions()
        if diff or diff_expr:
            for filename, constants in diff.items():
                for name, line in sorted(constants.items()):
                    print(f"{filename}:{line}: {name} is not in the ledger or inventory")
            for filename, expressions in diff_expr.items():
                for name, info in sorted(expressions.items()):
                    print(f"{filename}:{info['line']}: {name} (expression numbers "
                          f"{info['numbers']}) is not in the ledger or inventory")
            sys.exit(1)
        print("no uncovered constants or expression numbers")
