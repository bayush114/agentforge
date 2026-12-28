# Expanded Mac model and tool study

The [inputs](questions.json) and [grading criteria](rubric.json) were frozen before any model response. SHA-256 digests are `c33d33ef66f039f41a6c088846445b5571f7cc9daf5835b4a6231d24ca32cdd8` and `f601a807e56d5fef8c09d2fbe83da4b44c3f8f28883cdf1d6ef974a1136344bc`. Only the input is supplied to inference. Model-only requests include the source text and each model's own finished replies in the same conversation. The coding checks use separate, in-memory synthetic inputs. Python is interpreted by the project's bounded subset and SQLite runs under the existing query authorizer.

Use an Apple Silicon Mac, the installed signed AgentForge 2.4.1 release and its pinned b13723 libraries. Review the licenses before fetching the [pinned artifacts](artifacts.json). Download only the files for this study. Verify the byte count and SHA-256 before using any file. No global tool installation is required. Do not stage a trial in the installed AgentForge app or runtime.

## Stage and run one candidate

Create a private temporary assets directory with the verified model under the filename specified in the lock. For LiteRT-LM, unpack only the verified Apple Silicon API wheel into `lite-vendor`. GPU inference specifies the read-only `:nocache` option and the model's documented demand-paged embeddings, with a 6,144-token engine context.

For GGUF, stage the pinned b13723 libraries in `gguf-engine/llama-b13723`. Rebuild the existing [bridge](../../pilot/inference.cpp) in the disposable assets directory using the pinned [headers](../../pilot/native.lock.json) and the same compiler and linker settings as [setup_native.py](../../pilot/setup_native.py). Change only the staged copy's `opts.n_gpu_layers = -1;` to `opts.n_gpu_layers = cpu_experts ? 24 : 28;`. Sign the resulting `gguf-engine/inference.dylib` locally. Inkling uses CPU-mapped expert tensors. Its pinned template uses Transformers training-mask tags. The adapter preserves their whitespace and body with a Jinja pass-through block for inference. Both GGUF trials reuse the compact 6,144-token Q8 cache profile. These profiles favor admission headroom. They are not estimates of maximum model throughput.

```sh
study="$PWD/benchmarks/expanded-mac"
installed="$HOME/Applications/AgentForge.app"
python3 -BI "$study/run.py" "$installed" > baseline.jsonl 2> baseline.stats

bash "$study/stage_trial.sh" qwen4 /absolute/path/to/verified-assets /absolute/path/to/new/Trial.app
python3 -BI "$study/run.py" /absolute/path/to/new/Trial.app --screen > screen.jsonl 2> screen.stats
# Continue only if the visible answer is plausible and the Mac remains healthy.
python3 -BI "$study/run.py" /absolute/path/to/new/Trial.app > candidate.jsonl 2> candidate.stats
python3 -BI "$study/behavior.py" baseline.jsonl
python3 -BI "$study/behavior.py" candidate.jsonl
```

Pass `--worker-stderr /absolute/path/to/new/private.log` to capture raw native startup diagnostics during a screen. Keep that file private. Use one model process at a time. Screen Qwen4, Qwen3.8 and Inkling independently. An admission failure stops that profile. Check normal host memory pressure and unload the last worker before staging the next. The installed worker profile is used unchanged. It denies reads outside approved paths, writes, network and subprocesses. The supervisor uses the existing 120-second per-turn deadline, 1,536-token generation cap and 512 MiB swap-growth cutoff. Record incomplete cases without assigning a quality score to an unadmitted model. Use the same prompts for paired runs and report differences in tokenizer, reasoning and cache settings. A file size is not a memory measurement.

The LiteRT path buffers typed responses so only final assistant text is logged. Its reported first visible text is the buffered result time. GGUF providers emit filtered final text as tokens arrive. The output format and the restricted behavior checks are separate. No unrestricted Python, repository commands or real database access is permitted in the model trial.

## Tool test boundary

The OpenCode probe supplies a disposable Git checkout, an explicit read-only policy, a temporary account-free home and a temporary authenticated localhost model server. That server uses the verified existing GPT-OSS weights and a conservative partial offload. The macOS sandbox restricts the client to the one chosen localhost endpoint, blocks remote socket access and denies writes to the fixture. The probe keeps only final text and tool names. It terminates both processes at completion or a guard stop. No persistent runner or network listener is installed.

The Aider fallback uses a temporary Python 3.12 environment with the pinned Aider wheel. Its one-request server translates the prompt to the installed AgentForge sandboxed GPT-OSS worker. It accepts authenticated loopback requests only. The reporter checks for a completed final model reply and a successful client exit, and reports whether the source manifest changed. Aider's ask mode attaches the fixture files read-only, without a repo map, commands or edits. Recreate the two-file fixture from the `trace` input in a new private directory:

```sh
fixture=$(mktemp -d)
python3 - "$study/questions.json" "$fixture" <<'PY'
import json
import sys
from pathlib import Path

questions, root = map(Path, sys.argv[1:])
trace = next(turn for turn in json.loads(questions.read_text()) if turn["id"] == "trace")
for name, text in trace["files"].items():
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
PY
git -C "$fixture" init -q
python3 -BI "$study/aider_worker_probe.py" /absolute/path/to/aider-venv/bin/python "$fixture" "$fixture-scratch"
```

For a GUI trial use the separately verified LM Studio package in a private staging directory. Verify its Apple signature and Gatekeeper approval before launch. Use an isolated profile, sandboxed networking, a synthetic attachment and the cached weight artifact if an offline-compatible runtime can load it. Document separately what the actual GUI completed, what the CLI completed and what could not be exercised.
