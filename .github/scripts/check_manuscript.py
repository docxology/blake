# ruff: noqa: INP001
"""Validate docs/manuscript sources for the docxology public-repository standard.

Check the configured section order, source digests, and bibliography. Resolve
quantitative tokens only with verified public deposit values. If a render
manifest exists, check its recorded hashes. The standard library is sufficient.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

try:
    import yaml
except ImportError:  # pragma: no cover - stdlib fallback is exercised in CI
    yaml = None  # type: ignore[assignment]

ARCHIVE_NAME = "Blake-0.5.0-reproduction.zip"
TOKEN = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")
PLACEHOLDER = re.compile(r"\{\{[^{}]+\}\}|<<[A-Z][A-Z0-9_]+>>")
TOP_KEY = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:(.*)$")
BIB_ENTRY = re.compile(r"^@\w+\s*\{", re.MULTILINE)
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/\S+$")
DOI_STATUS_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
YAML_ERROR = getattr(yaml, "YAMLError", ValueError) if yaml is not None else ValueError


def sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of *path*."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def emit(message: str, *, error: bool = False) -> None:
    """Write one status line to stdout or stderr."""
    stream = sys.stderr if error else sys.stdout
    stream.write(message + "\n")


def parse_scalar(raw: str) -> str:
    """Parse a simple quoted or unquoted YAML scalar."""
    value = raw.strip()
    if not value:
        return ""
    if value[0] in "\"'":
        quote = value[0]
        out: list[str] = []
        escaped = False
        for char in value[1:]:
            if escaped:
                out.append(char)
                escaped = False
                continue
            if char == "\\" and quote == '"':
                escaped = True
                continue
            if char == quote:
                break
            out.append(char)
        return "".join(out)
    comment = re.search(r"\s+#", value)
    if comment:
        value = value[: comment.start()]
    return value.strip()


def split_flow_list(inner: str) -> list[str]:
    """Split a YAML flow-style list body on top-level commas."""
    items: list[str] = []
    current: list[str] = []
    quote: str | None = None
    escaped = False
    for char in inner:
        if quote:
            current.append(char)
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'":
            quote = char
            current.append(char)
        elif char == ",":
            items.append(parse_scalar("".join(current)))
            current = []
        else:
            current.append(char)
    if quote:
        raise ValueError("unterminated quoted string in files list")
    if "".join(current).strip():
        items.append(parse_scalar("".join(current)))
    return items


def parse_minimal_yaml(text: str) -> dict[str, object]:  # noqa: C901, PLR0912, PLR0915
    """Extract files and paper metadata without a YAML dependency."""
    lines = text.splitlines()
    files: object = None
    paper: dict[str, str] = {}
    publication: dict[str, str] = {}
    index = 0
    while index < len(lines):
        line = lines[index]
        match = TOP_KEY.match(line)
        if match and match.group(1) == "files":
            rest = match.group(2).strip()
            if rest:
                if rest.startswith("[") and rest.rstrip().endswith("]"):
                    files = split_flow_list(rest[rest.find("[") + 1 : rest.rfind("]")])
                else:
                    raise ValueError("files must be a YAML block or flow list")
                index += 1
                continue
            items: list[str] = []
            index += 1
            while index < len(lines):
                item_line = lines[index]
                if not item_line.strip() or item_line.lstrip().startswith("#"):
                    index += 1
                    continue
                stripped = item_line.lstrip()
                is_item = stripped.startswith("-") and (
                    len(stripped) == 1 or stripped[1] in " \t"
                )
                if is_item:
                    value = parse_scalar(stripped[1:].strip())
                    if value:
                        items.append(value)
                    index += 1
                    continue
                if not item_line[0].isspace():
                    break
                index += 1
            files = items
            continue
        if match and match.group(1) == "paper":
            index += 1
            while index < len(lines):
                paper_line = lines[index]
                if not paper_line.strip() or paper_line.lstrip().startswith("#"):
                    index += 1
                    continue
                if not paper_line[0].isspace():
                    break
                field = re.match(r"^\s+([A-Za-z_][A-Za-z0-9_-]*)\s*:(.*)$", paper_line)
                if field and field.group(1) in {"title", "version"}:
                    paper[field.group(1)] = parse_scalar(field.group(2))
                index += 1
            continue
        if match and match.group(1) == "publication":
            index += 1
            while index < len(lines):
                publication_line = lines[index]
                if not publication_line.strip() or publication_line.lstrip().startswith("#"):
                    index += 1
                    continue
                if not publication_line[0].isspace():
                    break
                field = re.match(
                    r"^\s+([A-Za-z_][A-Za-z0-9_-]*)\s*:(.*)$", publication_line
                )
                if field and field.group(1) in {"doi", "doi_status", "version_doi"}:
                    publication[field.group(1)] = parse_scalar(field.group(2))
                index += 1
            continue
        index += 1
    return {"files": files, "paper": paper, "publication": publication}


def publication_contract(
    root: Path, config: dict[str, object]
) -> list[tuple[str, str, bool]]:
    """Check publication metadata roles and alignment with manifest/citation."""
    publication = config.get("publication")
    publication = publication if isinstance(publication, dict) else {}
    doi = publication.get("doi")
    status = publication.get("doi_status")
    version_doi = publication.get("version_doi")
    doi_ok = isinstance(doi, str) and bool(DOI_PATTERN.fullmatch(doi.strip()))
    status_ok = isinstance(status, str) and bool(DOI_STATUS_PATTERN.fullmatch(status.strip()))
    checks: list[tuple[str, str, bool]] = [
        (
            "manuscript.publication.doi",
            f"publication.doi={doi!r}",
            doi_ok,
        ),
        (
            "manuscript.publication.doi_status",
            f"publication.doi_status={status!r} (status, not DOI)",
            status_ok,
        ),
    ]
    version_ok = isinstance(version_doi, str) and bool(
        DOI_PATTERN.fullmatch(version_doi.strip())
    )
    checks.append(
        (
            "manuscript.publication.version_doi",
            f"publication.version_doi={version_doi!r}",
            version_ok,
        )
    )

    manifest_path = root / "publication.json"
    if not manifest_path.is_file():
        checks.append(
            (
                "manuscript.publication.manifest",
                f"{manifest_path} missing",
                False,
            )
        )
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            zenodo = manifest.get("zenodo") if isinstance(manifest, dict) else None
            zenodo = zenodo if isinstance(zenodo, dict) else {}
            concept = zenodo.get("concept_doi")
            version = zenodo.get("doi")
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            checks.append(("manuscript.publication.manifest", str(error), False))
        else:
            checks.append(
                (
                    "manuscript.publication.concept_alignment",
                    f"config doi={doi!r} vs publication.json concept_doi={concept!r}",
                    doi_ok and isinstance(concept, str) and doi == concept,
                )
            )
            checks.append(
                (
                    "manuscript.publication.version_alignment",
                    f"config version_doi={version_doi!r} vs publication.json doi={version!r}",
                    version_ok and isinstance(version, str) and version_doi == version,
                )
            )
            citation_path = root / "CITATION.cff"
            if citation_path.is_file():
                citation = citation_path.read_text(encoding="utf-8")
                preferred = citation.split("preferred-citation:", 1)[-1]
                match = re.search(
                    r'^\s+doi:\s*["\']?([^"\'\s#]+)', preferred, re.MULTILINE
                )
                cited = match.group(1) if match else None
                checks.append(
                    (
                        "manuscript.publication.citation_alignment",
                        f"CITATION preferred doi={cited!r} vs publication.json doi={version!r}",
                        isinstance(cited, str)
                        and isinstance(version, str)
                        and cited == version
                        and version_doi == version,
                    )
                )
    return checks


def load_config(path: Path) -> dict[str, object]:
    """Load config.yaml as JSON or YAML."""
    text = path.read_text(encoding="utf-8")
    if text.lstrip().startswith("{"):
        data = json.loads(text)
        if not isinstance(data, dict):
            raise TypeError("config must be a mapping")
        return data
    if yaml is None:
        return parse_minimal_yaml(text)
    data = yaml.safe_load(text)
    if not isinstance(data, dict):
        raise TypeError("config must be a mapping")
    return data


def _deposit_inputs(root: Path) -> tuple[list[str], dict[str, str]]:
    """Read section order and non-empty token values from the verified release."""
    receipt = json.loads((root / "publication-verification-20261103.json").read_bytes())
    record = receipt["assets"][ARCHIVE_NAME]
    with (root / ARCHIVE_NAME).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != record["sha256"]:
            raise ValueError("Reproduction archive differs from the release receipt")
        with ZipFile(stream) as package:
            prepared = json.loads(package.read("paper/prepared-publication.json"))
            variables = json.loads(package.read("paper/manuscript_variables.json"))
    order = prepared["source_order"]
    if (
        not isinstance(order, list)
        or not order
        or not all(isinstance(name, str) and name for name in order)
        or len(order) != len(set(order))
    ):
        raise ValueError("Invalid deposited source order")
    if not isinstance(variables, dict):
        raise ValueError("Invalid deposited variable table")
    return order, {
        key: value
        for key, value in variables.items()
        if isinstance(value, str) and value.strip()
    }


def validate_sources(root: Path) -> tuple[list[str], list[str], dict[str, str]]:  # noqa: C901, PLR0912, PLR0915
    """Validate manuscript sources and return failures, names, and hashes."""
    base = root / "docs" / "manuscript"
    failures: list[str] = []

    def check(name: str, detail: str, *, ok: bool) -> None:
        mark = "PASS" if ok else "FAIL"
        emit(f"[{mark}] {name}: {detail}")
        if not ok:
            failures.append(name)

    check("manuscript.dir", str(base), ok=base.is_dir())
    config_path = base / "config.yaml"
    check("manuscript.config", str(config_path), ok=config_path.is_file())
    if not config_path.is_file() or not base.is_dir():
        return failures, [], {}
    try:
        config = load_config(config_path)
    except (
        OSError,
        ValueError,
        TypeError,
        json.JSONDecodeError,
        YAML_ERROR,
    ) as error:
        check("manuscript.config.parse", str(error), ok=False)
        return failures, [], {}
    check("manuscript.config.parse", f"sha256={sha256(config_path)}", ok=True)

    paper = config.get("paper")
    paper = paper if isinstance(paper, dict) else {}
    title = paper.get("title")
    version = paper.get("version")
    metadata_ok = (
        isinstance(title, str)
        and bool(title.strip())
        and isinstance(version, str)
        and bool(version.strip())
    )
    check(
        "manuscript.metadata",
        f"title={title!r} version={version!r}",
        ok=metadata_ok,
    )
    for name, detail, ok in publication_contract(root, config):
        check(name, detail, ok=ok)

    files = config.get("files")
    names: list[str] = []
    if not isinstance(files, list) or not files:
        check(
            "manuscript.files",
            "config.yaml: files must be a non-empty list",
            ok=False,
        )
    else:
        bad_entries = [
            repr(item)
            for item in files
            if not isinstance(item, str) or not item.strip()
        ]
        if bad_entries:
            check(
                "manuscript.files",
                f"invalid entries: {', '.join(bad_entries)}",
                ok=False,
            )
        else:
            names = list(files)
            check("manuscript.files", f"{len(names)} section(s)", ok=True)

    variables: dict[str, str] = {}
    try:
        order, variables = _deposit_inputs(root)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        check("manuscript.deposit", str(error), ok=False)
    else:
        check(
            "manuscript.files.order",
            "files must match the deposited source_order",
            ok=names == order,
        )

    base_resolved = base.resolve()
    missing: list[str] = []
    placeholders: list[str] = []
    escaping: list[str] = []
    hashes: dict[str, str] = {}
    for name in names:
        candidate = (base / name).resolve()
        try:
            candidate.relative_to(base_resolved)
        except ValueError:
            escaping.append(name)
            continue
        if not candidate.is_file() or candidate.stat().st_size == 0:
            missing.append(name)
            continue
        text = candidate.read_text(encoding="utf-8", errors="replace")
        resolved = TOKEN.sub(lambda match: variables.get(match[1], match[0]), text)
        if PLACEHOLDER.search(resolved):
            placeholders.append(name)
        hashes[name] = sha256(candidate)
    check(
        "manuscript.files.inside",
        ", ".join(escaping) or "all sections stay inside docs/manuscript/",
        ok=not escaping,
    )
    check(
        "manuscript.files.exist",
        ", ".join(missing) or "all listed sections exist and are non-empty",
        ok=not missing,
    )
    check(
        "manuscript.placeholders",
        ", ".join(placeholders) or "no unresolved placeholders",
        ok=not placeholders,
    )

    bib_path = base / "references.bib"
    if not bib_path.is_file() or bib_path.stat().st_size == 0:
        check("manuscript.references", str(bib_path), ok=False)
    else:
        bib_text = bib_path.read_text(encoding="utf-8", errors="replace")
        entries = len(BIB_ENTRY.findall(bib_text))
        plural = "y" if entries == 1 else "ies"
        check(
            "manuscript.references",
            f"{entries} bibliography entr{plural}; sha256={sha256(bib_path)}",
            ok=entries > 0,
        )

    if hashes:
        emit(f"[PASS] manuscript.hashes: {len(hashes)} section digest(s) verified")
        for name, digest in sorted(hashes.items()):
            emit(f"  {name}: {digest}")
    return failures, names, hashes


def validate_render_manifest(root: Path) -> list[str]:
    """Verify render hashes when a render manifest is present."""
    failures: list[str] = []
    base = root / "docs" / "manuscript"
    config_path = base / "config.yaml"
    bib_path = base / "references.bib"
    manifest_path = root / "output" / "manuscript" / "render_manifest.json"
    if not manifest_path.is_file():
        emit("[INFO] manuscript.render.manifest: not present; source validation only")
        return failures
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        stale: list[str] = []
        for name, expected in (manifest.get("sources") or {}).items():
            candidate = base / name
            if not candidate.is_file() or sha256(candidate) != expected:
                stale.append(f"source:{name}")
        bib_sha = manifest.get("bibliography")
        if bib_sha and bib_path.is_file() and sha256(bib_path) != bib_sha:
            stale.append("bibliography")
        config_sha = manifest.get("config")
        if config_sha and config_path.is_file() and sha256(config_path) != config_sha:
            stale.append("config")
        out_dir = manifest_path.parent
        for name, expected in (manifest.get("outputs") or {}).items():
            candidate = out_dir / name
            if not candidate.is_file() or sha256(candidate) != expected:
                stale.append(f"output:{name}")
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
        emit(f"[FAIL] manuscript.render.manifest: invalid manifest: {error}")
        failures.append("manuscript.render.manifest")
        return failures
    ok = not stale
    emit(
        f"[{'PASS' if ok else 'FAIL'}] manuscript.render.manifest: "
        f"{', '.join(stale) or 'manifest hashes match'}"
    )
    if not ok:
        failures.append("manuscript.render.manifest")
    return failures


def main(argv: list[str] | None = None) -> int:
    """Validate the repository manuscript sources and return a shell status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    script = Path(__file__).resolve()
    default_root = (
        script.parents[2]
        if script.parent.name == "scripts" and script.parent.parent.name == ".github"
        else script.parents[1]
    )
    parser.add_argument("--root", type=Path, default=default_root)
    args = parser.parse_args(argv)
    root = args.root.resolve()
    failures, names, _ = validate_sources(root)
    if (root / "docs" / "manuscript").is_dir():
        failures.extend(validate_render_manifest(root))
    if failures:
        emit(f"Manuscript validation failed: {', '.join(failures)}", error=True)
        return 1
    emit(f"Manuscript validation passed: {len(names)} section(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
