# Phase 3 · Practical engineering intelligence

[User guide](desktop-guide.md) · [Benchmark protocol and inputs](../benchmarks/practical/README.md) · [Rental and provider estimates](benchmark-infrastructure.md)

Version 2.2 retains the Phase 2 prompts for open engineering questions. The test of broader evidence instructions performed worse, so it stays experimental. The release verifies explicit output shapes and can display a local example check alongside the model's answer. When reading a document it flags recognized citations outside the provided excerpts. These checks run within the existing worker sandbox.

## Structured output

An explicit typed result schema determines the JSON shape. The formatter can remove a fence or reorder values from an exact keyed object into a declared array. It validates values by type and preserves supporting lines. It cannot invent missing keys, infer aliases, generate a second answer or verify the truth of a value. Ordinary chat without a declared schema still streams normally. A structured reply is buffered through validation.

A retrospective replay applied a named positional contract to each of the six Phase 2 failures that already had the correct values in objects. All six then matched the original independent scorer. The aliases for that replay were supplied by the evaluator from the original objects. This measures repair given a matching contract. It does not claim automatic repair of arbitrary legacy prompts, and the application contains no benchmark field maps. The fresh comparison below is separate.

## Fresh practical engineering tasks

| Configuration | Semantic items / 24 | Open cases with both semantic items / 8 | Evidence / 12 | JSON format / 4 | Median completion |
|---|---:|---:|---:|---:|---:|
| Phase 2 | 16 | 4 | 4 | 0 | 35.29 s |
| Experimental prompt + checks in model context | 10 | 2 | 2 | 2 | 33.78 s |
| Shipped format-only replay of Phase 2 | 16 | 4 | 4 | 3 | Same generation timings |

The release uses the original prompts. All twelve prompts matched Phase 2 in a message-level comparison. The replay postprocesses the stored baseline replies and reuses the original evidence and semantic assessments. It measures the output transformation without more generation. The replay matched three fresh schemas and kept the invalid SQL reply visible. The baseline and experimental runs had no length or timeout stops and zero observed swap growth. Peak worker RSS was 9.98 and 9.94 GiB respectively. One experimental request ended normally with no visible answer. The timing includes load on the first case. No additional model calls are made for either deterministic check.

The open-ended result remains weak. Neither variant proposed an atomic generation check in the lease repair, a reliable concurrent migration or an adequate outbox fix. Both misinterpreted the recovery interval from 08:52 to 09:06 as disproving a deadline at 08:58. On the incident both withheld judgment, then gave tracing rules that could misattribute the underlying issue. The experimental prompt also introduced contradictions in a regional deploy-gate calculation.

[Per-case metrics](../benchmarks/practical/results.json)

## What the tool check can establish

The SQL, Python and transaction graph checks produced independently verifiable values of 54, [3, 27] and a non-serializable cycle. Putting those receipts in the candidate's prompt scored **3/6 semantic items** on the three tool cases versus **4/6** with the same prompt and the receipts omitted. Both achieved **1/3** on format and **0/3** on the full evidence criterion. One answer in each variant had no visible text. The checked SQL total appeared in the experimental answer, but the model still subtracted refunds from the invoice total and supplied an unsafe repair.

The release displays the locally computed result beside the answer. It does not use the result to change model prose. The citation check is deliberately limited to whether line references were visible to the model, including every line of a cited range. A reference can be in bounds and still fail to support a claim. The app supplies no general proof about a proposed system change.

## Scope

The benchmark uses synthetic requests and the same GPT-OSS 20B model and installed weights in both versions. It emphasizes lease fencing, concurrent schema migrations, incident diagnosis, tenant isolation, outbox recovery, recovery-time evidence and reporting correctness. The held-out comparison uses deterministic decoding, one attempt per case and unchanged safety limits. It measures the app's prompt, format and tool behavior together. The three-case verifier ablation isolates the added observation on those inputs. One Codex reviewer scored shuffled, identity-masked responses. The reviewer also authored the tasks, and response style or references to checked evidence could reveal the variant. No independent human review was performed. These small samples have limited statistical power.

The independent larger-model and Claude workflow was exercised with synthetic response fixtures. Actual rented GPU, Sonnet and Opus runs require separate authorization and remain unmeasured. No paid API calls or rentals were made.
