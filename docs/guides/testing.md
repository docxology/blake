# Testing

Tests live under `tests/` and run with:

```bash
python -m pytest -q
```

The full source gate needs the locked optional stack and, for some modules, the
retained private `blake_data/` or `analysis_output/` fixtures; those
capabilities and fixtures are intentionally absent from a clean public checkout.

## Hosted offline profile

`.github/workflows/ci.yml` runs the bounded offline profile: locked `uv sync`
(`--extra full --extra dev --extra recovery`), the explicit fixture-independent
module list in `.github/scripts/ci_source_only_tests.txt` with pytest's
configured coverage addopts overridden (`-o addopts=''`), local documentation
link and release-metadata contract checks (`.github/scripts/check_docs.py`),
manuscript source/config checks (`.github/scripts/check_manuscript.py`), an
installed-wheel smoke outside the checkout, and a quick bundled-fixture corpus
followed by `blake corpus public-release-preflight` that must report `ready`.
Live acquisition remains opt-in and is never used by CI. Keep tests
deterministic, offline, and based on real files or crafted temporary fixtures.
