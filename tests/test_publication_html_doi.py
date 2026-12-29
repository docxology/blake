"""Concept DOI metadata parity for the separately pinned HTML epoch."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from manuscript_tools.render_html_doi import (
    DOI_MARKER,
    PRIOR_HTML_SHA256,
    _write_release,
    inject_concept_doi,
    render_epoch,
    strip_concept_doi,
)

ROOT = Path(__file__).resolve().parents[1]
RELEASE = ROOT / "docs" / "releases" / "v0.5.0-html-doi"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_publication_declares_concept_doi_and_html_parity() -> None:
    publication = json.loads((ROOT / "publication.json").read_bytes())
    doi = publication["zenodo"]["concept_doi"]
    assert doi == "10.5281/zenodo.21047573"
    assert not any("omits" in limit for limit in publication["limits"])
    assert publication["html_edition"]["concept_doi"] == doi


def test_new_html_epoch_contains_literal_doi_and_link() -> None:
    receipt = json.loads((RELEASE / "render-receipt.json").read_bytes())
    doi = receipt["concept_doi"]["doi"]
    html_text = (RELEASE / "index.html").read_text(encoding="utf-8")
    assert doi in html_text
    assert f'<a href="https://doi.org/{doi}">{doi}</a>' in html_text
    assert f'<meta name="citation_doi" content="{doi}" />' in html_text
    assert f'<meta name="{DOI_MARKER}"' in html_text
    assert receipt["concept_doi"] == {
        "doi": doi,
        "literal_present": True,
        "doi_link_present": True,
        "head_meta_present": True,
        "transform": "manuscript_tools.render_html_doi.inject_concept_doi",
        "reversible_to_baseline": True,
    }
    assert _sha256(RELEASE / "index.html") == receipt["outputs"]["index.html"]["sha256"]


def test_prior_edition_and_receipt_are_preserved_and_doi_is_only_addition() -> None:
    receipt = json.loads((RELEASE / "render-receipt.json").read_bytes())
    doi = receipt["concept_doi"]["doi"]
    prior = RELEASE / "prior" / "index.html"
    assert _sha256(prior) == PRIOR_HTML_SHA256
    assert receipt["outputs"]["prior/index.html"]["sha256"] == PRIOR_HTML_SHA256
    assert receipt["comparison"]["prior_html_unchanged"] is True
    assert receipt["comparison"]["prior_pdf_preserved"] is True
    current = (RELEASE / "index.html").read_text(encoding="utf-8")
    stripped = strip_concept_doi(current, doi)
    assert hashlib.sha256(stripped.encode("utf-8")).hexdigest() == receipt["comparison"]["baseline_html_sha256"]
    assert inject_concept_doi(stripped, doi) == current
    # Refusing control: an HTML document without the projected metadata is refused.
    try:
        strip_concept_doi("<html><head></head></html>", doi)
    except ValueError as error:
        assert "concept DOI metadata" in str(error)
    else:  # pragma: no cover - explicit failing control
        raise AssertionError("stripping absent DOI metadata must fail")


def test_prior_pdf_and_receipt_identity_remain_bound() -> None:
    draft = json.loads((ROOT / "paper-working-draft.json").read_bytes())
    receipt = json.loads((RELEASE / "render-receipt.json").read_bytes())
    assert draft["pdf"]["sha256"] == "812e53237b40f808b4502e3dd358cbee5cda7d587e493ba95e41f02c11ad03eb"
    assert receipt["comparison"]["prior_pdf_sha256"] == draft["pdf"]["sha256"]
    assert receipt["comparison"]["prior_html_sha256"] == draft["html"]["prior_sha256"]


@pytest.mark.parametrize("slot", ["work", "release"])
@pytest.mark.parametrize("kind", ["directory", "file", "symlink", "dangling"])
def test_epoch_refuses_either_occupied_path_before_reading_inputs(
    tmp_path: Path, slot: str, kind: str
) -> None:
    destination = tmp_path / slot
    sentinel = tmp_path / "kept"
    sentinel.write_bytes(b"untouched")
    if kind == "directory":
        destination.mkdir()
        sentinel = destination / "index.html"
        sentinel.write_bytes(b"untouched")
    elif kind == "file":
        destination.write_bytes(b"untouched")
        sentinel = destination
    else:
        destination.symlink_to(sentinel if kind == "symlink" else tmp_path / "absent")
    with pytest.raises(FileExistsError, match="Epoch destination"):
        render_epoch(
            tmp_path / "missing.zip", tmp_path, tmp_path / "work", tmp_path / "release"
        )
    assert sentinel.read_bytes() == b"untouched"
    assert destination.is_symlink() == (kind in {"symlink", "dangling"})
    other = tmp_path / ("release" if slot == "work" else "work")
    assert not other.exists()


@pytest.mark.parametrize("work,release", [("a", "a"), ("a", "a/b"), ("a/b", "a")])
def test_epoch_rejects_overlapping_paths(
    tmp_path: Path, work: str, release: str
) -> None:
    with pytest.raises(ValueError, match="non-nested"):
        render_epoch(
            tmp_path / "missing.zip", tmp_path, tmp_path / work, tmp_path / release
        )
    assert not (tmp_path / "a").exists()


def test_epoch_rejects_overlap_through_a_parent_symlink(tmp_path: Path) -> None:
    alias = tmp_path / "alias"
    alias.symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="non-nested"):
        render_epoch(
            tmp_path / "missing.zip", tmp_path, tmp_path / "work", alias / "work/release"
        )
    assert not (tmp_path / "work").exists()


def test_release_claim_is_exclusive_even_after_preflight(tmp_path: Path) -> None:
    release = tmp_path / "new" / "edition"
    _write_release(release, b"prior", b"current", {"epoch": "first"})
    with pytest.raises(FileExistsError):
        _write_release(release, b"other prior", b"other current", {"epoch": "second"})
    assert (release / "prior/index.html").read_bytes() == b"prior"
    assert (release / "index.html").read_bytes() == b"current"
    receipt = json.loads((release / "render-receipt.json").read_bytes())
    assert receipt == {"epoch": "first"}
