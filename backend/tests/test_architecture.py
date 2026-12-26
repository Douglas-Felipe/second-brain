"""As dependências só apontam para dentro. Um import na direção errada quebra este teste."""

import ast
from pathlib import Path

import pytest

ROOT = Path("src/second_brain")
ALLOWED = {
    "domain": {"domain"},
    "shared": {"shared"},
    "application": {"application", "domain", "shared"},
    "infrastructure": {"infrastructure", "application", "domain", "shared"},
    "presentation": {"presentation", "application", "domain", "shared"},
}
# Só a composição, na raiz, conhece todas as camadas.
COMPOSITION = {"__init__.py", "bootstrap.py", "main.py"}


def imported_layers(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{path}: use imports absolutos"
            names = [f"{node.module}.{alias.name}" for alias in node.names]
        else:
            continue
        yield from (name.split(".")[1] for name in names if name.startswith("second_brain."))


@pytest.mark.parametrize("layer", ALLOWED)
def test_layer_only_depends_on_inner_layers(layer):
    files = list((ROOT / layer).rglob("*.py"))
    assert files
    for path in files:
        assert set(imported_layers(path)) <= ALLOWED[layer], path


def test_domain_does_not_know_frameworks():
    for path in (ROOT / "domain").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for framework in ("fastapi", "sqlalchemy", "langchain", "pydantic", "opentelemetry"):
            assert framework not in source, f"{path}: {framework}"


def test_only_the_composition_stays_in_the_root():
    assert {path.name for path in ROOT.glob("*.py")} == COMPOSITION
