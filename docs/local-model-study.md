# Local model study on a 24 GB M5

This study compares a small number of verified artifacts for everyday personal engineering. It uses synthetic inputs, the existing local engine and a single worker at a time. The [protocol, inputs and behavior checks](../benchmarks/local-models/README.md) describe the evaluation. The earlier [reasoning comparison](reasoning.md), [daily reliability check](../benchmarks/daily/reliability.md) and [no-extra-cost workflow](local-engineering.md) provide context. Those older cases did not enter the fresh comparison.

## Reuse options

| Option | What it adds | What to verify before use |
|---|---|---|
| AgentForge 2.4.1 | Existing local chat, bounded read-only repository evidence, deterministic examples and separate approved terminal changes | Keep the current rollback. Check any proposed patch independently. |
| LM Studio | Mature local chat, documents and a local model server | The vendor documents offline inference and a startup update request. Use a local model and avoid cloud features or exposing a LAN server. AgentForge's repository and approval workflow was outside this product comparison. [Offline behavior](https://lmstudio.ai/docs/app/offline) |
| Ollama | Local GGUF/MLX serving and integrations | Set documented local-only mode and require loopback binding. Its cloud features and web search need an explicit disable for local-only use. A model server alone supplies no repository permission policy. [Ollama FAQ](https://github.com/ollama/ollama/blob/main/docs/faq.mdx) |
| Apple MLX/MLX-LM | Local Apple Silicon inference, quantized weights and bounded caches | A compatible local model and cache limit can improve fit. Runtime speed and model accuracy need separate measurements. A different MLX conversion is a different quantization trial. [MLX-LM](https://github.com/ml-explore/mlx-lm) |
| Continue | Repository-aware editor workflow using a local backend | Its offline guide calls for a local model configuration and telemetry disabled. Review editor and tool permissions before any agent action. [Offline setup](https://docs.continue.dev/guides/running-continue-without-internet) |
| OpenCode, Aider and Cline | Repository navigation, diff-based coding and test workflows | OpenCode needs an explicit read-only policy for edits, shell and outside directories. Aider can use Ollama and disable analytics. Cline supports local providers and explicit approvals. Validate networking and isolation in a disposable checkout before giving any of these tools private source access. [OpenCode permissions](https://opencode.ai/docs/permissions/) · [Aider local backend](https://aider.chat/docs/llms/ollama.html) · [Aider analytics](https://aider.chat/docs/more/analytics.html) · [Cline approvals](https://docs.cline.bot/features/auto-approve) |
| Codex local-provider mode | Documented local provider selection with `--oss` | Selecting a local endpoint only identifies the inference provider. An isolated profile, no credentials, restricted tool scope and a measured network boundary are still required for a local-only claim. [Codex CLI reference](https://developers.openai.com/codex/cli/reference) |

The only measured alternative interface here is a single pinned llama.cpp CLI comparison using the same existing GPT-OSS weights. The other tools were reviewed from documentation. They were not installed or credited with measured improvements. Open WebUI was outside the bounded study because this comparison needed text evidence and coding checks, without a new embedding stack.

## Candidate screen

File sizes are decimal GB as published. Disk size establishes storage requirements. It does not measure unified memory with Metal, cache and an IDE active.

| Open-weight model | Artifact and runtime | Decision |
|---|---|---|
| GPT-OSS 20B | 12.11 GB MXFP4, llama.cpp b13723, CPU-mapped experts and FP16 cache | Keep as the paired baseline. This is the installed fallback. [Pinned file](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF) |
| Muse Glimmer 1.5 30B | 15.69 GB publisher-issued INT4 Q4_K text GGUF, Apache-2.0, pinned llama.cpp | Selected first. The text file omits the projector and speculative drafter. Use 6,144 context and an 8-bit cache in the existing compact profile. Model loading and pressure still need measurement. [Pinned text artifact](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/blob/bbc8a6ab0a85539b4c45ec3712d09414fd3b1726/Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf) · [Model settings](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/GETTING_STARTED.md) |
| Qwen3.8 27B | Apache-2.0 dense model. Unsloth UD-Q4_K_M is 16.6 GB, and the llama.cpp team's Q4_K_M is 19.4 GB | Plausible alternate. Start with the smaller exact 4-bit artifact if comparing later. A 5-bit 19.9 GB file leaves less room for the runtime and other apps. [Author card](https://huggingface.co/Qwen/Qwen3.8-27B) · [Unsloth files](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF) · [llama.cpp files](https://huggingface.co/ggml-org/Qwen3.8-27B-GGUF) |
| Inkling 2 Mini | Apache-2.0 looped MoE. Creator recommends at least 32 GB on Apple Silicon for the approximately 20 GB reference checkpoint. Unsloth UD-Q4_K_M is about 16.6 GB | Quantized variant is plausible but has a different looping/cache profile. No local fit or accuracy is inferred for it. [Author card](https://huggingface.co/thinkingmachines/Inkling-2-Mini) · [Quantized files](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF) |
| Qwen4 35B A3B | Official GGUF Q4 target is about 32.9 GB. Google LiteRT-LM Q3 uses disk-backed embeddings and is intended for 24 GB Macs despite a 26.8 GB artifact | The standard GGUF misses straightforward admission. LiteRT Q3 is credible, but adds a different runtime and larger transfer. Leave both outside this bounded trial. [Qwen4 integration](https://huggingface.co/blog/qwen4) · [Google LiteRT-LM](https://huggingface.co/blog/litert-community/qwen4-in-litertlm) · [Q3 file](https://huggingface.co/litert-community/Qwen4-35B-A3B/blob/main/qwen4-35b-a3b-q3.litertlm) |
| Neutrino-2 | 4.8 GB macOS weights, Fermion Community License and a separate precompiled runtime | Personal-use download is available. A smaller file alone does not justify that runtime and license change. Keep outside this trial. [Publisher card](https://huggingface.co/FermionResearch/Neutrino-2) |

The previous Qwen3.6 35B 3-bit, Gemma 12B and 9B/7B trials were not rerun. Lower-bit weight formats can trade accuracy for capacity. CPU mapping here means placing selected tensors outside Metal allocations in shared unified memory. It does not add RAM.

## Measured result

Keep **AgentForge 2.4.1 with GPT-OSS 20B MXFP4**. Open it from the Dock for local read-only engineering questions. Use **Repository** when a question needs source grounding and inspect the excerpts. Test proposed patches in the existing approved terminal workflow. Glimmer never reached the fresh tests because the memory guard stopped its public screening prompt.

One M5 MacBook Pro, 24 GB unified memory, macOS 27.2.1. GPT-OSS used the installed hybrid profile. Glimmer used Meta's verified text-only INT4 file, the same pinned llama.cpp build, Metal and the compact 6,144-token Q8 cache profile, with no speculative decoding. Both used the 1,536-token guard and low reasoning. The alternative CLI used the same GPT-OSS weights and public regression prompt with CPU-expert placement requested. It was a single runtime comparison, not a full coding-assistant comparison.

| Run | Result | Wall time | Peak child RSS | Swap change |
|---|---|---:|---:|---:|
| GPT-OSS in AgentForge, eight fresh turns | 8/16 semantic criteria, 4/6 follow-up criteria | 10.98 s median, 7.49 s median first visible text | 9.651 GiB | 0 MiB |
| GPT-OSS in AgentForge, public Node case | Complete, correct minimal patch with misleading retry wording | 28.23 s | 9.340 GiB | 0 MiB |
| GPT-OSS in pinned llama-completion, same public case | Pressure stop before a recorded answer | 13.44 s to stop | 9.071 GiB | 0 MiB final change |
| Glimmer in the isolated trial worker, public Node case | Pressure stop before a visible answer | 81.77 s to stop | 9.319 GiB | +2,891.69 MiB |

There were zero retries of the measured inference requests. The baseline completed all fresh turns without a timeout. The larger file download overlapped the GPT-OSS runs, so these wall times are descriptive and unsuitable for a controlled speed claim. Process RSS omits some shared and wired allocations. The OS returned to normal memory pressure after the challenger exited. The OS thermal snapshot showed no recorded warning, without measuring device temperature or proving sustained thermal stability.

### What the GPT-OSS baseline got wrong

| Fresh turn | Criteria | Observation |
|---|---:|---|
| Ambiguous capacity note | 0/2 | Acknowledged missing units but supplied requests per second without establishing them and suggested subtracting a burst count. |
| Capacity clarification | 2/2 | Calculated 54 events per second per shard and kept the burst count separate from sustained rate. |
| Deployment deadline | 1/2 | Cited the observation window and missing probe. It turned an evidence gap into a claim that recovery missed the deadline. |
| Deployment follow-up | 0/2 | Retained the new Pool B fact and requested evidence for C, but still claimed the deadline was missed. |
| Duplicate notifications | 1/2 | Traced the concurrent check/send/mark race. The proposed conflict handling could still send twice and recording before sending introduces a lost-notification window. |
| Notification follow-up | 2/2 | Identified the crash window and the need for a downstream duplicate-suppression guarantee. A receipt by itself remains insufficient. |
| SQL latest failed job | 2/2 | Passed both hidden SQLite data sets, including earlier failures followed by later success. |
| Contiguous acknowledgments | 0/2 | Overrode the supplied inputs and broke the loop on a stale or duplicate position. It used a forbidden construct, so the restricted checker declined it. |

Both coding responses used the requested fenced output. Only SQL passed the independent behavior checks. The supplied line numbers were traceable in the initial debugging answers, and the deployment verdict still exceeded the evidence. No deterministic tool answer counted toward the model-only scores.

**Decision.** There is no paired challenger quality score because Glimmer did not pass resource admission. This configuration cannot establish a 20-point quality gain or stable daily performance. It also cannot establish how Glimmer would reason under a different memory profile. The verified 2.4.1 configuration remains the launch path for source tracing and small deterministic checks. Use review and tests for decisions involving deadlines, idempotency or irreversible state changes.
