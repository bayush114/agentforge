# AgentForge Phase 4 · Initial trial estimate

Prices reviewed December 27, 2026. The initial comparison uses the same 12 sealed synthetic prompts across five configurations. Mac execution and all offline preparation cost $0 in provider charges. Actual provider availability, rate, taxes and final usage are unverified until the approved run.

| Line item | Time or tokens | Estimate | Controller maximum |
|---|---|---:|---:|
| Runpod Secure L40S 48 GB | 75 minutes at listed $1.09/hr | $1.36 | $1.50 at $1.20/hr |
| Runpod Secure H100 PCIe 80 GB | 90 minutes at listed $2.89/hr | $4.34 | $4.50 at $3.00/hr |
| Claude Sonnet 5.6 | 12 requests, up to 3,000 input and 1,536 output tokens per request | $0.26 | $0.25632 |
| Claude Opus 5.6 | Same request cap | $0.51 | $0.51264 |
| Ephemeral disk and stop-delay allowance | 60 GB and 90 GB disks, no persistent volumes | $0.25 reserved | $0.25 reserved |
| Contingency | Rate race, taxes, cleanup delays and rounding | $1.48 reserved | $1.48 reserved |
| **Planned upper budget** | | | **$8.50** |

Compute plus maximum token usage at listed rates is **about $6.47**, before small storage charges, tax or delays. The exact local admission arithmetic at the allowed rates totals $8.49896 including reserves. Runpod compute and running disk are listed as metered per second. At $0.10 per GB-month, those disks cost roughly $0.03 at the maximum windows under 730-hour proration. Stop may take roughly 90 seconds, so the controller budgets cleanup time and requests termination early. Claude figures use $2 input/$10 output per million tokens for Sonnet and $4/$20 for Opus. Thinking is included in the output cap. Actual per-vendor invoices can differ from estimates. [Runpod public GPU rates](https://www.runpod.io/pricing) · [Storage and billing](https://docs.runpod.io/accounts-billing/billing) · [Anthropic published rates](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6)

**Approval scope.** Plan fingerprint `29c79a0d4ad956c14df3058618612ad82c733b9e9368c2d1e91cb41cf616b9ab`. One L40S Pod, one H100 PCIe Pod, 12 Sonnet messages and 12 Opus messages. No additional credits or top-ups. No substitutions or retries that create a second resource. Price and time ceilings are embedded in [the manifest](../benchmarks/scaling/trial.json). The original Mac 2.2 configuration is the offline baseline. The controller aborts when a quote, token limit, model ID, runtime or cleanup condition fails. Do not launch if funding is insufficient or actual account terms exceed the approval.

**Free Mac baseline.** All 12 replies completed with visible text. Median finish was 43.69 seconds, with 63.01 seconds for the slowest request and 490.79 seconds total. The worker peaked at 9.89 GiB RSS, with no final swap growth. Of the four private coding cases, one passed, two failed behavior tests and one returned an invalid patch. The frozen tests rejected the four starting implementations and passed all four separately written reference repairs. Semantic and evidence ratings remain sealed for joint review.

**Hardware decision.** The paid comparisons have not run. The Mac data alone cannot establish that larger GPUs offer enough improvement to justify hardware. The frozen evaluation separates semantic correctness, evidence, executable repairs, latency, setup and billing, and gives predeclared thresholds for a follow-up decision. [Trial and scoring instructions](../benchmarks/scaling/README.md)
