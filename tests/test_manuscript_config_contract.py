"""Publication metadata contract for the manuscript configuration."""

from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path
from types import ModuleType
from zipfile import ZipFile

import pytest

from manuscript_tools.stage_published_reader import ARCHIVE_NAME, _verified_support

ROOT = Path(__file__).resolve().parents[1]
RECEIPT = "publication-verification-20261103.json"
SUPPORT = ("config.yaml", "preamble.md", "references.bib", "web.css")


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


def test_complete_manuscript_is_checked_in_deposit_order() -> None:
    checker = load_checker()
    base = ROOT / "docs/manuscript"
    failures, names, hashes = checker.validate_sources(ROOT)
    assert not failures
    with ZipFile(ROOT / ARCHIVE_NAME) as package:
        prepared = json.loads(package.read("paper/prepared-publication.json"))
        order = prepared["source_order"]
        assert len(order) == 17
        assert names == order
        assert hashes == {
            name: prepared["inputs"][f"docs/manuscript/{name}"] for name in order
        }
        text = (base / "config.yaml").read_text(encoding="utf-8")
        assert checker.parse_minimal_yaml(text)["files"] == order
        delivery = json.loads((ROOT / RECEIPT).read_bytes())
        config = _verified_support(ROOT, package, order, delivery["zenodo"]["doi"])
        assert config == package.read("paper/docs/manuscript/config.yaml")


@pytest.mark.parametrize("name", SUPPORT)
def test_reader_rejects_unrelated_support_edits(tmp_path: Path, name: str) -> None:
    base = tmp_path / "docs/manuscript"
    base.mkdir(parents=True)
    for file in SUPPORT:
        shutil.copyfile(ROOT / "docs/manuscript" / file, base / file)
    delivery = json.loads((ROOT / RECEIPT).read_bytes())
    with ZipFile(ROOT / ARCHIVE_NAME) as package:
        prepared = json.loads(package.read("paper/prepared-publication.json"))
        order = prepared["source_order"]
        with (base / name).open("ab") as stream:
            stream.write(b"\n# local edit\n")
        with pytest.raises(ValueError, match=name):
            _verified_support(tmp_path, package, order, delivery["zenodo"]["doi"])


def test_validator_rejects_wrong_order_unknown_tokens_and_bad_archive(
    tmp_path: Path,
) -> None:
    checker = load_checker()
    for name in ("publication.json", RECEIPT, ARCHIVE_NAME):
        (tmp_path / name).symlink_to(ROOT / name)
    base = tmp_path / "docs/manuscript"
    base.mkdir(parents=True)
    source = ROOT / "docs/manuscript"
    names = checker.load_config(source / "config.yaml")["files"]
    for name in [*names, "config.yaml", "references.bib"]:
        shutil.copyfile(source / name, base / name)
    assert not checker.validate_sources(tmp_path)[0]
    config = base / "config.yaml"
    text = config.read_text(encoding="utf-8")
    config.write_text(text.replace(names[0], names[1]), encoding="utf-8")
    with (base / names[2]).open("a", encoding="utf-8") as stream:
        stream.write("\n{{UNDECLARED_READER_TOKEN}}\n")
    failures, _, _ = checker.validate_sources(tmp_path)
    assert "manuscript.files.order" in failures
    assert "manuscript.placeholders" in failures
    (tmp_path / ARCHIVE_NAME).unlink()
    (tmp_path / ARCHIVE_NAME).write_bytes(b"changed archive")
    assert "manuscript.deposit" in checker.validate_sources(tmp_path)[0]
