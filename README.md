# AgentForge

[![AgentForge CI](https://github.com/bayush114/agentforge/actions/workflows/ci.yml/badge.svg)](https://github.com/bayush114/agentforge/actions/workflows/ci.yml)

A local coding agent for small Python repairs on Apple silicon. Choose a tracked file and its tests. Qwen reads those inputs, proposes a plan and an exact edit, and gets a limited number of retries. You review the diff before the candidate runs and again before it can change your checkout.

**Example from a real local run** · Two tests caught a batch counter dropping the last partial batch. The model proposed this one-line fix. All four cases passed, including an input too large for exact floating-point division.

```diff
 def batches(count, size):
     """Number of batches needed to process count items."""
-    return count // size
+    return (count + size - 1) // size
```

## Try the demo

Use an Apple silicon Mac with Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.13 and `/usr/bin/sandbox-exec`. The tested environment used a framework installation of Python 3.13.16. Allow space for the 4.3 GB weights, Python dependencies and caches.

```sh
git clone https://github.com/bayush114/agentforge.git
cd agentforge
uv venv --python 3.13 .venv
uv pip sync requirements-mac.lock
.venv/bin/python -m agentforge download
.venv/bin/python -m agentforge demo
```

Installation and the initial public model download need the internet. Inference uses a pinned, cached MLX snapshot with no server, API key or paid fallback. The demo automatically approves only its fixed disposable repository. Look for `Outcome: applied` and inspect the printed run directory. The temporary checkout is discarded. Generation can vary by runtime and hardware.

## Use a personal repository

Launch from this trusted AgentForge checkout. Pass the root of a personal Git repository you trust and paths relative to that root. For example, if the project has a module called `labels.py` and tests in `test_labels.py`, run

```sh
.venv/bin/python -m agentforge run ~/code/my-project \
  --edit labels.py --test test_labels.py \
  --task "Remove duplicate string labels in first-seen order. Preserve case and leave inputs unchanged." \
  --attempts 2
```

- Repeat `--test` for more unittest files. Include imported modules with `--context path.py`. Use standard-library-only tests. The runner copies only selected files and omits site packages.
- Selected files must match HEAD and the index. Use ordinary relative Python file names, UTF-8 and LF endings with a final newline. The limit is 12 files and 20,000 bytes total. Links are refused. Unrelated work stays outside the test copy.
- Type `yes` to run the baseline, then to test each reviewed proposal. Only a passing patch is offered for application. Declining that last prompt leaves a tested patch for later review. Applying changes one file without staging, committing or pushing.
- A rejected response or failed candidate uses one attempt. The default is two, with a maximum of three. Exhaustion leaves the source untouched. A refused test stops the run.
- Each private directory under `~/.agentforge/runs/` contains `events.jsonl`, a diff for each valid proposal and `verified.diff` if tests passed. Keep logs private. They can contain source fragments, paths and model output. Never put secrets in tasks or selected files.

## Architecture

```mermaid
flowchart TD
  G[Explicit Git inputs] --> B[Approve baseline tests]
  B --> M[Local MLX plan and edit]
  M --> V{Exact match and valid Python?}
  V -->|No| R{Retry budget left?}
  V -->|Yes| D[Review diff and approve test]
  D --> S[Disposable macOS test process]
  S -->|Failed| R
  R -->|Yes, include feedback| M
  R -->|No| X[Stop without applying]
  S -->|Passed| P[Save verified diff]
  P -->|Approved| A[Recheck inputs and git apply]
  P -->|Declined| X
  D -.-> J[Private run journal and diffs]
  S -.-> J
  A -.-> J
```

See [design, model choice and trust boundaries](docs/architecture.md) and [validation evidence](docs/validation.md).

## Test the controller

```sh
python3.13 -m unittest discover -s tests -v
```

The suite needs only Python and Git. CI runs on Ubuntu and macOS with scripted model responses. The macOS job also starts real sandboxed processes. CI never downloads model weights. Use the demo for a live inference check. To exercise a forced first failure followed by one real model retry on the fixed synthetic task, run

```sh
AGENTFORGE_LIVE=1 .venv/bin/python -m unittest discover -s tests -p test_live.py
```

## Scope

One edit per proposal, one editable file and Python unittest today. No arbitrary shell tool, background service or autonomous Git writes beyond an approved working-tree patch. Run your full project suite separately. The test sandbox reduces access but cannot establish the correctness or safety of generated code. Do not point this at untrusted repositories, work material or personal records.
