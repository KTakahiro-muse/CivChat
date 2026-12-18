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


def uncovered(base=BASE, ledger_path=LEDGER, inventory_path=INVENTORY):
    """Constants present in code but in neither inventory nor ledger."""
    known = load_inventory(inventory_path) | ledger_symbols(ledger_path)
    diff = {}
    for filename, constants in scan_tree(base).items():
        new = {name: line for name, line in constants.items() if name not in known}
        if new:
            diff[filename] = new
    return diff


def write_inventory(base=BASE, inventory_path=INVENTORY):
    scanned = scan_tree(base)
    data = {
        "version": 0,
        "source": "tools/ledger_diff.py scan of module-level literal constants "
                  "at T2 introduction (plan section 1.9, unit T2). Constants "
                  "anchored in docs/assumptions_ledger.json are covered by the "
                  "ledger instead and may be absent here.",
        "constants": {name: sorted(names) for name, names in scanned.items()},
    }
    Path(inventory_path).write_text(
        json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")
    return data


if __name__ == "__main__":
    if "--write-inventory" in sys.argv:
        data = write_inventory()
        total = sum(len(v) for v in data["constants"].values())
        print(f"inventory written: {total} constants in {len(data['constants'])} files")
    else:
        diff = uncovered()
        if diff:
            for filename, constants in diff.items():
                for name, line in sorted(constants.items()):
                    print(f"{filename}:{line}: {name} is not in the ledger or inventory")
            sys.exit(1)
        print("no uncovered constants")
