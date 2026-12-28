# Routine response reliability

A count-only replay against the installed GPT-OSS 20B runtime reproduced the missing Python answer from the 2.5.0 evaluation. The actual rendered request was 160 prompt tokens and used low reasoning effort. The model emitted an analysis header, reached 1,536 samples and finished without a final header. The run took 82.813 seconds, had normal final pressure and observed zero swap growth. The worker had no visible text for the Swift renderer. The original check path intentionally declines code-generation tasks because it only verifies a supplied example.

The candidate adds explicit final-artifact guidance to code requests that ask for a fenced answer. It preserves the user's task and keeps private channels, token caps and the wall timer in place. Exhaustion and early model stop now have distinct visible messages when no final content is available. The request stays reusable, and ordinary failure does not trigger another model call.

For short questions with known overlapping technical meanings, explicit context takes precedence. Recent user questions and names in a selected repository can resolve an otherwise unscoped definition. When the app cannot choose a meaning it asks locally and displays a clarification label. It ignores generated assistant text for classification and never treats source content as instructions. Explicit model selections bypass this classification. The initial list spans software and electrical breakers, proxies, closures, grounding and ports.

## The original regressions

The final signed candidate returned visible Python at 21.943 seconds and finished in 24.003 seconds with 181 samples. The old run emitted no final text. The candidate's answer counted decreases correctly on five inputs when calls were allowed, but its use of `range` and `len` failed both original strict behavior groups. The app surfaced an explicit syntax violation. An earlier candidate returned a conditional with a prohibited Boolean operator. The syntax receipt checks restrictions with an AST and never runs generated Python.

The original standalone circuit-breaker question produced a clarification in about 0.2 seconds without an inference call. Explicit HTTP and electrical prompts stayed on the ordinary model and produced definitions for their requested domains. The general clarification also handled an unscoped question about grounding.

## Batch calibration

Two earlier public cases qualified batch 256 as a candidate for the full signed study. The trace keeps the weight, prompt, greedy decoding, KV cache, context, threads and offload fixed. A fresh worker starts each arm, then keeps the model resident for the second prompt. Both arms completed both turns with byte-identical visible replies, normal pressure and zero observed swap growth.

| Case | Ready to prefill complete, 128 → 256 | First text, 128 → 256 | Total, 128 → 256 |
|---|---:|---:|---:|
| Uncertainty with evidence, cold worker | 47.542 → 27.113 s | 85.319 → 61.638 s | 130.198 → 106.327 s |
| SQL, warm worker | 16.654 → 13.105 s | 66.079 → 68.046 s | 80.587 → 84.973 s |

The reused bridge opened in 0.011 seconds at batch 128 and 0.038 seconds at batch 256. Earlier first loads of newly staged libraries took tens of seconds. The two public cases support a prefill gain. End-to-end gain depends on decoding and workload. The warm SQL case slowed despite faster prefill. Peak worker RSS was 10.246 GiB at 128 and 10.135 GiB at 256. [Machine-readable calibration](../benchmarks/routine-reliability/calibration.json)

## Fresh held-out comparison

Each arm answered the same 15 turns once. We held the registered criteria fixed and reviewed anonymized visible answers without timing or route labels. The same reviewer scored both arms. The Python, Java, TypeScript and SQL cases were scored by the restricted behavior harness. Neither arm received test expectations.

| Measure | Installed GPT-OSS baseline | Candidate with opt-in routing and batch 256 |
|---|---:|---:|
| Semantic criteria, all turns | 19/30 | 30/30 |
| Semantic criteria, difficult turns | 1/8 | 8/8 |
| Visible completions | 15/15 | 15/15 |
| Held-out code behavior groups | 8/8 | 8/8 |
| Source grounding on the incident case | Incomplete | Complete |
| Unsupported claims | 8 | 2 |
| Expected route decisions | regular reference arm | 15/15 |
| Peak worker RSS | 9.634 GiB | 10.314 GiB |
| Peak observed swap growth | 0.562 MiB | 0 MiB |

A definition without a domain prompted a short clarification on the candidate. The baseline chose networking for “proxy” and mathematics for “closure.” Both followed the JavaScript context in the scoped follow-up. Both identified the principle of an electrical breaker, then blurred a magnetic trip with the thermal mechanism. [Breaker mechanisms](https://www.se.com/us/en/work/featured-articles/what-is-a-circuit-breaker/)

The difficult gains came from distinguishing a lost acknowledgement from a failed commit, citing the connection-pool timeline and proposing a matched measurement, using an atomic publication mark for stale cache refreshes, and pairing quota consumption with the same keyed receipt. The candidate still described atomically committing an external object and database record without establishing a shared transaction boundary. Its proposed outbox supports a durable publication intent within a database transaction.

Baseline warm GPT-OSS turns took 14.190 s median to completion and 7.446 s to first visible text. Candidate warm regular turns on their own prompt subset took 7.912 s and 4.630 s. Three warm Inkling turns took 150.692 s to completion and 69.725 s to first visible text. The GPT-OSS-to-Inkling switch turn finished in 132.524 s with first text at 70.930 s, including worker replacement, model startup and inference. A final exact-arithmetic check used the local verifier. The small, fixed sample and differing route subsets limit comparisons across latency categories. [Aggregate measurements](../benchmarks/routine-reliability/measurements.json)

## Signed controls

The signed candidate verified manual Inkling, explicit GPT-OSS override, opt-in persistence, worker replacement in both directions, cancellation, a disclosed unavailable-model fallback, simulated memory/time stops, and a GPT-OSS reply after a stop. It reopened a temporary history and confirmed model control markers were absent. The worker used the existing deny-network policy. The full Mac suite ran 159 tests, with one optional live-model test skipped and no failures.

## Release decision

The strict original Python regression still fails on prohibited calls. This blocks promotion even with all fresh criteria met. The signed 2.5.0 Dock build and its manual Inkling profile remain the working release. The changes and batch-256 experiment are reproducible from source. A future release needs an independent check of the restricted code request and the same signed safety gates.

## Reproduction

The private fixture manifest fixes the questions and rubric separately from the earlier regressions. Use the [signed-app reproduction procedure](../benchmarks/routine-reliability/README.md) with a public synthetic set. The private benchmark includes hidden behavior tests for Python, TypeScript, Java and SQLite. The graders and rubric stay outside the application.
