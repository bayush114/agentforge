# Local inference for a desktop assistant

**Decision under study** · Keep the existing 9B 4-bit direct path for an initial read-only trial. Require independent checks for consequential claims. This study changes no application behavior.

## Fixed, synthetic probes

We ran local predictions from [the v1 runtime](../agentforge/model.py) at base `6923b2e822aa7c88c52e1878812f8ea7f800ee8b` on Apple M5 with 24 GB, macOS 27.2.1. Python 3.13.16, mlx 0.33.0, mlx-lm 0.32.2 and transformers 5.27.1. One process per model, cached pinned weights, greedy decoding, no retries, no remote calls for inference. Eight requests per completed model in the same order, 8,192 prompt ceiling and 768 generation cap. [Per-request observations and revisions](../benchmarks/desktop-study.json) omit responses and local paths.

| Model | Decisions | Repairs | Load s | Median request s | Sum request s | Process CPU s | Peak MLX GiB | Max RSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen3.5 9B 4-bit | 2/6 | 0/2 | 4.935 | 5.079 | 49.438 | 10.559 | 6.136 | 3.647 |
| Qwen2.5 Coder 7B Instruct 4-bit | 1/6 | 1/2 | 2.450 | 3.797 | 38.372 | 5.710 | 4.832 | 4.238 |

| Probe | 9B | 7B |
|---|---|---|
| D1 overlapping reservations | pass | pass |
| D2 crash between commit and notification | pass | incorrect |
| D3 retry and exception trace | incorrect | incorrect |
| D4 optimizing a build dependency graph | incorrect | incorrect |
| D5 SQL join and duplicate totals | incorrect | incorrect |
| D6 applicable policy among 128 unrelated records | chose a future rule | followed an embedded instruction |
| C1 retry jitter and cap | failed visible test | passed both suites |
| C2 coupon and integer distribution across two modules | rejected proposal | rejected proposal |

Scores require the entire specified JSON object after the existing decoder. A schema error also fails. Repair checks require exact applicable edits, all requested files, visible pytest and independently withheld regression checks using the existing macOS sandbox. Both original fixtures failed and both reference repairs passed combined suites. Rejected edits did not reach execution. Tests sample behavior and do not certify every instruction such as retaining the helper. [Prompts](../benchmarks/desktop_probe.py) and [scoring](../benchmarks/desktop_grade.py) run separately. Answers and hidden tests were withheld from inference. This is internal automatic evaluation, without an independent human panel. These fixtures are now public regression cases. Reserve fresh sealed cases for future selection.

## Does enabling thinking help within a short response budget?

A separate [streaming probe](../benchmarks/desktop_modes.py) alternated which mode went first on four additional paired cases with the same 9B revision and greedy sampler. Both had 1,024 generated tokens including any reasoning. The timer for first visible text excludes the private reasoning segment. Intermediate reasoning was discarded.

| Mode | Fencing | Join math | Deadline | Policy | Median first visible s | Median end s | Median generated tokens/s | Peak MLX GiB |
|---|---|---|---|---|---:|---:|---:|---:|
| Direct | wrong | wrong | wrong | pass | 0.470 | 1.813 | 20.78 | 5.140 |
| Thinking | limit | limit | limit | limit | none | 52.105 | 19.82 | 5.136 |

No visible output in any thinking run before truncation. This tests a latency-constrained configuration only. A longer budget or a different sampler requires a separate comparison. A fast stream does not prove correctness.

## Resource limits and interpretation

Request times include prompt preparation and generation, excluding model load and external grading. CPU is process time summed across requests. MLX allocator peaks and process high-water RSS overlap and have different accounting. Neither measures whole-machine use. The two complete batches sampled normal host pressure and zero swap change at request boundaries. Sampling can miss spikes. The 14B Coder 4-bit load took 5.455 s, then the host pressure guard stopped the process before generation. No score, peak estimate or causal attribution for that run. We skipped another large load. For previous 9B 8-bit evidence see [the separate paired study](../benchmarks/README.md). Do not combine these scores with the [interactive v1 evaluation](../benchmarks/reliability.md).

Small samples, one host, fixed order, synthetic requests and no desktop UI running limit generalization. No sustained battery, thermal or end-to-end GUI measurements. A one-shot probe cannot establish agent success with feedback. Verify arithmetic, scope, dates and behavior outside the model.

## Reproduce on a supported Mac

Use the [locked installation](../README.md#install) including the isolated pytest dependencies. Pre-cache the selected revisions once with `./forge download --model 9b` and `./forge download --model 7b` if needed. The run itself can be disconnected. Use only your own synthetic outputs. Grading valid edits runs generated Python under the v1 test sandbox. Use a private temporary directory and stop if pressure rises. A partial batch is not a score.

```sh
set -e
out="$(mktemp -d)"
py=.venv/bin/python
"$py" -I benchmarks/desktop_grade.py
"$py" -I benchmarks/desktop_probe.py 9b > "$out/9b.jsonl"
"$py" -I benchmarks/desktop_probe.py 7b > "$out/7b.jsonl"
"$py" -I benchmarks/desktop_grade.py "$out/9b.jsonl" "$out/7b.jsonl" > "$out/graded.jsonl"
"$py" -I benchmarks/desktop_modes.py > "$out/modes.jsonl"
"$py" -I benchmarks/desktop_grade.py --modes "$out/modes.jsonl" > "$out/paired.jsonl"
```

Count only `outcome == "passed"`. Use the median of all request durations per model or mode, including failures. Report missing visible output separately. Exclude answer strings and replace absolute swap with change from the model's initial sample before sharing summaries. Local timings vary. Regular CI needs no model weights and does not reproduce these measurements.
