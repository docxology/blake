# ruff: noqa: INP001
"""Check local documentation links and release metadata contracts offline.

Uses only the Python standard library. Generated manuscript figure targets
under `../../output/figures/` and `../../output/cover/` are produced from
retained private evidence and are not expected in a source-only checkout.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

LINK = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_CODE = re.compile(r"`[^`\n]*`")
FENCE = re.compile(r"^\s*(```|~~~)")
GENERATED_MANUSCRIPT_TARGET = re.compile(r"^\.\./\.\./output/(?:figures|cover)/")
REQUIRED_FILES = (
    "README.md",
    "LICENSE",
    "CITATION.cff",
    "CHANGELOG.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "pyproject.toml",
    "compliance_profile.yaml",
    "docs/README.md",
    "docs/documentation-index.md",
    "docs/verification.md",
    "docs/manuscript/README.md",
    "docs/manuscript/MANUSCRIPT_STATUS.md",
    "docs/manuscript/config.yaml",
    "docs/manuscript/references.bib",
)


def emit(message: str, *, error: bool = False) -> None:
    """Write one status line to stdout or stderr."""
    (sys.stderr if error else sys.stdout).write(message + "\n")


def tracked_markdown(root: Path) -> list[Path]:
    """Return Git-tracked Markdown files, or a filesystem fallback outside Git."""
    try:
        names = subprocess.run(
            ["git", "-C", str(root), "ls-files", "--", "*.md"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.splitlines()
        return [root / name for name in names if name]
    except (OSError, subprocess.CalledProcessError):
        ignored = {".git", ".venv", "blake_data", "analysis_output", "output", "htmlcov"}
        return [
            path
            for path in root.rglob("*.md")
            if not any(part in ignored for part in path.relative_to(root).parts)
        ]


def markdown_links(text: str) -> list[str]:
    """Extract inline link targets outside fenced and inline code."""
    targets: list[str] = []
    in_fence = False
    for line in text.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = INLINE_CODE.sub("", line)
        targets.extend(match.group(1) for match in LINK.finditer(cleaned))
    return targets


def validate_links(root: Path) -> list[str]:
    """Return broken local Markdown link descriptions."""
    failures: list[str] = []
    pinned = (root / "docs" / "manuscript").resolve()
    for path in tracked_markdown(root):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        for target in markdown_links(path.read_text(encoding="utf-8", errors="replace")):
            if target.startswith(("http://", "https://", "mailto:", "tel:", "data:", "#")):
                continue
            if any(char in target for char in "{}<>*"):
                continue
            without_fragment = target.split("#", 1)[0]
            if not without_fragment:
                continue
            if path.resolve().is_relative_to(pinned) and GENERATED_MANUSCRIPT_TARGET.match(
                without_fragment
            ):
                continue
            if without_fragment.startswith("/"):
                destination = root / without_fragment.lstrip("/")
            else:
                destination = path.parent / without_fragment
            if not destination.exists():
                failures.append(f"{relative} -> {target}")
    return failures


def version_from_package(root: Path) -> str | None:
    """Read `__version__` from blake/version.py without importing the package."""
    path = root / "blake" / "version.py"
    if not path.is_file():
        return None
    match = re.search(
        r'^__version__\s*=\s*["\']([^"\']+)["\']',
        path.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    return match.group(1) if match else None


def validate_manifest_contract(root: Path) -> list[str]:
    """Return release metadata and layout contract failures."""
    failures: list[str] = []
    missing = [name for name in REQUIRED_FILES if not (root / name).is_file()]
    if missing:
        failures.append("missing required files: " + ", ".join(missing))

    version = version_from_package(root)
    if not version:
        failures.append("cannot read __version__ from blake/version.py")
        return failures

    pyproject_path = root / "pyproject.toml"
    try:
        project = tomllib.loads(pyproject_path.read_text(encoding="utf-8")).get("project", {})
    except (OSError, tomllib.TOMLDecodeError) as error:
        failures.append(f"pyproject.toml unreadable: {error}")
        project = {}
    static_version = project.get("version")
    dynamic = project.get("dynamic", [])
    if static_version is not None and "version" in dynamic:
        failures.append("pyproject.toml defines both project.version and dynamic=['version']")
    if static_version is not None and static_version != version:
        failures.append(f"pyproject.toml version {static_version!r} != {version!r}")
    if static_version is None and "version" not in dynamic:
        failures.append("pyproject.toml has neither static nor dynamic version")
    hatch = (
        tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
        .get("tool", {})
        .get("hatch", {})
        .get("version", {})
        if pyproject_path.is_file()
        else {}
    )
    if static_version is None and hatch.get("path") != "blake/version.py":
        failures.append("dynamic hatch version must read blake/version.py")

    citation = root / "CITATION.cff"
    if citation.is_file():
        match = re.search(
            r'^version:\s*["\']?([^"\'\s#]+)',
            citation.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if not match or match.group(1) != version:
            failures.append(f"CITATION.cff version differs from {version!r}")
    codemeta = root / "codemeta.json"
    if codemeta.is_file():
        try:
            if json.loads(codemeta.read_text(encoding="utf-8")).get("version") != version:
                failures.append(f"codemeta.json version differs from {version!r}")
        except json.JSONDecodeError as error:
            failures.append(f"codemeta.json invalid: {error}")
    publication_path = root / "publication.json"
    if publication_path.is_file():
        try:
            publication = json.loads(publication_path.read_text(encoding="utf-8"))
            if publication.get("software_version") != version:
                failures.append(f"publication.json software_version differs from {version!r}")
        except json.JSONDecodeError as error:
            failures.append(f"publication.json invalid: {error}")
    changelog = root / "CHANGELOG.md"
    if changelog.is_file():
        headings = re.findall(
            r"^##\s+\[?([^\]\s]+)\]?", changelog.read_text(encoding="utf-8"), re.MULTILINE
        )
        releases = [value for value in headings if value.lower() != "unreleased"]
        if not releases or releases[0] != version:
            failures.append(
                f"CHANGELOG.md newest release {releases[0] if releases else None!r} != {version!r}"
            )
    return failures


def main(argv: list[str] | None = None) -> int:
    """Run documentation and release-contract checks."""
    script = Path(__file__).resolve()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=script.parents[2])
    args = parser.parse_args(argv)
    root = args.root.resolve()
    link_failures = validate_links(root)
    contract_failures = validate_manifest_contract(root)
    for failure in contract_failures:
        emit(f"[FAIL] docs.contract: {failure}", error=True)
    for failure in link_failures:
        emit(f"[FAIL] docs.link: {failure}", error=True)
    if link_failures or contract_failures:
        emit(
            f"Documentation validation failed: {len(link_failures)} broken link(s), "
            f"{len(contract_failures)} contract failure(s)",
            error=True,
        )
        return 1
    emit("[PASS] docs.links: all local Markdown links resolve")
    emit("[PASS] docs.contract: release metadata and required surfaces agree")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
