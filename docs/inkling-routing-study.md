# Inkling speed and routing evaluation on the M5 Mac

The study used one Apple M5 MacBook Pro with 24 GB unified memory and macOS 27.2.1. The installed AgentForge 2.4.1 and GPT-OSS 20B MXFP4 configuration served as the baseline. The candidate used the verified Inkling 2 Mini mainline UD-IQ4_XS artifact and the existing pinned llama.cpp b13723 Apple Silicon runtime. No new inference service was involved. The [earlier diagnosis](mac-phase-diagnostics.md) reported 61.501 s median warm completion for original Inkling and 8.004 s for GPT-OSS.

## Inputs and gates

The benchmark froze 12 synthetic scenarios and two contextual follow-up turns before tuning. The [preregistered protocol, exact inputs, and reproduction instructions](../benchmarks/inkling-routing/README.md) include the two semantic criteria per turn and the predefined difficult subset. A candidate needs at least a 15 percentage-point gain on difficult turns versus GPT-OSS, no protected behavior, citation, safety or follow-up regressions, and no resource failures or observed swap growth. Warm completion must be at least 25% faster than both the earlier 61.501 s reference and the original profile on this held-out set.

The original and concise profiles share weights, the 6,144-token Q8 cache, 24 GPU layers, CPU-mapped experts, four CPU threads and the 1,536 sampled-token cap. The concise profile uses `none` template effort where the original uses `low`. The harness uses the prior cold, warm and inactivity deadlines while leaving the production app unchanged. Timing separates first visible text from all sampled-token progress. Any timeout remains a failed turn.

The four exact original-profile calibration receipts were reused from the earlier study. The public Node question was the first cold turn. The three later warm cases cover repository tracing, a lost-response follow-up and a deadlock. The two trial profiles received the same calibration inputs. The 4,096-token profile retained original `low` effort and changed only the cache capacity and its associated input budget. The local runtime inventory found the pinned native engine, the exact cached GPT-OSS weights, and MLX-LM 0.32.2 without an installed Inkling model adapter. No second weight conversion or external service was used. [Inkling distribution and hardware guidance](https://huggingface.co/thinkingmachines/Inkling-2-Mini) New held-out inputs had no role in selecting the configuration.

The screened settings are fixed before applying the held-out prompts. Scoring separates semantic, citation and follow-up criteria from unsupported substantive claims. The local verifier uses hidden fixture groups in Java, TypeScript, Python and SQLite. TypeScript runs under AgentForge’s existing test sandbox. The ephemeral Java verifier uses a signed, hash-verified ARM64 Temurin 21 JDK and a fresh default-deny sandbox with bounded CPU and output, no network and fixture-local files only. A synthetic canary verified allowed scratch writes and denied external reads, external writes, child execution and TCP. Python runs a bounded AST interpreter and SQLite uses the read-only in-memory query verifier. Open-answer scoring receives labels without provider or timing metadata.

## Public calibration

| Profile | Node screen | Repo trace | Conflict follow-up | Deadlock | Warm median |
|---|---:|---:|---:|---:|---:|
| Original 6,144, low effort | 172.941 s | 115.687 s | 99.887 s | 58.536 s | 99.887 s |
| 6,144, none effort | 192.922 s | Deadline at 180.141 s | Unrun after timeout | Unrun after timeout | Unavailable |
| 4,096, low effort | 170.953 s | 114.727 s | 100.013 s | 57.343 s | 100.013 s |

The concise setting sampled 545 tokens on the Node case versus 392 for the original, and produced its first visible text at 168.024 s versus 148.697 s. On the repository trace it prepared the prompt in 32.055 s, close to the original’s 33.398 s, then reached the warm deadline with 1,019 sampled tokens and a partial visible answer. Both runs recovered normal pressure and the concise profile showed no swap increase. The template recognizes `none` as effort 0.0. The setting did not impose a hard generation budget. The concise profile was rejected before the new questions.

The smaller context preserved all four final answers byte for byte. Trace prefill went from 33.398 to 32.089 s, and follow-up prefill went from 40.158 to 39.537 s. The warm median did not improve, and the observed peak child RSS was 12.082 GiB with zero final swap change. The compact profile was rejected on the registered calibration before held-out inference. The fresh paired comparison therefore used the installed GPT-OSS baseline and original Inkling. A routing or deep-mode change would require a candidate that passed both the tuning and held-out gates.

## Held-out comparison

Both profiles completed all 14 turns without retries, a pressure stop or observed swap growth. The twelve scenarios gave eleven difficult turns and three routine turns once the two follow-ups were included. A model-label-masked evaluator applied one fixed rubric, with separate executable checks. The difficult semantic difference was four of 22 criteria, or **18.2 percentage points**. This was a single paired comparison, with no repeat-run estimate or evidence of broad superiority outside these scenarios.

| Metric | GPT-OSS 20B | Original Inkling 2 Mini |
|---|---:|---:|
| Difficult semantic checks | 16/22 | 20/22 |
| Total semantic checks, primary grading | 19/28 | 23/28 |
| Unsupported substantive claims | 3 turns | 0 turns |
| Source-evidence checks | 2/3 | 2/3 |
| Follow-up checks | 3/4 | 3/4 |
| Primary behavior groups | 6/8 | 6/8 |
| Coding responses in the requested fence format | 4/4 | 4/4 |
| Cold first visible text | 16.808 s | 134.949 s |
| Cold completion | 18.532 s | 144.931 s |
| Median warm first visible text | 4.503 s | 66.192 s |
| Median warm completion | 14.723 s | 93.946 s |
| Peak child RSS | 10.201 GiB | 11.901 GiB |
| Peak observed swap growth | 0 MiB | 0 MiB |

Inkling’s median warm decoding rate was 7.296 sampled tokens per second, including samples before the visible channel opened. The installed GPT-OSS worker did not expose individual sample times. Inkling’s first and warm visible latencies and completion measurements are directly comparable with GPT-OSS’s measurements on the same prompts. Inkling’s median warm completion was about 6.4 times GPT-OSS’s.

The difficult-case difference came from the ambiguous failure-rate note, non-idempotent remote export recovery and the compatibility migration. GPT-OSS asserted a terminal rate from an ambiguous count, claimed a local sent log could prevent repeat side effects at a non-idempotent provider after a lost response, and proposed a non-null check during old-writer compatibility. Inkling withheld the rate, separated remote idempotency from recovery and kept old writes compatible. Both missed the explicit conflict-resolution portion of the repository follow-up. Both passed the Java, TypeScript and SQLite behavioral groups.

The preregistered Python interpreter declined both replies because their conditions used boolean `and`, outside that interpreter’s implemented subset. Both unchanged snippets passed both frozen Python groups when cross-checked under the existing Python execution sandbox. The table preserves the preregistered scores. The secondary check brings functional behavior to 8/8 for both profiles and does not change the difficult-turn difference.

## Decision

The latency gate remained unmet. Original Inkling showed better difficult-case answers but took 93.946 s median warm completion against the registered 46.126 s limit. The concise setting timed out in calibration. The smaller context answered identically and did not improve the calibration warm median. Neither variant qualified for the held-out comparison. Automatic routing and an in-app deep-mode entry did not advance to testing because there was no qualifying Inkling configuration. Keep AgentForge 2.4.1 and its GPT-OSS default and rollback. The experiment used local inference only, and the temporary JDK, model weights and staged copies were removed afterward.
