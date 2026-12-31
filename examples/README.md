# Blake Examples

Example scripts demonstrating Blake package usage.

## Basic Usage

```bash
uv run python examples/basic_usage.py
```

```python
from blake import BlakeCorpus

blake = BlakeCorpus()
works = await blake.download_all()
```

## Examples

| Script | Description |
|--------|-------------|
| `basic_usage.py` | Core API demonstration |
| `advanced_analysis.py` | NLP and visual analysis |
| `download_all.py` | Download all works |
| `blake_interactive.py` | Terminal interface |
| `project_b_demo.py` | Visualization demo |

## Local visualizations

Run `uv run python examples/project_b_demo.py` from the repository root
with the full dependency profile. The script reads local works from
`blake_data/` and does not download any works. Without local records it
prints the catalog and reports that no payloads were created.

With a local corpus, the script builds visualization, dashboard and report
payloads in memory. It names registered types the configuration model does
not support and leaves them out of the count. No plots are saved.
For visualization payloads alone, call `await demo_specific_visualizations()`
from an async function.

## Interactive Mode

```bash
# Launch interactive terminal
uv run python examples/blake_interactive.py
```

Features:
- Work browsing
- Download management
- Analysis tools
- Search interface
- Export options
