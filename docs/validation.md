# Validation and model selection

## Milestone 4

Read the [v1 reliability report](../benchmarks/reliability.md) for the frozen ten-case evaluation, previous failure investigations, reproducible commands and remaining limitations.

## Milestone 3

See the [12-case portfolio benchmark](../benchmarks/README.md) for the current controller, evaluation method and limitations. The measurements below describe the earlier release.

## Milestone 2

The local benchmark used an Apple M5 with 24 GiB unified memory, macOS 27.2.1, Python 3.13.16, MLX 0.33.0, MLX LM 0.32.2 and Node 26.13.1. Each checkpoint was loaded from disk in a separate process for each task. The same two synthetic repositories, instructions, test files, greedy decoding and two-proposal limit were used. No paid service was called.

| 4-bit MLX checkpoint | Python | TypeScript | Solved | Max MLX peak | Max host RSS |
| --- | --- | --- | ---: | ---: | ---: |
| [Qwen2.5-Coder 7B](https://huggingface.co/mlx-community/Qwen2.5-Coder-7B-Instruct-4bit) | Exhausted, 17.06 s | Exhausted, 20.75 s | 0/2 | 4.75 GiB | 3.36 GiB |
| [Qwen2.5-Coder 14B](https://huggingface.co/mlx-community/Qwen2.5-Coder-14B-Instruct-4bit) | Exhausted, 29.87 s | Passed, 31.24 s | 1/2 | 8.56 GiB | 4.99 GiB |
| [Qwen3.5 9B](https://huggingface.co/mlx-community/Qwen3.5-9B-4bit) | Passed, 25.58 s | Passed, 16.81 s | 2/2 | 5.85 GiB | 5.13 GiB |

**Decision.** Use 9B by default. It passed both tasks with less peak MLX allocation than 14B. These are single observations on two fixtures. They cannot establish general model quality, latency or an expected success rate.

Times include local load, fixture creation, generation, tests and any application, excluding initial downloads and human review. MLX peak is the process allocator high-water mark from `mx.get_peak_memory()`. Host RSS is the Python parent process maximum resident size on macOS. These overlap on unified memory and should not be added. Neither measures total device pressure. [Raw measurements](measurements.json) also list generation times and separate seeded runs.

### Tasks and failure analysis

- **Python shipping quotes.** Four of seven pytest cases failed initially. One module computes carton counts with integer arithmetic. Another applies an inclusive shipping threshold. The 7B and 14B runs failed the threshold cases. The 9B model first bypassed the shared helper. A large integer test still failed, so it received that failure and corrected both modules on the second attempt. Seven tests passed.
- **TypeScript tag index.** Three of four Node tests failed initially. The task required trimming, lowercasing, deduplication and original order. The 7B run retained sorting. The 14B and 9B runs fixed both files on their first proposals. Strict compilation and all four tests passed.
- **Forced failure.** An injected first edit returned an empty tag. The 9B model received the failed tests, repaired both TypeScript modules and passed in 17.20 seconds overall. The 14B model also recovered in TypeScript, but failed the seeded Python case. These are separate trials with one actual model attempt.
- **Terminal exercise.** An early rephrased shipping task exhausted its budget, and an initial read-only answer misstated the boundary. After adding dependency ordering, function ownership hints and clearer debugging instructions, the assistant explained the comparison correctly. A natural-language task with no file flags located both sources and the pytest suite. The first patch failed, the second passed all seven tests. Explicit application followed by approved undo restored a clean checkout. The original single-file demo also passed with 9B.

A pass requires two files changed and the supplied tests green. The suite is deliberately small. Code quality outside those tests still requires review. No raw model transcripts or repository data are published.

### Reproduce

Use the [setup instructions](../README.md#install). The benchmark uses the pinned revisions in `agentforge/model.py`. Install the optional 7B and 14B weights only if needed. Run models sequentially.

```sh
for model in 7b 14b 9b; do
  ./forge download --model "$model"
  .venv/bin/python -m agentforge.benchmark "$model" pytest
  .venv/bin/python -m agentforge.benchmark "$model" node
done
.venv/bin/python -m agentforge.benchmark 9b node --seed
```

Each process prints a METRICS record and exits nonzero on an unsolved task. The comparison used commit `1036fc682cf29a5924767045797195e104b9fd6c`. Later changes trimmed compiler libraries and reject repeated failed patches before rerunning tests, so current timings may differ. The standalone model comparison uses fixed file lists to control context. The interactive trial exercised discovery separately.

### Continuous integration

The first Intel macOS CI run failed three TypeScript checks. Limiting standard libraries to ES2022 reduced compiler work without changing the sandbox time limits. [The next run](https://github.com/bayush114/agentforge/actions/runs/51868286393) passed on Ubuntu and Intel macOS. The latter ran 30 checks and skipped the live-model test. The suite now includes additional cases for duplicate patches, dependency order and bounded follow-ups. CI does not download model weights. The opt-in original recovery test runs with `AGENTFORGE_LIVE=1 .venv/bin/python -m unittest discover -s tests -p test_live.py`.

## Milestone 1 archive

The following historical results used Qwen2.5-Coder 7B.

### Local inference

Apple M5, 24 GiB, Python 3.13.16, MLX 0.33.0 and MLX LM 0.32.2. Both tasks used synthetic repositories and the pinned 7B model with local Metal inference.

| Task | Baseline | Candidate | Final approval |
| --- | --- | --- | --- |
| Batch counter, including exact arithmetic for a very large count | 2 failures in 4 | 4 passed | Applied only to disposable checkout |
| Deduplicate labels in first-seen order without mutating the input | 2 failures in 3 | 3 passed | Declined, clean checkout and successful Git patch check |

The first development run exhausted two attempts with misindented edits involving floating-point division. The controller now compiles proposals and the prompt favors minimal expression edits and exact arithmetic. A subsequent batch run finished in 8.15 seconds on the development Mac. That is one observation, not a latency guarantee.

Reproduce the batch case using the README demo. The label case exercised the interactive CLI in a fresh clone. The original expression was `sorted(set(labels))`. The proposed replacement was `list(dict.fromkeys(labels))`. Cases covered empty input, differently cased strings, duplicates, preserved order and unchanged input.

### Deterministic checks

[GitHub Actions run 51862434742](https://github.com/bayush114/agentforge/actions/runs/51862434742) passed on macOS 15 and Ubuntu 24.04 at `9d984257d880ab451c05f685db0e519456dae954`. The Mac suite passed 16 tests locally. Four sandbox-specific tests are skipped on Linux.

The retry integration case injects an incorrect response followed by a valid response, then uses real Git and sandboxed Python tests. The successful live runs solved their tasks on the first proposal after prompt revision. No hosted model or user repository is needed in CI.

### Live retry with a seeded failure

The optional `test_live.py` check injects one deliberately incorrect edit, `count // size + 1`. It fails both empty and exact batches. The test checks that real assertion failures reach the second request, then calls the local MLX model once. On the development Mac, Qwen proposed `(count + size - 1) // size`, passed all four cases and applied the change in the temporary repository. The check took 10.52 seconds. The first proposal is a fixture, not a model generation. CI skips this check by default.
