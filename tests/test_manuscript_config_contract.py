"""Publication metadata contract for the manuscript configuration."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def load_checker() -> ModuleType:
    """Load the stdlib manuscript validator used by hosted CI."""
    path = ROOT / ".github" / "scripts" / "check_manuscript.py"
    spec = importlib.util.spec_from_file_location("check_manuscript_contract", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_config_stores_concept_doi_and_version_doi_with_status() -> None:
    checker = load_checker()
    config = checker.load_config(ROOT / "docs" / "manuscript" / "config.yaml")
    publication = config["publication"]
    assert publication["doi"] == "10.5281/zenodo.21047573"
    assert publication["doi_status"] == "published"
    assert publication["version_doi"] == "10.5281/zenodo.23921364"
    checks = checker.publication_contract(ROOT, config)
    assert all(ok for _name, _detail, ok in checks), [
        check for check in checks if not check[2]
    ]


def test_stdlib_fallback_parses_publication_fields() -> None:
    checker = load_checker()
    text = (ROOT / "docs" / "manuscript" / "config.yaml").read_text(encoding="utf-8")
    parsed = checker.parse_minimal_yaml(text)
    assert parsed["publication"] == {
        "doi": "10.5281/zenodo.21047573",
        "doi_status": "published",
        "version_doi": "10.5281/zenodo.23921364",
    }


def test_contract_rejects_overloaded_doi_status_and_mismatched_dois() -> None:
    checker = load_checker()
    overloaded = {
        "publication": {
            "doi_status": "10.5281/zenodo.21047573",
        }
    }
    checks = {
        name: ok for name, _detail, ok in checker.publication_contract(ROOT, overloaded)
    }
    assert not checks["manuscript.publication.doi"]
    assert not checks["manuscript.publication.doi_status"]
    assert not checks["manuscript.publication.version_doi"]
    assert not checks["manuscript.publication.concept_alignment"]

    mismatched = {
        "publication": {
            "doi": "10.5281/zenodo.21047573",
            "doi_status": "published",
            "version_doi": "10.5281/zenodo.00000000",
        }
    }
    checks = {
        name: ok for name, _detail, ok in checker.publication_contract(ROOT, mismatched)
    }
    assert checks["manuscript.publication.doi"]
    assert checks["manuscript.publication.doi_status"]
    assert checks["manuscript.publication.version_doi"]
    assert not checks["manuscript.publication.version_alignment"]
    assert not checks["manuscript.publication.citation_alignment"]
