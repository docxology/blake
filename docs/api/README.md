# Blake interfaces

Choose the contract for the surface you use. The [installation profiles](../README.md#installation-profiles)
identify which optional dependencies each surface needs.

| Surface | Documentation | Implementation |
| --- | --- | --- |
| Corpus workflow and data models | [Corpus API and models](../api-reference.md#blakecorpus), [configuration](../configuration.md) | [Package exports](../../blake/__init__.py) |
| Portable methods and controlled application inputs | [Shared methods](../shared-methods.md), [application contract](../applications.md) | [Methods package](../../blake/methods/), [studies](../../blake/studies.py) |
| Analysis, visualization and exports | [Analysis and visualization](../api-reference.md#analysis-and-visualization), [exports](../api-reference.md#export) | [Analysis package](../../blake/analysis/), [export package](../../blake/export/) |
| Corpus CLI | [CLI reference](../api-reference.md#corpus-cli) | [Package entry points](../../pyproject.toml) |
| HTTP service | [HTTP API and errors](../api-reference.md#http-api-and-errors) | [HTTP service](../../blake/export/api.py) |
| Read-only access to retained local evidence | [Text search](../text-search.md), [saved-run membership](../run-membership.md) | [Text search CLI](../../blake/text_search/cli.py), [membership audit](../../scripts/audit_manuscript_membership.py) |

Application-specific search terms, labels and interpretation stay with the
calling application. See the [verification guide](../verification.md) for the
exact source, installed-wheel, and runtime scopes behind the documented
interfaces.
