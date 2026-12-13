"""The dependency rule (report Section 10): the domain imports no framework."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
FORBIDDEN = re.compile(r"^\s*(from|import)\s+(fastapi|sqlalchemy|pydantic|starlette|"
                       r"infrastructure|api|application)\b", re.M)


def _violations(package, pattern):
    return [str(p.relative_to(ROOT)) for p in (ROOT / package).rglob("*.py")
            if pattern.search(p.read_text())]


def test_domain_has_no_framework_or_outer_layer_imports():
    assert _violations("domain", FORBIDDEN) == []


def test_application_does_not_import_infrastructure_or_api():
    pattern = re.compile(r"^\s*(from|import)\s+(fastapi|sqlalchemy|infrastructure|api)\b", re.M)
    assert _violations("application", pattern) == []
