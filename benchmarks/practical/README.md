# Practical engineering evaluation

[Protocol](protocol.md) · [Synthetic prompts](questions.json) · [Review rubric](rubric.json) · [Results](../../docs/practical-intelligence.md) · [Pricing](../../docs/benchmark-infrastructure.md)

## Run on Mac

Use a clean checkout and an installed Phase 2 runtime with the same GPT-OSS engine and weights. Build the baseline, experiment and release into separate fresh directories. The experiment is pinned for reproducibility. The release is the current checkout. The worker launch below uses the same filesystem, process and network sandbox as the application. It writes no desktop conversations. Run sequentially with normal memory pressure and other local inference jobs idle.

```sh
harness=benchmarks/practical
run_dir="$(mktemp -d)"
git worktree add --detach "$run_dir/baseline-src" c63c5e9
bash "$run_dir/baseline-src/pilot/build.sh" "$run_dir/base"
git worktree add --detach "$run_dir/experiment-src" a175d3bae23589df5cc06502f8d0b98613e9ebfe
bash "$run_dir/experiment-src/pilot/build.sh" "$run_dir/candidate"
bash pilot/build.sh "$run_dir/release"
python3 -BI "$harness/run_mac.py" "$run_dir/base/AgentForge.app" > "$run_dir/phase2.jsonl"
python3 -BI "$harness/run_mac.py" "$run_dir/candidate/AgentForge.app" > "$run_dir/phase3.jsonl"
python3 -BI "$harness/run_mac.py" "$run_dir/candidate/AgentForge.app" \
  --no-verify --only sql retry cycle > "$run_dir/no-tools.jsonl"
python3 -BI "$harness/harness.py" replay-format "$run_dir/phase2.jsonl" > "$run_dir/release-replay.jsonl"
python3 -BI "$harness/run_mac.py" "$run_dir/release/AgentForge.app" --only retry
```

Preserve incomplete predictions and record their stop reasons. A timeout closes the worker and starts a fresh one for the next case without retrying the timed-out question. A pressure stop or unexpected exit ends the batch. There is no model-generated tool request or external service in this run. Model IDs and generation tokens are in response records. Runner stderr records peak child RSS and final system swap delta. A loopback endpoint measures only round-trip time. Peak RSS omits parts of shared memory and is not comparable to GPU VRAM.

## Independent providers and larger local models

Generate a prompt packet with no answers. A separate operator can run it on a hosted model using credentials managed outside this repository or on an authorized rental. Keep each original case ID in the response. For an independent first-use study replace the published questions and rubric with a new frozen set, and keep the rubric and scoring code off the inference machine.

```sh
python3 -BI benchmarks/practical/harness.py export > prompts.jsonl
```

Each packet row supplies `id`, system and user `messages`, and a 1,536-token ceiling. For Claude, use the system text as the Messages API `system` parameter and the user text as a one-message conversation. Keep visible `text` blocks and omit thinking blocks. Record the exact returned model ID, output token usage, wall seconds and stop reason for Sonnet and Opus separately. If a provider requires different effort or token settings, report the deviation. For fair provider-to-provider latency, record the infrastructure and compare runs of the same protocol. Mac appliance tests and provider-native runs use different prompt plumbing.

For saved Anthropic Messages API responses, keep one file named with the case ID per request, for example `cursor.json`. Use separate export directories for each model. The offline importer uses only visible text and the returned model, token counts and stop reason. Capture elapsed time independently.

```sh
python3 -BI benchmarks/practical/harness.py import-claude /path/to/sonnet-exports > sonnet.jsonl
python3 -BI benchmarks/practical/harness.py import-claude /path/to/opus-exports > opus.jsonl
```

An authorized compute operator can use a separately started llama.cpp server bound to loopback on the test host. Example for a reviewed CUDA build with enough memory for the chosen model.

```sh
llama-server --host 127.0.0.1 --port 8080 --alias benchmark \
  --model /models/pinned.gguf --ctx-size 6144 --n-gpu-layers 99 --jinja
# Run on that same host, from the benchmark checkout.
python3 -BI benchmarks/practical/harness.py local-server \
  --port 8080 --model benchmark > large-model.jsonl
```

The client explicitly uses IPv4 loopback and avoids proxies and redirects. It supplies the common packet and captures visible answer content. Record weight digest, complete runtime version, host type, model arguments and stop reasons. The request socket timeout does not guarantee that server generation stopped. If interrupted, check the server and terminate the instance within the approved budget. For a different serving runtime with a compatible endpoint, pin its version and record the exact configuration. [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

Response JSONL requires `id`, text `answer` and `stop`. Use `complete` for a normal final answer, `length` for token exhaustion, `timeout`, `pressure`, `worker exit` or `error` as appropriate. Optional `seconds` and `tokens` flow into metrics. Use distinct filenames, e.g. `sonnet.jsonl` and `opus.jsonl`. Retain model and settings in a separate run manifest. No paid API client is included.

## Blind review

```sh
python3 -BI benchmarks/practical/harness.py blind "$run_dir/review" \
  "$run_dir/phase2.jsonl" "$run_dir/phase3.jsonl" "$run_dir/no-tools.jsonl"
# Give review.json and rubric.json to the reviewer. Withhold mapping.json.
# Save a filled copy of marks-template.json as marks.json.
python3 -BI benchmarks/practical/harness.py score \
  "$run_dir/review/mapping.json" "$run_dir/review/marks.json" > "$run_dir/scores.json"
```

Score each of the two semantic items and the evidence item true or false. Mark material unsupported claims independently. A contradiction defeats the claim it contradicts. Preserve `stop` including terminal failures. Format is computed independently from the original visible answer. A format repair is possible only when the named keys match exactly and the values already satisfy the schema. The scorer does not infer missing keys, semantic values or types. Compare equivalent case counts. For partial ablations use the same three cases on both sides. The release replay uses the exact baseline answers and scoring, with only the format check reapplied. For the reported run, the recorded inputs were SHA-256 `eb59be876767eb0dc0c808ef54f3d4b044bc6aaa5640c5cc5a3a8dbc4f890aa3` and the rubric was `8cbcbfeec34968e5c851b39c0b6cd65182ca3b05dfa2e2c28793ae50c1df059c`. The raw synthetic replies don't need to go into public Git.
