"""Offline documentation-link and release-metadata contract checks."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def load_checker() -> ModuleType:
    path = ROOT / ".github" / "scripts" / "check_docs.py"
    spec = importlib.util.spec_from_file_location("check_docs_contract", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_repository_docs_links_and_manifest_contract_pass() -> None:
    checker = load_checker()
    assert checker.validate_links(ROOT) == []
    assert checker.validate_manifest_contract(ROOT) == []


def test_broken_local_link_is_reported(tmp_path: Path) -> None:
    checker = load_checker()
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "README.md").write_text("[missing](missing.md)\n", encoding="utf-8")
    assert checker.validate_links(tmp_path) == ["docs/README.md -> missing.md"]


def test_generated_manuscript_figure_targets_are_allowed(tmp_path: Path) -> None:
    checker = load_checker()
    manuscript = tmp_path / "docs" / "manuscript"
    manuscript.mkdir(parents=True)
    (manuscript / "02_methods_pipeline.md").write_text(
        "![Pipeline](../../output/figures/pipeline_dag.png)\n", encoding="utf-8"
    )
    assert checker.validate_links(tmp_path) == []


def seed_contract(root: Path, checker: ModuleType) -> None:
    for name in checker.REQUIRED_FILES:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n", encoding="utf-8")
    (root / "blake").mkdir(parents=True, exist_ok=True)
    (root / "blake" / "version.py").write_text('__version__ = "0.7.0"\n', encoding="utf-8")
    (root / "pyproject.toml").write_text(
        '[project]\nname = "blake"\nversion = "0.7.0"\ndynamic = ["version"]\n'
        '[tool.hatch.version]\npath = "blake/version.py"\n',
        encoding="utf-8",
    )
    (root / "CITATION.cff").write_text('version: "0.7.0"\n', encoding="utf-8")
    (root / "codemeta.json").write_text(json.dumps({"version": "0.7.0"}) + "\n", encoding="utf-8")
    (root / "publication.json").write_text(
        json.dumps({"software_version": "0.7.0"}) + "\n", encoding="utf-8"
    )
    (root / "CHANGELOG.md").write_text("## [0.7.0] - 2026-12-26\n", encoding="utf-8")


def test_manifest_contract_refuses_static_and_dynamic_version_conflict(
    tmp_path: Path,
) -> None:
    checker = load_checker()
    seed_contract(tmp_path, checker)
    failures = checker.validate_manifest_contract(tmp_path)
    assert any("both project.version and dynamic" in failure for failure in failures)


def test_manifest_contract_refuses_version_mismatch(tmp_path: Path) -> None:
    checker = load_checker()
    seed_contract(tmp_path, checker)
    (tmp_path / "CITATION.cff").write_text('version: "0.6.0"\n', encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text("## [0.6.0] - 2026-10-31\n", encoding="utf-8")
    failures = checker.validate_manifest_contract(tmp_path)
    assert any("CITATION.cff version differs" in failure for failure in failures)
    assert any("CHANGELOG.md newest release" in failure for failure in failures)
