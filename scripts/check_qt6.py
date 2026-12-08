"""Static Qt6 check: does every Qt name used by the plugin exist in PyQt6?

PyQt6 removed unscoped enum access (Qt.AlignLeft -> Qt.AlignmentFlag.AlignLeft,
QMessageBox.Yes -> QMessageBox.StandardButton.Yes) and some methods (exec_).
This script parses the plugin (no code is executed) and resolves every
`Class.attr[.attr]` chain whose root is imported from qgis.PyQt against the
real PyQt6 modules.   Usage:  python scripts/check_qt6.py   (needs PyQt6)
"""
import ast
import importlib
import sys
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
MODULES = {'QtCore', 'QtGui', 'QtWidgets', 'QtNetwork', 'QtXml', 'QtSvg', 'QtPrintSupport', 'QtSql'}
# moved between modules in Qt6 (qgis.PyQt shims handle them)
MOVED = {'QAction': 'QtGui', 'QActionGroup': 'QtGui', 'QShortcut': 'QtGui'}


def pyqt6_class(module, name):
    if name in MOVED:
        module = MOVED[name]
    try:
        return getattr(importlib.import_module(f'PyQt6.{module}'), name)
    except (ImportError, AttributeError):
        return None


def chain(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return parts[::-1]
    return None


def check_file(path):
    source = path.read_text(encoding='utf-8')
    skip = {i + 1 for i, line in enumerate(source.splitlines()) if 'qt6-check: skip' in line}
    tree = ast.parse(source)
    imported = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith('qgis.PyQt.'):
            mod = node.module.split('.')[-1]
            if mod in MODULES:
                for alias in node.names:
                    imported[alias.asname or alias.name] = mod
    problems = []
    seen = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Attribute):
            continue
        parts = chain(node)
        if not parts or parts[0] not in imported or node.lineno in skip:
            continue
        key = (node.lineno, '.'.join(parts))
        if key in seen:
            continue
        seen.add(key)
        obj = pyqt6_class(imported[parts[0]], parts[0])
        if obj is None:
            problems.append((node.lineno, parts[0], 'class not found in PyQt6'))
            continue
        for attr in parts[1:]:
            if not hasattr(obj, attr):
                problems.append((node.lineno, '.'.join(parts), f'"{attr}" not available in PyQt6'))
                break
            obj = getattr(obj, attr)
    return problems


def main():
    total = 0
    for path in sorted(PLUGIN.rglob('*.py')):
        for line, what, why in check_file(path):
            total += 1
            print(f'{path.relative_to(PLUGIN)}:{line}: {what} - {why}')
    print(f'{total} Qt6 problem(s)')
    sys.exit(1 if total else 0)


if __name__ == '__main__':
    main()
