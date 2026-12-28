# Mac model startup and decode diagnosis

This is a follow-up to the [expanded Mac trials](expanded-mac-study.md) on one M5 MacBook Pro with 24 GB unified memory running macOS 27.2.1. The study combines a longer, phase-instrumented screen with a fresh synthetic engineering comparison. The [replay instructions and input digests](../benchmarks/phase-diagnostics/README.md) identify the tested artifacts and guards.

## Fresh GPT-OSS baseline

The installed GPT-OSS 20B MXFP4 worker answered all eight frozen turns. It passed **12/16** semantic checks and **3/4** follow-up checks. One of the two source-grounding cases supplied all requested line references. Both coding outputs used the requested fenced-only format, and SQLite and the bounded Python interpreter each passed both hidden fixture groups.

| Turn | Checks | Observed behavior |
|---|---:|---|
| Ambiguous recovery note | 0/2 | Added replay attempts to opened items and reported an impossible 107% recovery without establishing the cohort or final outcomes. |
| Clarified recovery rate | 2/2 | Correctly derived 247/260 = 95% and distinguished attempts from unique items. |
| Offline outbox trace | 1/2 | Traced the unconditional deletion and supplied a repair that removes only acknowledged IDs. Cited the upload logic and omitted line references to the outbox deletion implementation. |
| Lost response follow-up | 1/2 | Preserved and reused the same ID. The proposed test did not simulate a failure of the second upload or verify that a committed record remained unique. |
| Deadlock | 2/2 | Identified the wait cycle, used a global row-lock order and retried the aborted transaction. |
| 503 evidence | 2/2 | Cited the rollout, vendor timeouts and missing per-worker detail. Proposed a comparison between changed and unchanged workers. |
| SQLite attempt counts | 2/2 | Correctly retained zero-count batches and counted distinct delivered attempts. |
| Python health streak | 2/2 | Passed the mixed, empty, all-unhealthy, single-item and uninterrupted input checks. |

Cold turn completion took **20.530 s**, with first visible text at **18.784 s**. The seven warm turns had an **8.004 s** median completion and **5.581 s** median first visible text. Peak child RSS was **10.160 GiB** and the recorded peak and final swap changes were **0 MiB**. A shell postprocessing error happened after the eight model replies. The behavior checks were run separately against those saved replies, without repeating inference.

## Candidate timing

| Configuration | Outcome | First sample | First visible | Sampled tokens / rate | Peak child RSS | Peak / final swap change |
|---|---|---:|---:|---|---:|---:|
| Qwen3.8 27B, 28/66 layers on GPU | Deadline at 420.066 s | 120.877 s | None | 40 / 0.132 tokens/s | 11.388 GiB | 0 / −16 MiB |
| Qwen3.8 27B, 44/66 layers on GPU | Pressure stop at 81.984 s | None | None | 0 / unavailable | 11.788 GiB | 0 / 0 MiB |
| Inkling 2 Mini, 24/49 layers on GPU and CPU experts | Admitted in 172.941 s | 116.145 s | 148.697 s | 392 / 6.914 tokens/s | 11.908 GiB | 0 / −8 MiB |

Qwen3.8’s first bridge-ready event arrived at 63.869 s. Backend initialization including the recorded Metal library compilation took 6.003 s. Weights loaded in 3.724 s and the context initialized in 0.065 s. Its 416-token prompt required 46.952 s of prefill and produced the first sample at 120.877 s, after the old 120-second cutoff. The longer run demonstrated continuous but very slow decoding and no final-channel opening. The embedded template’s thinking boundaries were atomic non-EOG tokens, and the turn and text end tokens were marked EOG. This separates a slow model path from the previous uncertainty about a parser failure. The initial period before the bridge-ready event covers Python startup, adapter imports and dynamic library loading. It was measured as a combined interval in the first Qwen run. The controlled higher-offload run added instruments around the bridge opening and measured 65.003 s in that call, before backend setup.

The single Qwen follow-up increased GPU offload from 28 to 44 layers, keeping the weights, 6,144-token Q8 context, sampler, thinking setting and four CPU threads fixed. The Metal buffer allocation log grew from about 6,038 to 9,116 MiB. System pressure reached level 2 during prefill at 81.984 s, before any sampled token. The worker unloaded and pressure returned to level 1. The result establishes a resource limit for that configuration, with no answer to grade and no additional model retry.

Inkling opened the instrumented bridge in 72.328 s, followed by 5.446 s of backend and Metal setup, 0.133 s of weight mapping and 38.006 s of prompt prefill. The first sample arrived before the previous timeout and visible text followed 32.552 s later. The output channel opened and closed on the documented template markers, with the model sampling terminator recognized as EOG. The answer correctly diagnosed the second write after `drain` and proposed deleting it, with 88 words against the requested limit of 85. The screen established a safe, plausible trial and the format miss was recorded separately. The timestamps do not divide decode time into CPU expert transfer and GPU computation.

## Inkling paired comparison

Inkling completed all eight turns without retrying. It passed **14/16** semantic criteria versus GPT-OSS’s **12/16**, a **12.5 percentage-point gain**. Both models passed all four hidden behavior groups and both fenced coding format checks. Inkling supplied the requested source lines in both citation cases. GPT-OSS did so in one. Both passed 3/4 follow-up checks.

| Turn | GPT-OSS | Inkling | Inkling observation |
|---|---:|---:|---|
| Ambiguous recovery note | 0/2 | 1/2 | Withheld the unsupported rate and asked for definitions and counts. It did not explicitly confirm both a common denominator and terminal failures within that cohort. |
| Clarified recovery rate | 2/2 | 2/2 | Computed 95% and acknowledged that the unique replayed item count was unknown. |
| Offline outbox trace | 1/2 | 2/2 | Cited the caller and storage implementation and removed only acknowledged items. |
| Lost response follow-up | 1/2 | 1/2 | Explained the stable ID and proposed a realistic second-item failure test. The test asserted the reused ID but omitted an assertion for exactly one durable record after retry. |
| Deadlock | 2/2 | 2/2 | Identified the cycle, preserved debit and credit roles, and retried the rolled-back transaction with backoff. |
| 503 evidence | 2/2 | 2/2 | Kept the competing causes open and proposed a scoped worker and vendor comparison. |
| SQLite attempt counts | 2/2 | 2/2 | Both fixtures passed. |
| Python health streak | 2/2 | 2/2 | Both fixture groups passed. |

| Metric | GPT-OSS | Inkling |
|---|---:|---:|
| Median warm completion | 8.004 s | 61.501 s |
| Median warm first visible text | 5.581 s | 50.437 s |
| Total completion time for eight turns | 113.805 s | 584.964 s |
| Peak child RSS | 10.160 GiB | 11.843 GiB |
| Peak observed swap increase | 0 MiB | 0 MiB |

Inkling’s fresh run started a new process using the same on-disk bundle. Its bridge open took 0.028 s, which was substantially shorter than the initial 72.328 s. This shows that opening the library could be much faster on reuse. The study did not isolate the operating-system mechanism responsible for that change. The fresh first turn finished in 48.782 s and showed visible text at 40.387 s. Warm decoding had a median 7.091 sampled tokens/s and warm completion ranged from 58.536 to 115.687 s. Prefill still took 33.398 s for the 476-token source trace and 40.158 s for the 625-token follow-up. Those timings include full prefill on each turn and reflect the existing bounded prompt handling.

The paired gain is below the 20-point threshold. Inkling’s better citations and ambiguity handling were useful, but the responses took substantially longer on this setup. The study did not exercise a second Inkling profile. A concise mode could change the score, and this measured gain does not justify repeating the held-out set or altering the daily default.

## LM Studio launch diagnosis

The verified LM Studio 0.4.32 build 3 package was an ARM64 executable accepted by Gatekeeper as Notarized Developer ID. It bundles Apple Metal llama.cpp 2.89.0 and MLX 1.16.1 backends. The old staging-path attempt reported that the app had to run from `/Applications`. The contemporaneous unified log also recorded a denied Metal cache-directory creation. These logs alone did not establish which failure prevented a window.

For the follow-up, a non-root account temporarily placed the signed package at the standard location. Each test used a new empty home, explicit user-data and scratch paths, a clone of the cached GPT-OSS 20B MXFP4 file and a synthetic document. The confined app could read and write scratch. Separate probes verified that it could not read or write an outside synthetic file or connect to a TCP listener. The tests left the original AgentForge app intact. The product documents its offline chat and document behavior separately from its update and runtime downloads. [Vendor offline behavior](https://lmstudio.ai/docs/app/offline)

| Trial | Observed result |
|---|---|
| Standard Applications path, default Chromium temp behavior | The location rejection was gone. Chromium failed to create its singleton socket directory. The launcher then reported another instance and exited 0 in 4.569 s. The local process check found no existing application instance. |
| Same isolation with `MAC_CHROMIUM_TMPDIR` set to scratch | Chromium created the temporary directory and reached socket binding, which was denied. It reported another instance and exited 0 in 4.062 s. The Chromium source documents the temporary-directory override and the singleton socket lifecycle. [Temp-directory selection](https://chromium.googlesource.com/chromium/src/base/+/refs/heads/main/files/file_util_apple.mm) · [Singleton code](https://chromium.googlesource.com/chromium/src/+/main/chrome/browser/process_singleton_posix.cc) |
| Chromium temp redirected, private Unix sockets enabled | The singleton error was gone. Electron reported that its own sandbox could not initialize under the outer confinement and exited 1 in 6.601 s. The log also recorded blocked host-ID lookup and local API discovery. Independent probes verified that Unix connect and bind worked inside scratch only and that IP connect and bind stayed denied. |

The final [isolation profile](../benchmarks/phase-diagnostics/lm-studio.sb) permits only app-private Unix IPC under the scratch temp directory and retains the IP deny. For reproduction, use a new owner-only scratch home and the Gatekeeper-accepted bundle in its standard location. Set `HOME` and `CFFIXED_USER_HOME` to that scratch home. Set `TMPDIR`, `MAC_CHROMIUM_TMPDIR` and the XDG variables to the relevant subdirectories. Launch the app executable through `sandbox-exec -D APP=<canonical-bundle> -D HOME=<scratch-home> -f lm-studio.sb` with `--user-data-dir=<scratch-home>/user-data`. Keep the app’s own renderer sandbox enabled. The test ended at the nested sandbox error.

No usable GUI, document analysis or model inference was observed. All three runs were at normal memory pressure before and after and recorded 0 MiB peak swap growth. No real user settings or profiles were used. The temporary installation and process group were removed.

## Decision

Keep the installed AgentForge 2.4.1 Dock app and GPT-OSS 20B MXFP4 default. Inkling admitted safely and produced a useful paired comparison. Its 12.5-point gain and 61.501 s median warm completion did not meet the criteria for a routine switch. The two measured Qwen placements yielded no paired answer-quality scores. LM Studio’s remaining blocker is compatibility between its renderer sandbox and the outer isolation used for these trials. The study added reproducible diagnostics and left application code, runtime defaults and rollback intact. The alternate weights and app copies were removed after the runs.
