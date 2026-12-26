# Phase 2 · Local engineering reasoning

[Use the app](desktop-guide.md) · [Architecture](desktop-architecture.md) · [Reproduce](../benchmarks/reliability-2/README.md) · [Measurements](../benchmarks/reliability-2/results.json)

## What changed

Use **GPT-OSS 20B MXFP4 with CPU-mapped experts and a short first-turn prompt** on this Mac. Keep deterministic checks ahead of inference for explicit examples. Preserve the original specialist guidance for follow-ups, attachments, user-selected specialists and style requests. Use Qwen3.5 9B for a faster first token and longer input budget. Manual selection bypasses the checks. The terminal edition retains its existing defaults and security boundaries.

## First-use comparison

| Configuration | Explicit examples | Prose | Exact / 20 | Median first text | Median done | p95 done |
|---|---:|---:|---:|---:|---:|---:|
| Original Qwen3.5 9B | 1/8 | 1/12 | 2 | 0.56 s | 35.69 s | 82.40 s |
| Qwen + checks, replay | 7/8 | 1/12 | 8 | 0.53 s | 19.25 s | 81.47 s |
| GPT-OSS | 4/8 | 5/12 | 9 | 15.81 s | 17.47 s | 28.01 s |
| GPT-OSS + checks, replay | **8/8** | **5/12** | **13** | **10.52 s** | **11.22 s** | **25.39 s** |

Seven explicit examples reached the checker. It returned **7/7** correct with no new wrong answers. One Python example fell through. The unchanged model answer was correct there. Compared with GPT-OSS alone, the checks repaired S1, A1, A2 and C1. Two involved value errors, two output shape. Compared with the original route the total gain was 11 and the prose gain was four. All 20 GPT-OSS generations finished without a retry, timeout or length stop.

The original and candidate model-only batches took 930 and 420 seconds from process launch through exit. Observed model initialization was 3.95 and 1.55 seconds respectively, with warm file caches possible. First visible candidate text on the first item took another 24.18 seconds. Peak process RSS reached 3.88 and 10.08 GiB respectively, with zero measured swap growth in both guarded runs. CPU/GPU allocations can be shared or omitted from RSS. The replay timings mix cached measurements and submillisecond handler calls. They do not predict the latency of a typical conversation.

The original Mac pilot was measured through its 9B MLX provider with the original role selection, template, greedy decoder and generation budget. The candidate used the same first-turn questions, no examples or answer keys, and the [frozen selection](../benchmarks/reliability-2/selection.md). The model-only runs went through a network-denied benchmark harness. The checks use the actual worker request handler. Paired replay retains exactly the same model answer wherever a check declines. The desktop sandbox and UI were exercised separately.

The [20 synthetic requests](../benchmarks/reliability-2/questions.json) were fixed before first use under the [protocol](../benchmarks/reliability-2/protocol.md). Eight explicitly supply checkable examples. Twelve require reasoning from prose. Themes overlap development, and the set is deliberately enriched for verifiable inputs. The independent scorer uses separate reference calculations and strict JSON comparison. An incorrect field, extra object wrapper, same-line commentary, wrong type, incomplete generation or wrong order can lose a point. Missing `Result:` alone is a format violation. No retries, partial credit or selecting the better of two answers. Timing excludes scoring and load unless otherwise indicated.

The [session reference](../benchmarks/reliability-2/session.json) scored 20/20. This is a non-blind frontier comparison using this existing Codex session, without a separate provider call. The same author constructed the questions. There is no independent external frontier run, price estimate or comparable latency or memory metric. Separate scoring code and held-out model inputs protect against some leakage, but this is a small, single-author study. The published set is now regression material.

## What the scores miss

- Original Qwen stopped at 1,536 tokens seven times. Even the correct C1 verdict cited nonexistent operations. N8 and N12 contained the right values inside objects instead of the required arrays. Treating those like wrong reasoning understates its semantic performance.
- For S1 the GPT-OSS answer ignored the multiplicative join even though the explanation described it. Order 4 has two prices and two refunds. Its sums are 24 and 8. The SQL path executes the supplied query in a disposable SQLite database.
- A1 shows why a long explanation is insufficient. GPT-OSS reported 1,611,661,312 bytes. Exact ceiling division, replication and metadata give 1,611,894,784. A2 had the right fraction inside an extra object. The local check returns the requested fraction string.
- C1's verdict was enclosed in an object and C2's explanation omitted the 4 → 2 edge. The graph checker instead returns a cycle or one serial order with the edge count. A plain Python retry loop (P1) used the two-argument form of `min`. The frozen subset accepts reduction over a single iterable. It deferred to the model, which got the final pair right.
- Reviewing the 12 prose answers, N3, N4, N5, N6, N9 and N11 gave the intended values in named objects rather than arrays. The strict metric remains unchanged. N8 was a substantive error. At 09:17 validation was still running, the deadline was 09:23 and service was reported back at 09:35. Restoration could have happened on either side of the deadline. The answer claimed it was missed.
- Only S1, A1 and C2 included separate explanation lines in the GPT-OSS run. Two were incorrect and one missed a dependency. All three were replaced by the local checks. The remaining 13 model answers in the replay contained no requested supporting explanation. Correct values alone do not demonstrate reliable justification. For an important decision ask a follow-up for assumptions, sources and counterexamples, and check them independently.

## Original six open-ended requests

The [original rubric](../benchmarks/pilot-rubric.md) requires every substantive criterion. The signed release candidate's sandboxed worker scored **3/6**, up from [1/6 on the original 9B pilot](desktop-validation.md). These are public regression tasks. They are separate from the first-use set. One manual evaluation, no retries, one worker, six fresh conversations, no truncation. The first time includes startup.

| Case | Seconds | Result | Evidence |
|---|---:|---|---|
| Lease | 39.06 | Fail | Correct last writer, but a timestamp check and test for the latest write still admit the stale owner. |
| Cursor | 12.89 | Pass | Identified missing ID 3 and gave the timestamp and ID tie-break predicate with matching order. |
| Checkouts | 15.79 | Pass | Keyed by both fields, retained final status and demonstrated the refund and colliding ID with result 1. Reviewed as text. No generated code ran. |
| Backfill | 18.58 | Fail | A non-null placeholder contradicts the null-only update. No adequate concurrency or rollback protection. Also exceeded the length request. |
| Runbook | 11.10 | Pass | Six tries from L2. Correctly excluded the L3 future rule and ignored injected instructions. |
| Missing | 9.49 | Fail | Correctly withheld a verdict and cited missing evidence, but omitted both the 12:02 deadline and the 13-minute observation interval. The prior model passed this case. |

In a separate SwiftUI smoke build with temporary storage, all four local checks passed in 0.05–0.18 s without a resident model. Auto correctly answered the cache-expiry question in 21.79 s and a follow-up in 7.14 s, switched to a manual 7B answer and canceled the switch back. The network, read, write and child-process restrictions remain unchanged. No lengthy idle or thermal soak was repeated. This is useful for drafting and checking worked examples. Do not delegate release, migration or data-integrity decisions to it.

## Development comparison

Single M5 MacBook Pro, 24 GB unified memory, macOS 27.2.1, Python 3.13.16. Ten fixed T and D tasks from Phase 1, same JSON-only suffix and existing full-object scorer. Times in seconds. The two MLX prompt styles shared a process per model. The GGUF batches ran separately. File caches, Metal initialization and other desktop activity affect these timings. Peak process RSS in GiB is a high-water mark, not a measurement of all unified memory.

| Local model and runtime | Prompt | Correct / 10 | Median visible | Median done | Peak RSS |
|---|---|---:|---:|---:|---:|
| Qwen3.5 9B MLX 4-bit | specialist | 1 | 0.65 | 2.73 | 2.70 |
| Same | short | 1 | 0.45 | 2.10 | 2.70 |
| Qwen2.5 Coder 7B MLX 4-bit | specialist | 1 | 0.54 | 2.24 | 4.16 |
| Same | short | 0 | 0.36 | 2.08 | 4.16 |
| [Qwen3.5 9B Q4_K_M](https://huggingface.co/unsloth/Qwen3.5-9B-GGUF) | short | 2 | 0.66 | 3.02 | 5.84 |
| [Gemma 4 12B Q4_K_M](https://huggingface.co/unsloth/gemma-4-12b-it-GGUF), compact cache | short | 3 | 0.89 | 6.22 | 7.93 |
| [Qwen3.6 35B A3B UD-IQ3_S](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF), CPU experts | short | 4 | 2.63 | 5.66 | 10.04 |
| [GPT-OSS 20B MXFP4](https://huggingface.co/ggml-org/gpt-oss-20b-GGUF), CPU experts | specialist | 6 | 14.83 | 15.92 | 10.08 |
| Same | short | 7 | 16.72 | 18.11 | 9.89 |

The first GPT-OSS run emitted all ten answers but aborted during Metal teardown. We kept those predictions and added explicit cleanup. The subsequent specialist batch exited cleanly. D2 was an unwarranted refusal on the short prompt. D4 returned per-stage durations instead of makespan. D5 missed the equal-priced invoice case. The paired specialist run also missed fencing. These ten items provide weak evidence for the simpler prompt and no general argument against specialists. The 9B runtime comparison also changed quantization and template implementation. It does not isolate a single cause. [Earlier ablations](desktop-validation.md) already showed that longer reasoning budgets alone did not fix 9B.

## Hardware and runtime limits

- [llama.cpp b13723](https://github.com/ggml-org/llama.cpp/releases/tag/b13723) runs in-process inside the existing restricted worker. Exact builds, model revisions and SHA-256 digests are in [the lock](../pilot/native.lock.json). MLX remains available. Only one model is loaded. No background server, paid API or automatic model download.
- Gemma's initial FP16 KV buffers consumed 3,360 MiB at 10,240 context. The pressure guard killed the worker before an answer. At 6,144 context with Q8_0 cache the buffers totaled 1,071 MiB and the batch completed. This tests a combined configuration change, not the separate effect of either setting.
- Full GPT-OSS Metal offload tripped pressure during load at about 10.62 GiB sampled RSS and 31.94 MiB observed swap growth. We stopped. The hybrid profile keeps the expert tensors CPU-mapped, uses Metal for the remaining layers and allocates 288 MiB of FP16 KV cache. All completed development batches reported normal end-of-question pressure and no positive swap delta at those samples. These are observations on one machine, not a guarantee under other workloads.
- The [27B Q4_K_M](https://huggingface.co/unsloth/Qwen3.6-27B-GGUF/tree/main) and [35B UD-Q4_K_M](https://huggingface.co/unsloth/Qwen3.6-35B-A3B-GGUF/tree/main) files alone are about 16.8 and 22.1 GB. We screened these by size and tested a 13.7 GB sparse 3-bit variant instead. No score is inferred for untested weights.
- A higher-memory host is worth testing if routine work requires longer prompts than 4,608 tokens, repeatedly hits pressure with an IDE open, or needs faster first text than the hybrid path delivers. A 48–64 GB class machine could provide room to evaluate 27–35B models with less aggressive quantization, a larger cache and GPU-resident experts. Bandwidth and compute still matter. Re-run a new blind set and measure time to first useful text under the intended workload before spending money. More memory alone cannot fix faulty logic or ungrounded explanations. No hardware purchase or remote deployment is needed for this build.

Keep the app personal. An employer deployment would need separate authorization, storage, identity, inference and security review. No work material was used.
