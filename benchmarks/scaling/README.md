# Phase 4 · Hardware scaling trial

This directory adds an offline evaluation workflow and an opt-in paid trial controller. The stable Mac application remains 2.2. The free plan and unit tests use no provider credentials.

## Model matrix

| Leg | Configuration | Purpose |
|---|---|---|
| Mac | Apple M5 with 24 GB unified memory, installed AgentForge 2.2 GPT-OSS 20B MXFP4, CPU-mapped experts, local Metal | Stable baseline |
| 48 GB | Runpod Secure NVIDIA L40S, Qwen4-35B-A3B Q4_K_M, official GGUF 32.90 GB across three shards | Recent coding and reasoning candidate with VRAM headroom |
| 80 GB | Runpod Secure NVIDIA H100 PCIe, GPT-OSS-120B MXFP4, official GGUF 63.39 GB | Same-family model-scale comparison with the Mac |
| Sonnet | Claude API `claude-sonnet-5-6`, low effort | Independent provider baseline |
| Opus | Claude API `claude-opus-5-6`, low effort | Independent provider baseline |

The two GPU profiles pin the Linux amd64 llama.cpp b13728 CUDA 12.8.1 image by digest. The locks include immutable GGUF revisions, byte counts and SHA-256 hashes. Context is 6,144 tokens, one concurrent sequence, full CUDA offload requested, and no automatic fitting. Text only. Pinning and artifact size establish a reasonable admission candidate. Physical VRAM use, throughput, driver compatibility and quality are still unmeasured. When a pinned model cannot load or its lease expires, keep the incomplete result.

**Alternatives screened.** For 48 GB, Qwen3.6-27B Q6_K is 22.52 GB and remains a lower-footprint fallback candidate for a separately approved run. Version 2.2 measurements on a more aggressively quantized Qwen3.6 35B variant do not determine Qwen4 quality. Qwen4 Q8_0 is about 49 GB in official GGUF shards before runtime overhead, making 80 GB the safer tier for that precision. Qwen3-Coder-Next Q5_K_M is around 56.8 GB, a plausible code-focused alternative on 80 GB. Glimmer 1.5's preview support adds a runtime variable and was omitted. The initial trial selects one model per GPU to stay within budget. These choices are candidates for this workload and runtime. Vendor scores use different scaffolds.

[Qwen4 runtime support](https://huggingface.co/blog/qwen4) · [Qwen4 weights](https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF) · [GPT-OSS 120B weights](https://huggingface.co/ggml-org/gpt-oss-120b-GGUF) · [Qwen3.6 weights](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF) · [Coder Next weights](https://huggingface.co/unsloth/Qwen3-Coder-Next-GGUF) · [Glimmer runtime support](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/GETTING_STARTED.md) · [Claude model IDs](https://platform.claude.com/docs/en/models/overview)

## Sealed trial protocol

Twelve new synthetic cases cover repository behavior, incident triage, concurrent writes, risk and uncertainty, architecture and live migrations. Four require a multi-file Python change with hidden behavioral tests. The prompt-only packet and detached grading material were frozen before the Mac run. Both hashes are in [packet.py](packet.py). The repository publishes the harness and commitments. The actual first-use prompts and answers are held outside Git until all legs have produced replies. To reproduce the first-use run, use the owner-provided sealed packet, or create a distinct trial with a different committed packet and rubric. Run only against authorized synthetic inputs. Multi-file tasks use bounded source slices rather than whole repositories. The setup does not reproduce autonomous repository browsing or test repair loops.

Give a run operator only `packet.json`. Use a separate reviewer who has the precommitted rubric and anonymized replies. Model labels, timestamps, provider usage and test outcomes belong in the private mapping, withheld until ratings are complete. Keep model replies out of sources and never feed the rubric into inference. Each leg sees the same question text and the same short system instruction, with one fresh request per case. There are no tools, browsing, chat history, retries, or second answers. Main inference budgets are 1,536 generated tokens and a 120-second request timeout. Claude uses native adaptive thinking at low effort. Its inference is not deterministic. Different tokenizers, models, prompt templates, and runtime settings are controlled only where the provider allows. Cost and latency measure the whole configuration.

Save each run in its own `mac.jsonl`, `gpu48.jsonl`, `gpu80.jsonl`, `sonnet.jsonl` or `opus.jsonl`. Prediction records contain `id`, `answer` and `stop`. The runner records completion time including timeouts, and Mac first visible text where available. GPU model setup time is reported separately. Keep the raw answers private. Report actual provider invoices separately from the token estimates and pod-minute estimates. Incomplete, empty and missing outputs count against coverage and receive zero semantic and evidence credit. Compare all twelve cases. Report coding success on the four held-out fixtures, separate from semantic and evidence items. Note failures at every stage.

```sh
python3 -BI benchmarks/scaling/trial.py plan
python3 -BI benchmarks/scaling/mac.py /path/to/packet.json > /path/to/private/mac.jsonl
python3 -BI benchmarks/scaling/score.py blind /path/to/packet.json /path/to/oracles.json \
  /path/to/private/review /path/to/private/mac.jsonl /path/to/private/gpu48.jsonl \
  /path/to/private/gpu80.jsonl /path/to/private/sonnet.jsonl /path/to/private/opus.jsonl --verify-code
# Review review.json and fill a copy of marks-template.json using true and false.
python3 -BI benchmarks/scaling/score.py score /path/to/private/review/mapping.json \
  /path/to/private/marks.json --journal /path/to/private/gpu48.journal.json \
  --journal /path/to/private/gpu80.journal.json
```

Coding tests are run on macOS by the existing V1 sandbox with a 12-second outer timeout and existing CPU and filesystem limits. The model can propose replacements for listed fixture files only. The grader writes fresh copies and appends the frozen tests itself. The prediction process receives no tests. The tests and code share the same execution sandbox at grading time, so review submitted patches for attempts to bypass tests before treating a pass as durable evidence. No provider model output is run on the rented hosts. Use `--verify-code` only for the authorized synthetic trial. The alternate `blind` path can prepare review data without execution.

For a hardware recommendation, record capability, time and costs separately. Before looking at labels, treat at least two additional fully correct open cases out of eight or at least one additional passing coding case out of four, with no evidence regression, as a signal worth replicating. Require the benefit to recur on a second independently authored suite before using a hardware purchase as the remedy. Check median and worst observed latency, failed cases and the per-case cost of long answers. If the 48 GB leg clears the same tasks with comparable evidence at lower cost, this study supplies no quality argument for dedicated 80 GB hardware. A single sample can identify where to investigate. It cannot establish a hardware-only causal effect because model, quantization and runtime also vary.

## Paid execution boundary

See the [itemized estimate and approval gate](../../docs/scaling-trial.md). The only public command to run before approval is `plan`, plus the free Mac and offline testing commands. The `execute` path reads credentials only with the approved manifest fingerprint and matching frozen packet. Approval and credentials are separate. An operator must record the user's approval and use externally configured provider accounts. The script will not authorize payments, enable auto-reload, transfer secrets, purchase credits, create lasting volumes or change any spend limits on accounts.

After explicit approval, install provider API keys in the operator's local environment without putting them on the shell command line. Runpod needs only the operational Pod and catalog permissions required for deployment, status and termination. Claude needs a dedicated workspace key. Disable automatic credit top-ups and verify the provider-side workspace limits in the account before authorizing. Coordinate one controller per plan. Local per-leg lockfiles are for one operator and do not prevent duplication on another machine. Separate operators must use disjoint legs. Use `--leg gpu48`, `gpu80`, `sonnet` or `opus` if coordinating independent captures.

```sh
# Run only after explicit approval of the exact manifest and dollar ceiling.
python3 -BI benchmarks/scaling/trial.py execute \
  --packet /path/to/packet.json --out /path/to/new/private-run \
  --approved-plan "$approved_manifest_fingerprint"
```

The controller preflights free Claude token counts before sending priced Claude messages. It limits model identity, per-request output and total planned tokens. It checks the GPU catalog, restricts deployment to eligible US Secure sites and rejects a higher returned rate immediately. It sends the lifecycle requirements at creation, polls authenticated readiness and verifies that the model endpoint rejects unauthenticated access. An ephemeral trial token protects the fixed inference port. Neither provider key is sent to the pod. There is no shell or notebook port. Payloads are only the frozen synthetic cases. The bootstrap downloads and verifies each shard, starts one model and runs under a container wall timeout. No persistent mount is requested.

Pod deletion and verification run on success, error or interrupt. Each create request is attempted once. A lost response leaves a unique Pod name in a private journal for recovery. Provider `stopAt` and `terminateOnExit` are independent of the controller. A stopped Pod can continue to incur storage costs until deleted. If deletion is unconfirmed, check the dashboard immediately and run the cleanup command against its journal. Continue to the next paid leg only after the prior GPU is confirmed terminated.

```sh
python3 -BI benchmarks/scaling/trial.py cleanup /path/to/private-run/gpu80.journal.json
```

The provider may delay stop and rate changes can occur between quote and admission. Amounts produced by the controller are estimates and admission caps. Providers can still bill during cleanup or after network failure. The unused reserve covers expected exceptions. A guaranteed invoice ceiling would require an independently enforced provider cap that covers compute, storage and termination delays. If the host account or API cannot meet the approved cost and lifecycle conditions, abort and ask for new approval. [Runpod lifecycle](https://docs.runpod.io/pods/pod-lifecycle) · [GPU catalog](https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types) · [Pod create](https://docs.runpod.io/api-reference-v2/pods/create-a-pod) · [Claude token counts](https://platform.claude.com/docs/en/build-with-claude/token-counting)
