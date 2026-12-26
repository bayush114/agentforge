# Engineering reliability trials

[Protocol](protocol.md) · [Inputs](questions.json) · [References](score.py) · [Results](results.json) · [Interpretation](../../docs/reasoning.md)

Use only synthetic material. The dev questions are the four T and six D cases from Phase 1. The new set was fixed before predictions and becomes public regression material here. Future selection should use new questions. The first eight cases intentionally contain explicit inputs for deterministic tools. They are a coverage stratum, not an estimate of how often these tools will help in ordinary chat.

## Reproduce on an Apple silicon Mac

Follow [the desktop setup](../../docs/desktop-guide.md) through installation of both MLX snapshots. Use the pinned environment and Python framework. Close other local inference jobs. Setup needs internet unless all artifacts already exist locally. Review model terms before downloading. The full comparison needs roughly 39 GB of GGUF files in addition to MLX weights, temporary setup space and logs. This comparison directory is separate from the app's runtime. Do not install every model for daily use.

```sh
py="$HOME/Library/Application Support/AgentForge/Runtime/bin/python"
out="$(mktemp -d)"
export FORGE_NATIVE="$out/engine"
"$py" -BI pilot/setup_native.py --output "$FORGE_NATIVE" oss-native gem12 qwen mix
# To reuse a prepared engine instead, set FORGE_NATIVE to its existing path.
run() { "$py" -BI benchmarks/guard.py "$out/$1" "${@:2}"; }
run devmlx 9b
run dev7 7b
run devoss oss-native --modes plain
run compact gem-compact --modes plain
# Full GPT-OSS offload failed pressure admission here. Skip it on 24 GB.
# On a larger test machine the command is run devmetal oss-metal --modes plain
run devq qwen --modes plain
run devmix mix --modes plain
"$py" -BI benchmarks/reliability-2/development.py "$out"/dev*.jsonl
```

The reported measurements include two stopped runs. A missing guard record means a separate supervisor summary was unavailable or the row is a replay. The MLX development rows use per-question samples. The aborted early GPT-OSS process has a nonzero exit despite reaching the end of its question list.

Run one job at a time and check its exit status, `.stats` and host pressure before continuing. Stop on non-normal memory pressure, resource exceptions or crashes. The bridge explicitly frees its resources on normal exit. The original CPU-expert trial predated that fix. Do not try to reproduce a crash with an older bridge. The two GPT-OSS profiles share weights. `oss-native` puts expert tensors on CPU, `oss-metal` lets llama.cpp offload them. Both use a 6,144-token context. The sparse Qwen3.6 candidate uses CPU experts and the same smaller context. Compact Gemma also uses 6,144 with Q8_0 keys and values. The original 10,240-token FP16 cache failed admission. Skip that high-memory variant on a 24 GB laptop. Qwen3.5 GGUF uses 10,240. All use greedy generation with a 1,536-token output budget. GPT-OSS uses low reasoning effort. Other templates request direct answers. No speculative decoding, server or model judge.

The guard launches a network-denied synthetic predictor and checks system pressure and swap growth about every half second. The predictor uses only the task prompts and model inputs. The scoring process is separate. This is a procedural split with publicly inspectable code, not cryptographic isolation or an external study. The desktop app enforces a stricter filesystem and process policy than the measurement harness. The harness's 120-second cutoff is checked between generated tokens, separate from model load. The Mac UI deadline includes startup. A high-water process RSS reading does not capture all shared GPU memory or other processes. A shared guard record on paired modes covers the whole process.

## Selection and scoring

Freeze the selected profile after the development comparison. Use no fresh scores or predictions for selection. In the commands below set `candidate` and `mode` to the [published selection](../../docs/reasoning.md). If a different candidate wins the simple-prompt development trial, compare its specialist prompt before selecting the final mode. Save the decision before opening results. Exact reuse of a baseline file collected earlier is fine.

```sh
run paired "$candidate" --modes pilot
"$py" -BI benchmarks/reliability-2/development.py "$out/paired.jsonl"
run freshbase 9b --split fresh --modes pilot
run freshmodel "$candidate" --split fresh --modes "$mode"
suite=benchmarks/reliability-2
"$py" -BI "$suite/combine.py" "$out/freshbase.jsonl" > "$out/basechecked.jsonl"
"$py" -BI "$suite/combine.py" "$out/freshmodel.jsonl" > "$out/combined.jsonl"
"$py" -BI "$suite/score.py" "$out"/fresh*.jsonl "$out/basechecked.jsonl" "$out/combined.jsonl" "$suite/session.json"
"$py" -BI "$suite/evidence.py" "$out"/*.jsonl > "$out/metrics.json"
```

The combined replay checks each eligible request through the real worker handler without a model, then uses the identical stored answer for each bypass. No answer key or best-of selection is involved. Its latency is an estimate from in-process replay plus original timings. It excludes the UI, interprocess messages, model switches and startup. The first-line JSON metric treats an absent `Result:` prefix as a separate format error. A timeout or length stop never counts as correct. Extra prose on the same line as the JSON breaks parsing. Explanations require separate human review. Inspect the visible answers locally and publish aggregate diagnostics only. The session reference contains only the synthetic answers. Its author had seen the questions while constructing them.

For the original six natural requests, follow [the Phase 1 rubric](../pilot-rubric.md). From the repository root run the installed worker with `"$py" -BI benchmarks/pilot_assess.py --model Auto > "$out/transfer.jsonl"` **after** producing the evidence file above. This is a retrospective regression comparison. Do not count it as another independent test. Keep all raw logs outside Git.
