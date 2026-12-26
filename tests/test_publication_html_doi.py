"""Concept DOI metadata parity for the separately pinned HTML epoch."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from manuscript_tools.render_html_doi import (
    DOI_MARKER,
    PRIOR_HTML_SHA256,
    inject_concept_doi,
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
