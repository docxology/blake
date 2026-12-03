# Maintaining Blake method contracts

Keep the focused notes aligned with the public methods and their validation
rules. Use the shared contract for API and application ownership questions.
[Method index](README.md) · [Shared methods](../shared-methods.md) ·
[Application integration](../applications.md)

| Method | Implementation | Verification |
| --- | --- | --- |
| Grouped composition | [Composition API](../../blake/methods/composition.py) | [Composition tests](../../tests/test_methods_composition.py) |
| Interval support | [Interval API](../../blake/methods/intervals.py) | [Interval tests](../../tests/test_methods_intervals.py) · [Interval oracles](../../tests/test_methods_intervals_oracles.py) |
| Review workload and blank batches | [Workload planning](../../blake/methods/review_planning.py) · [Batch validation](../../blake/methods/review_batches.py) | [Planning tests](../../tests/test_methods_review_planning.py) · [Batch tests](../../tests/test_methods_review_batches.py) |
| Installed Git provenance | [Installation verifier](../../blake/methods/installed.py) | [Installation tests](../../tests/test_methods_installed.py) · [Metadata tests](../../tests/test_methods_installed_metadata.py) |

State the caller’s category policy, coordinate frame, source selection, or Git
pin where it affects the result. Keep counts and support scoped to those inputs.
Applications supply domain terms and record reviewer decisions. Preserve source
attribution and the input identities attached to earlier receipts. [Evidence
and authoring conventions](../style-guide.md) · [Verification scope](../verification.md)
