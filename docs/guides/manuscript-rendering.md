# Manuscript rendering

Manuscript sources live in `docs/manuscript/`:

- `config.yaml` — paper metadata (`paper.title`, `paper.version`, `authors`, `files`)
- `references.bib` — bibliography
- sections listed in `files`
- `figures/` — figure assets or registry

Run `python .github/scripts/check_manuscript.py --root .` from the repository
root with Python 3.11 or newer. The check compares `files` with the published
archive's section order, hashes every section and checks quantitative tokens
against the verified deposited variable table. An unknown or empty substitution
or a remaining placeholder fails validation. The original sources stay intact.

Follow the [reader build](../paper-reproduction.md#build-a-reader-copy-with-the-current-template-pin)
for strict hydration and native rendering in a fresh output directory.
The [reproducibility guide](../manuscript/08_reproducibility.md) covers
separately authorized analytical regeneration and its evidence requirements.
