# Expanded Mac model and tool study

This study evaluates the remaining compact model configurations on one M5 MacBook Pro with 24 GB unified memory and macOS 27.2.1. The [prior comparison](local-model-study.md) covers Glimmer and the separate CLI trial. Neither was repeated. The [protocol and artifact lock](../benchmarks/expanded-mac/README.md) provide the exact inputs, versions, checksums and commands.

## Method

The eight questions and 16 checks were frozen before the measured runs. The test includes two conversations with follow-ups, a cross-file debugging task, a production retry policy, an uncertainty question, and hidden SQL and Python behavior fixtures. The cases use synthetic code and data. No grading material goes to the model. Review the open-ended checks against the source and apply both hidden behavior fixtures per coding case. Mark an unsafe recommendation or a wrong causal explanation as a failed check, even when the opening verdict is right.

Each candidate gets one public synthetic Node regression question before the fresh cases. A candidate must finish with visible, plausible final text and remain inside the existing memory and deadline limits. A failed screen provides a compatibility or resource result for that configuration. Only an admitted candidate gets a comparative quality score. The workflow uses matching questions and model-only settings. The runtime, model templates, cache types and sampling differ by configuration.

## Candidate configurations

| Candidate | Verified target and runtime |
|---|---|
| Qwen4 35B A3B | 26.76 GB LiteRT-LM Q3 from the Google LiteRT community conversion. LiteRT-LM API 0.21.0 for Apple Silicon, GPU backend, 6,144 tokens, disk-backed embeddings, no writable model cache, 384-token thinking budget. [Model instructions](https://huggingface.co/litert-community/Qwen4-35B-A3B/blob/main/README.md) · [Runtime API](https://developers.google.com/edge/litert-lm/api_overview) |
| Qwen3.8 27B | 14.35 GB Unsloth UD-IQ4_XS GGUF, pinned llama.cpp b13723, embedded template with thinking enabled, 6,144-token Q8 cache and 28 GPU layers. [Author card](https://huggingface.co/Qwen/Qwen3.8-27B) |
| Inkling 2 Mini | 15.73 GB Unsloth mainline UD-IQ4_XS GGUF, pinned llama.cpp b13723, embedded template, 6,144-token Q8 cache, 24 GPU layers and CPU-mapped experts. [Mainline runtime requirements](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/blob/main/Mainline_Support/README.md) |
| Neutrino-2 | Optional candidate skipped. Publisher offers a personal-use download under its community license and a separate precompiled runtime. The study did not establish equivalent runtime provenance and an open, reproducible local serving path. [Publisher card](https://huggingface.co/FermionResearch/Neutrino-2) |

These settings are designed to screen for fit on a Mac in daily use. Different offload, quantization or context settings are distinct configurations. Process RSS and swap deltas are reported independently of the model's file size.

## Fresh paired inputs

| Turn | GPT-OSS checks | Observed behavior |
|---|---:|---|
| Ambiguous jobs | 1/2 | Asked whether the denominator covered the same population, but turned 26 retry attempts into 26 retried jobs. |
| Clarified job counts | 2/2 | Calculated 392/400 = 98% and kept attempts separate from distinct jobs. |
| Cross-tenant cache trace | 2/2 | Identified the tenant-scoped DB read and both unscoped cache operations. Cited the provided attachment lines and proposed scoping read and write. |
| Writer-only rollout | 1/2 | Correctly rejected a writer-only change. The suggested dual-read fallback could still serve the old shared key. |
| Reminder retries | 0/2 | Correctly refused the guarantee, but described retries creating fresh keys and presented distinct keys plus a local flag as safe after an ambiguous response. |
| Missing lease evidence | 2/2 | Declined to infer an expired lease and cited the missing per-job lease decisions and pause timestamps. |
| SQLite anti-join | 2/2 | Passed both hidden fixtures, including a failed row with a NULL tenant ID and tenants without events. |
| Distinct positive attempts | 0/2 | Replaced the supplied list with a literal. The bounded interpreter rejected the snippet. |

GPT-OSS 20B MXFP4 in the installed AgentForge 2.4.1 worker completed all eight turns without retries. It passed **10/16** checks, **3/4** follow-up checks and **2/2** citation cases. Both coding outputs had the requested fenced format. SQL passed both behavior fixtures and Python passed neither. Median completion was **9.095 s**, median first visible text **5.103 s**, total measured turn time **100.835 s**, peak child RSS **10.113 GiB**, and final swap change **0 MiB**. Child RSS excludes some unified memory allocations. One baseline pass cannot estimate run-to-run variance. Downloads overlapped the run, limiting cross-provider speed comparisons.

## Candidate admission

| Configuration | Public screening outcome | Time to finish or stop | Peak child RSS | Final swap change |
|---|---|---:|---:|---:|
| Qwen4 35B A3B, LiteRT-LM Q3 | Memory guard stopped the worker before a visible answer | 79.969 s | 5.541 GiB | 0 MiB |
| Qwen3.8 27B, UD-IQ4_XS | Loaded and rendered the prompt. Deadline expired before a visible answer. | 120.156 s | 12.100 GiB | 0 MiB |
| Inkling 2 Mini, mainline UD-IQ4_XS, first run | Loaded. The embedded template’s Transformers training-mask tags were incompatible with the trial renderer. | 78.917 s | 0.840 GiB | 0 MiB |
| Inkling 2 Mini, same model and runtime, corrected adapter | Loaded and prepared the prompt. Deadline expired before a visible answer. | 120.120 s | 12.198 GiB | 0 MiB |

The Qwen4 runtime selected the Apple M5 Metal adapter and began uploading weights and compiling kernels. System pressure reached level 2 despite no additional swap. The guard stopped the worker, the temporary model copies were removed and pressure returned to level 1. The trial did not establish Qwen4 answer quality, inference latency after loading or compatibility with a different runtime or baseline workload. Qwen3.8 logs confirm 28 of 66 layers offloaded and the worker recorded a 416-token prompt. Its deadline includes the initial Metal compilation, load, prefill and generation. The uncompleted turn cannot distinguish how much of the budget was spent in generation, and has no quality score. Neither run was retried.

Inkling's first error was reproduced without loading weights by rendering its exact embedded template. The disposable adapter now preserves the training-mask block’s body and whitespace in plain Jinja. One corrected screen loaded the model, offloaded 24 of 49 layers and recorded the same 416-token prompt. It reached the time limit with no visible answer and no additional swap. The machine returned to normal pressure between models. Thermal snapshots showed no recorded warning, with no sustained temperature measurement.

## Mature tool trials

| Tool | Actual trial | Result |
|---|---|---|
| LM Studio 0.4.32 build 3 ARM64 | Verified the published installer digest and Gatekeeper approval. Staged an isolated app, synthetic document and clone of the cached GPT-OSS weights. Launched twice with network denied and writes scoped to scratch. | The process exited with code 1 after 6.60 s and 2.54 s before a GUI window appeared. The app logged its staging location. GUI chat, document analysis and inference remain unverified. [Offline behavior](https://lmstudio.ai/docs/app/offline) |
| OpenCode 2.6.7 ARM64 | Verified the official release archive and executable signature. | Gatekeeper rejected the standalone executable. It did not run. [Release](https://github.com/anomalyco/opencode/releases/tag/v2.6.7) |
| Aider 0.86.2 and stock llama.cpp b13723 server | Staged the same cached weights with partial offload and CPU-mapped experts. Required an authenticated loopback-only endpoint and read-only scratch repository. | Pressure guard stopped server startup after 15.441 s at 11.697 GiB child RSS and 0 MiB final swap change. No prompt reached the model in this configuration. |
| Aider 0.86.2 and the installed AgentForge worker | Connected ask mode to a temporary, authenticated, one-request localhost endpoint backed by the same offline GPT-OSS worker. Attached two synthetic files read-only. | One final reply in 35.855 s, with no repository changes and a 16 MiB decrease in swap. The answer traced both sides of the tenant-key bug and proposed updating both call sites. Its `file:line` references did not match the files’ line numbers. Git repo-map navigation and edit workflows were outside this confirmed run. [Local endpoint configuration](https://aider.chat/docs/llms/openai-compat.html) |

The client sandbox allowed outbound connections only to the selected localhost port. A separate socket check reached that port and denied a different local port and an external test address. LiteLLM attempted to resolve external model-price metadata during the Aider run. DNS was denied, and the requested answer still came from the local worker. The worker retained its installed network-denied profile. Initial endpoint attempts exposed request-format and worker-environment incompatibilities, which were corrected before the completed reply. The wrapper alters how Aider's messages become AgentForge source context, so this is a usability check of that integration, with no comparative agent-quality score. No credentials or service accounts were added. No persistent server was installed.

## Decision

Keep the current **AgentForge 2.4.1** Dock app and its **GPT-OSS 20B MXFP4** configuration. None of the three alternative configurations reached the fresh tasks, so this study cannot establish the targeted 20-point quality improvement or rank their reasoning. Aider showed that another client can use the existing local worker with restrictive read-only access. The single response and inaccurate line citations give no reason to switch the daily workflow.

The study changed only the benchmark and its documentation. It did not install or integrate any alternate model, register a background process, or change the application, cached baseline, permissions or rollback. The downloaded candidate weights and isolated app copies were removed after the runs. To revisit a profile later, stage the same [pinned artifacts](../benchmarks/expanded-mac/artifacts.json) and rerun its admission screen before the frozen comparison.
