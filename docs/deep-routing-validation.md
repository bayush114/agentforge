# Deep Reasoning integration on the M5 Mac

This evaluation exercised the signed Mac app on an Apple M5 with 24 GB unified memory. The primary comparison used the same app supervisor twice. The first arm used the installed GPT-OSS 20B MXFP4 profile and kept experimental routing off. The second enabled deterministic routing with the verified Inkling 2 Mini UD-IQ4_XS profile. The study held the regular prompt, checker, local sources and generation budgets fixed. Twelve synthetic scenarios and two follow-ups were frozen before inference. The models received only the questions and the supplied synthetic context. See the [protocol, fixtures and replay procedure](../benchmarks/deep-routing/README.md).

Inkling used the previously evaluated Q8 cache, 6,144-token context, low effort, CPU-mapped experts, 24 GPU layers, four threads and a 1,536-token generation cap. The file is 15,733,756,512 bytes. Setup verifies the pinned file hash and the llama.cpp package before installation. The model is published under Apache 2.0. The original weights' card lists Apple silicon with 32 GB or more for its configuration. This study used the separately pinned quantized GGUF on 24 GB. [Upstream model card](https://huggingface.co/thinkingmachines/Inkling-2-Mini) [Pinned GGUF distribution](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/blob/8078d149286eec7193795413b9e0643da6d11fa1/Mainline_Support/README.md)

The pre-existing [direct GPT-OSS vs. Inkling study](inkling-routing-study.md) scored 16/22 and 20/22 difficult criteria respectively, with warm median completion of 14.723 s and 93.946 s. Those results come from a different prompt set and a model-only comparison. The revised gate for this app allows slower bounded replies and still requires a 15-percentage-point semantic gain on difficult turns, no material routine or evidence regressions, and intact operational safeguards.

## What changed

| Measure | GPT-OSS baseline | Experimental routing |
|---|---:|---:|
| Difficult rubric criteria | 4/14 | 13/14 |
| All rubric criteria | 14/28 | 23/28 |
| Unsupported claims | 8 | 1 |
| Source-grounded replies on cases requiring citations | 1/3 | 3/3 |
| SQL behavioral groups | 2/2 | 2/2 |
| Python behavioral groups | 0/2 | 0/2 |
| Complete visible answers | 13/14 | 13/14 |

The new route matched 14/14 expected decisions. All six Inkling turns finished. Code outputs were checked with synthetic Python and SQLite inputs. Semantic and evidence scores use the registered rubric on randomized pairs of visible answers. The same operator reviewed both arms. Timings and route labels were excluded from the answer sheets. [Machine-readable measurements](../benchmarks/deep-routing/measurements.json)

The deterministic clarification asked whether the numerator contained terminal failures from the same closed cohort. The GPT-OSS answer also withheld the rate but did not resolve the cohort denominator. Inkling cited both files for the stale job race and proposed a regression that actually performs a reclaim before the stale write. In the incident case it correctly separated the recorded pool-limit change, the untreated West host and the unaffected East host. It still overstated what a later regional comparison could establish. In the thumbnail design it introduced an atomic manifest update but allowed a cache and rollback path that could expose an older revision. The baseline incorrectly treated an S3 copy plus delete and a separate metadata write as one transaction. S3 Express One Zone has a specific within-bucket rename operation with different constraints. [S3 copy and move behavior](https://docs.aws.amazon.com/AmazonS3/latest/userguide/copy-object.html) [S3 Express One Zone rename](https://docs.aws.amazon.com/AmazonS3/latest/userguide/directory-buckets-objects-rename.html)

Both arms produced no visible Python answer. Both also used the electrical meaning of “circuit breaker” on the underspecified routine prompt, missing its intended software meaning. The evaluation keeps those cases in the denominator. The semantic gain qualified. Incomplete routine coverage keeps automatic routing experimental and disabled in the release build. The app's **Model** menu exposes manual **Deep Reasoning · Inkling** when its verified local runtime is available. GPT-OSS remains the regular default.

## Latency and memory

| Observed path | Turns | Median completion | Median first visible text | Peak worker RSS |
|---|---:|---:|---:|---:|
| Baseline GPT-OSS, cold | 1 | 18.493 s | 17.000 s | 8.801 GiB |
| Baseline GPT-OSS, warm | 12 | 20.445 s | 5.289 s | 9.771 GiB |
| Routed GPT-OSS, newly loaded | 1 | 10.939 s | 9.666 s | 8.705 GiB |
| Routed GPT-OSS, warm | 3 | 6.111 s | 4.198 s | 9.741 GiB |
| Routed Inkling, after switching | 2 | 145.929 s | 81.760 s | 10.725 GiB |
| Routed Inkling, warm | 4 | 145.849 s | 92.854 s | 10.778 GiB |
| Routed GPT-OSS, after switching | 2 | 46.676 s | 14.875 s | 10.298 GiB |
| Clarification without inference | 1 | 0.206 s | 0.031 s | — |

Switch groups give elapsed response times including worker replacement and model startup. Treat them as end-to-end times for the measured turns. The optional path never kept two workers resident. Memory pressure stayed normal and the app observed zero swap growth in both arms. GPT-OSS first-visible medians exclude the one answer that never produced visible text. A worker that was already resident could remain idle during a model-free check.

## Speed calibration

The public trace case tested a fresh process for each profile. The weight, placement, context, prompt and decode settings were fixed. The only inference setting changed was the batch size. Both profiles rendered the same final answer byte for byte, generated 548 samples, stayed within normal memory pressure and observed zero swap growth.

| One public trace turn | Batch 128 | Batch 256 |
|---|---:|---:|
| Open native bridge | 73.059 s | 74.598 s |
| From model ready to prefill finished | 50.420 s | 29.076 s |
| First visible text | 166.997 s | 147.190 s |
| Completion | 235.875 s | 215.764 s |
| Decode | 5.238 samples/s | 5.235 samples/s |
| Peak worker RSS | 10.493 GiB | 10.363 GiB |

The larger batch improved the ready-to-prefill interval by 42% and total time by 8.5% on this case. Most of the savings came before generation. The release uses batch 128, which was the pinned profile for the signed held-out study. The calibration's newly signed disposable libraries also showed how costly first-time bridge loading can be. The installed runtime uses a stable separate path across launches.

The template-only probe rendered 24 synthetic prompts. It saved about 9.45 ms per repeat render with byte-identical output. That is small next to multi-second prefill and decode. The release retains the existing template rendering path. The installed MLX-LM 0.32.2 has no Inkling adapter. Alternate model weights were left outside this bounded calibration. [Calibration measurements](../benchmarks/deep-routing/calibration.json) [Runtime compatibility discussion](https://github.com/unslothai/unsloth/issues/18972)

## Mac app controls

The separately signed smoke app launched three times with isolated local history. The control run verified manual Inkling, explicit GPT-OSS override with experimental routing enabled, worker replacement in both directions, local preference persistence and permission bits, a single disclosed fallback for unavailable Inkling, cancellation, simulated memory-pressure and elapsed-cap stops, and a successful regular reply after a stop. It reloaded the saved visible answer and confirmed that model control markers were absent from the stored chat. Cancellation and guard injection released the worker without restarting inference.

The sandbox checks denied networking, unsanctioned file reads, writes and child processes. The signed app completed real inference under that same policy. The 151-test local regression suite passed with one optional live-model test skipped. No traffic or external inference was required for the turns. Model acquisition occurred separately during preparation.

## Limits

This is a one-device, one-run-per-arm evaluation. Answers are synthetic and scoring examines the visible response only. The study cannot establish general code reliability or production correctness. Model process RSS includes mapped pages and is distinct from total unified memory usage. Latency can change with model residency, available memory and macOS background activity. The native app remains read-only. The test verifier evaluates only bounded examples and does not execute model-supplied commands.
