# Validation record

## Local inference

Apple M5, 24 GiB, Python 3.13.16, MLX 0.33.0 and MLX LM 0.32.2. Both tasks used synthetic repositories and the pinned 7B model with local Metal inference.

| Task | Baseline | Candidate | Final approval |
| --- | --- | --- | --- |
| Batch counter, including exact arithmetic for a very large count | 2 failures in 4 | 4 passed | Applied only to disposable checkout |
| Deduplicate labels in first-seen order without mutating the input | 2 failures in 3 | 3 passed | Declined, clean checkout and successful Git patch check |

The first development run exhausted two attempts with misindented edits involving floating-point division. The controller now compiles proposals and the prompt favors minimal expression edits and exact arithmetic. A subsequent batch run finished in 8.15 seconds on the development Mac. That is one observation, not a latency guarantee.

Reproduce the batch case using the README demo. The label case exercised the interactive CLI in a fresh clone. The original expression was `sorted(set(labels))`. The proposed replacement was `list(dict.fromkeys(labels))`. Cases covered empty input, differently cased strings, duplicates, preserved order and unchanged input.

## Deterministic checks

[GitHub Actions run 51862434742](https://github.com/bayush114/agentforge/actions/runs/51862434742) passed on macOS 15 and Ubuntu 24.04 at `9d984257d880ab451c05f685db0e519456dae954`. The Mac suite passed 16 tests locally. Four sandbox-specific tests are skipped on Linux.

The retry integration case injects an incorrect response followed by a valid response, then uses real Git and sandboxed Python tests. The successful live runs solved their tasks on the first proposal after prompt revision. No hosted model or user repository is needed in CI.

## Live retry with a seeded failure

The optional `test_live.py` check injects one deliberately incorrect edit, `count // size + 1`. It fails both empty and exact batches. The test checks that real assertion failures reach the second request, then calls the local MLX model once. On the development Mac, Qwen proposed `(count + size - 1) // size`, passed all four cases and applied the change in the temporary repository. The check took 10.52 seconds. The first proposal is a fixture, not a model generation. CI skips this check by default.
