# AgentForge

[![AgentForge CI](https://github.com/bayush114/agentforge/actions/workflows/ci.yml/badge.svg)](https://github.com/bayush114/agentforge/actions/workflows/ci.yml)

**[Try the personal Mac pilot](docs/desktop-guide.md) · [Daily engineering pilot](docs/daily-pilot.md)** · [Architecture](docs/desktop-architecture.md) · [No-extra-cost workflow](docs/local-engineering.md) · [Local model study](docs/local-model-study.md) · [Expanded Mac trials](docs/expanded-mac-study.md) · [Mac runtime diagnosis](docs/mac-phase-diagnostics.md) · [Deep Reasoning validation](docs/deep-routing-validation.md) · [Routine reliability study](docs/routine-reliability.md) · [Restricted Python validation](docs/python-constraint-validation.md) · [Scaling trial](docs/scaling-trial.md) · [Phase 3 results](docs/practical-intelligence.md) · [Phase 2 results](docs/reasoning.md) · [Original validation](docs/desktop-validation.md)

Open a native SwiftUI window for local conversation, engineering questions and text attachments without choosing a repository. The read-only pilot keeps its own history and uses a restricted local worker. It can check small examples with SQLite, exact arithmetic, a bounded Python interpreter and a transaction precedence graph. An optional Inkling runtime adds local Deep Reasoning. The existing terminal edition remains available for approved edits.

## Terminal edition

A terminal coding assistant that runs on your Apple silicon Mac. Ask about a repository, plan a change, review a diff or approve a repair across Python or TypeScript files. After setup, the model and test tools run locally. No API key, remote inference or background server is required.

**Start with a question.** In a personal Git repository, launch `forge` and type a request.

```text
forge › Where do we calculate shipping charges?
forge › /symbol quote
forge › /deps pricing.py
forge › /debug Why do partial cartons ship free?
forge › /design How should we add regional tax rules?
forge › /review Check my changes for rounding errors
forge › /edit Fix partial carton rounding and include equality at the free shipping threshold
```

The agent selects relevant sources and tests. You approve the baseline test run, each proposed patch before testing, and the final write. It leaves a verified diff if you decline the write.

[Beginner guide](docs/guide.md) · [Architecture and safety](docs/architecture.md) · [v1 reliability results](benchmarks/reliability.md) · [Portfolio benchmark](benchmarks/README.md) · [Earlier validation](docs/validation.md) · [Desktop inference study](docs/desktop-study.md)

## Install

Use an Apple silicon Mac with Git, [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.13, Node 26, npm and `/usr/bin/sandbox-exec`. Allow space for roughly 6 GB of default model weights plus dependencies and caches. The initial setup needs internet access.

```sh
git clone https://github.com/bayush114/agentforge.git
cd agentforge
uv venv --python 3.13 .venv
uv pip sync requirements-mac.lock
uv pip install --target .pytest-deps -r requirements-test.lock
npm ci --ignore-scripts --no-audit --no-fund
./forge download
./forge demo
```

The demo runs on a fixed disposable repository. To start chat, run `./forge /path/to/personal-repo`. For a shorter command, use a directory already on your PATH and leave any existing command untouched.

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/forge" "$HOME/.local/bin/forge"
forge ~/code/my-project
```

## How an edit works

```mermaid
flowchart TD
  Q[Question or command] --> I[Tracked files and import graph]
  I --> R[Local read-only answer]
  I --> A[Edit scope and baseline approval]
  A --> M[MLX plan and proposed edits]
  M --> V[Validate paths and preview full diff]
  V --> T[Approve sandboxed tests]
  T -->|Failure within retry budget| M
  T -->|Pass| D[Save verified diff]
  D -->|Approve| W[Recheck and apply transaction]
  W --> U[Guarded undo]
  T -.-> L[Private run journal]
  W -.-> L
```

**Qwen3.5 9B 4-bit** is the default. The [v1 evaluation](benchmarks/reliability.md) found that a new prompting strategy lost one of ten cases against the baseline. The release restores the previous default edit prompt. Check answers against the source and cover both positive and negative behaviors with tests. Optional models include the higher-precision `9b-q8`.

Use `/symbol` and `/deps` to check the sources behind an answer. The terminal compares cited locations with the excerpts it supplied. A matching line can still be misinterpreted. Java, SQL and TSX are read-only. Project notes and checkpoints are [opt-in](docs/guide.md#remember-a-project).

## Test the controller

```sh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m agentforge.benchmark 9b pytest
.venv/bin/python -m agentforge.benchmark 9b node --seed
```

GitHub Actions exercises the controller on Linux and the actual sandbox on macOS using scripted responses. Live model checks are opt-in.

## Limits

Use trusted personal projects and non-sensitive inputs. Editing supports up to five clean tracked sources of one language, one exact replacement per file and a combined 512,000-byte snapshot (256,000 bytes per file). The model sees bounded excerpts of large inputs. Tests run against selected files with a fixed toolchain. Arbitrary project scripts, external services, package installation during runs and mixed-language builds are outside this scope. Read-only analysis uses excerpts and can be wrong. Always review the diff and run your project's complete checks before merging.
