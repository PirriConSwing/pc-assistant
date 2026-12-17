"""Puerta QA automatizada (AST) anti-fugas de idioma en todas las ventanas emergentes."""

from __future__ import annotations

import ast
from pathlib import Path

UI_DIR = Path(__file__).resolve().parents[1] / "src" / "pc_assistant" / "ui"
_DIALOG_METHODS = {"information", "warning", "question", "critical", "getText"}
_BOX_METHODS = {"setWindowTitle", "setText", "addButton"}


def _contains_literal_text(node: ast.AST) -> str | None:
    """Devuelve texto literal si un argumento de popup no pasa por tr(...) ni variable."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        val = node.value.strip()
        if val:
            return val
    if isinstance(node, ast.JoinedStr):
        parts = [
            p.value.strip()
            for p in node.values
            if isinstance(p, ast.Constant) and isinstance(p.value, str) and p.value.strip()
        ]
        # Ignora separadores puros como "\n\n"
        meaningful = [p for p in parts if any(ch.isalpha() for ch in p)]
        if meaningful:
            return " ".join(meaningful)
    return None


def test_all_popups_in_ui_use_i18n_without_hardcoded_strings() -> None:
    """Bloquea cualquier QMessageBox / QInputDialog con títulos o textos fijos sin tr(...)."""
    violations: list[str] = []

    for py_file in sorted(UI_DIR.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue

            attr = node.func.attr
            is_qmsg = isinstance(node.func.value, ast.Name) and node.func.value.id in {"QMessageBox", "QInputDialog"}
            if is_qmsg and attr in _DIALOG_METHODS:
                # args[1] = título, args[2] = cuerpo/prompt
                for idx in (1, 2):
                    if idx < len(node.args):
                        lit = _contains_literal_text(node.args[idx])
                        if lit:
                            violations.append(f"{py_file.name}:{node.lineno} ({attr} arg {idx}): {lit!r}")
            elif attr in _BOX_METHODS and isinstance(node.func.value, ast.Name) and node.func.value.id == "box":
                if node.args:
                    lit = _contains_literal_text(node.args[0])
                    if lit:
                        violations.append(f"{py_file.name}:{node.lineno} (box.{attr}): {lit!r}")

    assert not violations, "Textos sin traducir en ventanas emergentes:\n" + "\n".join(violations)
