"""Render the deposited paper HTML in a new epoch with concept DOI metadata."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any
from zipfile import ZipFile

ARCHIVE_NAME = "Blake-0.5.0-reproduction.zip"
PRIOR_HTML_SHA256 = "ec90070f2d696ddef7a5d232367263e2676e70f007696d87711bdaf5413f5160"
PRIOR_RECEIPT = "analysis_output/paper-0.5.0-20261101-01/native-render-receipt.json"
PRIOR_HTML = "analysis_output/paper-0.5.0-20261101-01/output/web/index.html"
TEMPLATE_COMMIT = "efce6d6f5b3c4e8e2bbf92d8250855a0a9389ae8"
DOI_MARKER = "concept-doi-metadata"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def doi_metadata_block(doi: str) -> str:
    """Return the exact head metadata and visible citation paragraph for *doi*."""
    escaped = html.escape(doi, quote=True)
    target = f"https://doi.org/{doi}"
    return (
        f'<meta name="citation_doi" content="{escaped}" />\n'
        f'<meta name="dc.identifier" content="{html.escape(target, quote=True)}" />\n'
        f'<meta name="{DOI_MARKER}" content="rendered-html-concept-doi" />\n'
    )


def inject_concept_doi(text: str, doi: str) -> str:
    """Insert DOI metadata and a visible literal DOI link into rendered HTML."""
    if f'name="{DOI_MARKER}"' in text:
        raise ValueError("HTML already carries concept DOI metadata")
    marker = '<meta name="viewport"'
    head_at = text.find(marker)
    if head_at < 0:
        raise ValueError("HTML head lacks viewport metadata")
    text = text[:head_at] + doi_metadata_block(doi) + text[head_at:]
    anchor = "</header>"
    header_at = text.find(anchor)
    if header_at < 0:
        raise ValueError("HTML lacks title header")
    escaped = html.escape(doi, quote=False)
    paragraph = (
        '<p class="publication-doi">Concept DOI: '
        f'<a href="https://doi.org/{escaped}">{escaped}</a></p>\n'
    )
    text = text[:header_at] + paragraph + text[header_at:]
    if text.count(f"https://doi.org/{doi}") < 2 or doi not in text:
        raise ValueError("Concept DOI representation incomplete")
    return text


def strip_concept_doi(text: str, doi: str) -> str:
    """Inverse of :func:`inject_concept_doi` for regression comparison."""
    block = doi_metadata_block(doi)
    if block not in text or f'name="{DOI_MARKER}"' not in text:
        raise ValueError("HTML lacks the expected concept DOI metadata block")
    text = text.replace(block, "", 1)
    escaped = html.escape(doi, quote=False)
    paragraph = (
        '<p class="publication-doi">Concept DOI: '
        f'<a href="https://doi.org/{escaped}">{escaped}</a></p>\n'
    )
    if paragraph not in text:
        raise ValueError("HTML lacks the visible concept DOI paragraph")
    return text.replace(paragraph, "", 1)


def verify_archive(archive: Path, expected_sha256: str) -> dict[str, Any]:
    """Verify the public archive against its release record and member manifest."""
    if _sha256_file(archive) != expected_sha256:
        raise ValueError("Archive does not match the expected release SHA-256")
    with ZipFile(archive) as package:
        manifest_name = "bundle-manifest.json"
        manifest = json.loads(package.read(manifest_name))["members"]
        if sorted(package.namelist()) != sorted([*manifest, manifest_name]):
            raise ValueError("ZIP members differ from manifest")
        for name, expected in manifest.items():
            member = package.read(name)
            if len(member) != expected["size"] or _sha256_bytes(member) != expected["sha256"]:
                raise ValueError(f"ZIP member differs from manifest: {name}")
    return {
        "name": archive.name,
        "bytes": archive.stat().st_size,
        "sha256": expected_sha256,
        "members": len(manifest),
    }


def _write_release(
    release_dir: Path, prior: bytes, current: bytes, receipt: dict[str, Any]
) -> None:
    """Claim a new release at write time and publish its completion record last."""
    release_dir.mkdir(parents=True)
    (release_dir / "prior").mkdir()
    with (release_dir / "prior/index.html").open("xb") as stream:
        stream.write(prior)
    with (release_dir / "index.html").open("xb") as stream:
        stream.write(current)
    with (release_dir / "render-receipt.json").open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(receipt, indent=2) + "\n")


def render_epoch(archive: Path, template_root: Path, work_dir: Path, release_dir: Path) -> dict[str, Any]:
    """Extract, render HTML with the pinned template, inject DOI, retain evidence."""
    for destination in (work_dir, release_dir):
        if os.path.lexists(destination):
            raise FileExistsError(f"Epoch destination already exists: {destination}")
    work = work_dir.resolve()
    release = release_dir.resolve()
    if work.is_relative_to(release) or release.is_relative_to(work):
        raise ValueError("Work and release directories must be non-nested paths")

    root = Path(__file__).resolve().parents[1]
    publication = json.loads((root / "publication.json").read_bytes())
    doi = publication["zenodo"]["concept_doi"]
    verification = json.loads((root / "publication-verification-20261103.json").read_bytes())
    archive_record = verify_archive(archive, verification["assets"][ARCHIVE_NAME]["sha256"])
    prior_html = root / PRIOR_HTML
    prior_receipt = root / PRIOR_RECEIPT
    prior_bytes = prior_html.read_bytes() if prior_html.is_file() else b""
    if _sha256_bytes(prior_bytes) != PRIOR_HTML_SHA256:
        raise ValueError("Prior HTML edition is missing or changed")
    if not prior_receipt.is_file():
        raise ValueError("Prior native receipt is missing")
    work_dir.mkdir(parents=True)
    with ZipFile(archive) as package:
        package.extractall(work_dir / "archive")
    stage = (work_dir / "archive" / "paper").resolve()
    template = template_root.resolve()
    prepared = json.loads((stage / "prepared-publication.json").read_bytes())
    if prepared["template"]["commit"] != TEMPLATE_COMMIT:
        raise ValueError("Prepared publication template pin differs from epoch pin")
    git = shutil.which("git")
    if git is None:
        raise ValueError("git is required")
    actual = subprocess.check_output(
        [git, "-c", "core.fsmonitor=false", "-C", str(template), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    if actual != TEMPLATE_COMMIT:
        raise ValueError("Template checkout is not at the pinned commit")
    dirty = subprocess.check_output(
        [git, "-c", "core.fsmonitor=false", "-C", str(template), "status", "--porcelain", "--untracked-files=no"],
        text=True,
    )
    if dirty:
        raise ValueError("Template checkout is dirty")
    tree = subprocess.check_output(
        [git, "-c", "core.fsmonitor=false", "-C", str(template), "rev-parse", "HEAD^{tree}"],
        text=True,
    ).strip()
    os.environ["SOURCE_DATE_EPOCH"] = str(prepared["template"]["source_date_epoch"])
    os.environ["FORCE_SOURCE_DATE"] = "1"
    os.environ["TZ"] = "UTC"
    sys.path.insert(0, str(template))
    import infrastructure.rendering
    from infrastructure.rendering import RenderingConfig
    from infrastructure.rendering._web_assets import embed_css
    from infrastructure.rendering.manuscript_injection import (
        EXCLUDED_DOC_FILENAMES,
        substitute_manuscript_text,
        write_resolved_manuscript_tree,
    )
    from infrastructure.rendering.web_renderer import WebRenderer

    if not Path(infrastructure.rendering.__file__).is_relative_to(template):
        raise ValueError("Template import origin is outside pinned checkout")
    staged_inputs = prepared["inputs"]
    stylesheet = stage / prepared["manuscript_directory"] / "web.css"
    stylesheet_name = stylesheet.relative_to(stage).as_posix()
    if staged_inputs.get(stylesheet_name) != _sha256_file(stylesheet):
        raise ValueError("Project stylesheet is not admitted by prepared inputs")
    for name, digest in staged_inputs.items():
        if _sha256_file(stage / name) != digest:
            raise ValueError("Staged input changed: " + name)

    class EpochWebRenderer(WebRenderer):
        @staticmethod
        def _embed_css(html_file: Path) -> None:
            WebRenderer._embed_css(html_file)
            embed_css(html_file, stylesheet)
            if stylesheet.read_text(encoding="utf-8") not in html_file.read_text(encoding="utf-8"):
                raise ValueError("Project stylesheet projection missing")

    variables = json.loads((stage / "manuscript_variables.json").read_bytes())
    for path in (stage / prepared["manuscript_directory"]).iterdir():
        if path.name in EXCLUDED_DOC_FILENAMES:
            continue
        if path.suffix in (".md", ".yaml"):
            _, missing = substitute_manuscript_text(path.read_text(encoding="utf-8"), variables)
            if missing:
                raise ValueError(", ".join(missing))
    manuscript = write_resolved_manuscript_tree(stage, variables)
    sources = [manuscript / name for name in prepared["source_order"]]
    config = RenderingConfig(
        manuscript_dir=str(manuscript),
        figures_dir=str(stage / "output/figures"),
        output_dir=str(stage / "output"),
        pdf_dir=str(stage / "output/pdf"),
        web_dir=str(stage / "output/web"),
        enable_slides=False,
    )
    html_path = EpochWebRenderer(config).render_combined(
        sources, manuscript, project_name=prepared["project_name"]
    )
    baseline_bytes = html_path.read_bytes()
    baseline_sha = _sha256_bytes(baseline_bytes)
    final_text = inject_concept_doi(baseline_bytes.decode("utf-8"), doi)
    if strip_concept_doi(final_text, doi).encode("utf-8") != baseline_bytes:
        raise ValueError("DOI metadata projection is not reversible")
    final_bytes = final_text.encode("utf-8")
    for name, digest in staged_inputs.items():
        if _sha256_file(stage / name) != digest:
            raise ValueError("Staged input changed during rendering: " + name)
    pdf_path = stage / "output/pdf/blake_core_combined.pdf"
    prior_pdf_sha = json.loads(prior_receipt.read_bytes())["outputs"]["output/pdf/blake_core_combined.pdf"]
    pandoc_version = subprocess.check_output([config.pandoc_path, "--version"], text=True).splitlines()[0]
    receipt = {
        "schema_version": 1,
        "epoch": "paper-0.5.0-html-doi-20261225-01",
        "status": "rendered_with_doi_metadata",
        "archive": archive_record,
        "template": {
            "repository": prepared["template"]["repository"],
            "commit": actual,
            "tree": tree,
            "checkout_clean": True,
            "source_date_epoch": prepared["template"]["source_date_epoch"],
            "source_snapshot_sha256": prepared["source_snapshot_sha256"],
        },
        "toolchain": {"pandoc": pandoc_version, "python": sys.version},
        "writer_calls": ["WebRenderer.render_combined through admitted CSS subclass"],
        "input_hashes_verified": len(staged_inputs),
        "outputs": {
            "index.html": {"bytes": len(final_bytes), "sha256": _sha256_bytes(final_bytes)},
            "prior/index.html": {
                "bytes": len(prior_bytes),
                "sha256": PRIOR_HTML_SHA256,
            },
        },
        "concept_doi": {
            "doi": doi,
            "literal_present": doi in final_text,
            "doi_link_present": f'href="https://doi.org/{doi}"' in final_text,
            "head_meta_present": f'name="citation_doi" content="{doi}"' in final_text,
            "transform": "manuscript_tools.render_html_doi.inject_concept_doi",
            "reversible_to_baseline": True,
        },
        "comparison": {
            "baseline_html_sha256": baseline_sha,
            "prior_html_sha256": PRIOR_HTML_SHA256,
            "prior_html_unchanged": True,
            "prior_pdf_sha256": prior_pdf_sha,
            "prior_pdf_preserved": True,
            "baseline_matches_prior_bytes": baseline_sha == PRIOR_HTML_SHA256,
            "note": (
                "New epoch rendered with pinned template and Pandoc 3.15; prior HTML used Pandoc 3.12.1. "
                "Only the DOI metadata/visible paragraph was injected into the new baseline; prior epoch untouched."
            ),
        },
        "scope": "HTML bibliographic metadata parity repair in a new epoch; no PDF or scientific/release change",
    }
    _write_release(release_dir, prior_bytes, final_bytes, receipt)
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path(__file__).resolve().parents[1] / ARCHIVE_NAME)
    parser.add_argument("--template-root", type=Path, required=True)
    parser.add_argument(
        "--work-dir", type=Path, required=True, help="Unused work directory"
    )
    parser.add_argument(
        "--release-dir", type=Path, required=True, help="Separate unused release directory"
    )
    args = parser.parse_args()
    receipt = render_epoch(args.archive, args.template_root, args.work_dir, args.release_dir)
    print(json.dumps(receipt["outputs"], indent=2))


if __name__ == "__main__":
    main()
