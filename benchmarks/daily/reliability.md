# Recovering the 2.3 chat defaults

The comparison isolates the shipping default from the experimental repository workflow. The 2.4.1 app starts with the 2.3 chat defaults. A repository snapshot and bundled technical notes are separate explicit choices. Guided and Concise remain saved preferences. They add presentation guidance when explicitly chosen.

## Development ablations

Use the 2.4 worker at `8d30eaa` for all four profiles. The earlier pilot's Node and SQLite fixtures are development material. For each case, all profiles receive the same question, model and specialization. The comparison supplies the same short, authored prior exchange except in the no-history profile. The lookup query stays fixed so dropping the prior exchange measures message context rather than changing the query.

| Profile | Project context | Bundled notes | Prior exchange |
|---|---|---|---|
| combined | Structured snapshot | On | Included |
| no-notes | Structured snapshot | Off | Included |
| flat | Flat attachment | On | Included |
| no-history | Structured snapshot | On | Omitted |

For Node, score one criterion for explicitly controlling the false-write and drain event sequence and one for asserting exactly one write and acknowledgement after drain. For SQLite, score one for the stale snapshot remaining until the old transaction ends and one for rechecking availability in a new transaction before decrementing. Record contradictions even if answers contain the expected phrases. Two cases and one run per profile can expose failure modes. The results do not isolate a general effect for a context source.

## Frozen comparison

The [held-out cases](reliability.json) were frozen before running the development ablations and before changing the defaults. SHA-256 `8b639577faecafbad03068daf6c6d77b197d39b73ae6dd08e98bec4eb4db67e2`. The harness sends only the code and questions to the model. It feeds each local model its own earlier visible answers in the same conversation. Both builds see the same flattened file text, keep bundled notes off and use the native GPT-OSS 20B MXFP4 model and its existing greedy decoder, input limits, output cap and 120-second guard. Keep one worker active at a time. Leave an incomplete or timed-out response in the denominator.

Grade each of the two criteria per turn, report follow-ups separately, then inspect each source location and any statements about facts beyond the provided files. For coding behavior, run the fixed drain and outbox checks and compare suggested code with their invariants. The checks execute only fixture code. It never runs model output. Report latency, timeouts, retries, swap change and peak child RSS. RSS is a host process measurement and does not represent total unified memory.

```sh
for scenario in stream sqlite; do
  for profile in combined no-notes flat no-history; do
    python3 -BI benchmarks/daily/evaluate_reliability.py /path/to/2.4/AgentForge.app "$profile" --dev-case "$scenario" > "$scenario-$profile.jsonl" 2> "$scenario-$profile.stats"
  done
done
python3 -BI benchmarks/daily/evaluate_reliability.py /path/to/2.3/AgentForge.app fresh > baseline.jsonl 2> baseline.stats
python3 -BI benchmarks/daily/evaluate_reliability.py /path/to/2.4.1/AgentForge.app fresh > candidate.jsonl 2> candidate.stats
node benchmarks/daily/check_behavior.cjs
```

The paired check tests the restored default. It leaves the richer opt-in path outside the promotion claim. Model results illustrate the cases shown and do not certify general correctness.

## Development results

| Profile | Node test | SQLite retry | What changed |
|---|---:|---:|---|
| combined | 0/2 | 0/2 | The reference reached both prompts. The Node answer contradicted itself about write count. The SQLite patch reread inside the stale transaction. |
| no-notes | 1/2 | 0/2 | The Node answer explicitly emitted drain but still asserted two writes. The SQLite answer repeated the stale-transaction error. |
| flat | 0/2 | 0/2 | The Node answer cited the correct rule and still proposed a second write. The SQLite answer offered `BEGIN IMMEDIATE` while also claiming that a reread in the original transaction fixed the problem. |
| no-history | 0/2 | 1/2 | The Node mistake persisted. The SQLite answer proposed rereading in a new write-intent transaction, but left the old snapshot's lifetime implicit. |

All eight development responses completed. These ablations rule out a single context switch as a reliable repair for the tested failure patterns. Even a correct source receipt can accompany a contradictory answer. They do not establish which context addition caused the regression in the earlier six-turn experiment. The conservative change restores the 2.3 defaults and leaves the richer context opt-in.

## Held-out results on the 24 GB M5

The two builds returned identical visible answers and matching prompt token counts on all six turns. Routing and prompt text also matched on eight fixed request comparisons, including the six attachment shapes with fixed histories and two ordinary chat shapes. This supports restoring the default without claiming an intelligence improvement.

| Fresh scenario | 2.3 | 2.4.1 default | Observation |
|---|---:|---:|---|
| Drain diagnosis | 1/2 | 1/2 | Correct one-write patch. The explanation omits that the first call accepted the chunk and calls waiting a retry. |
| Drain follow-up | 1/2 | 1/2 | Controls the drain event, but tests a second write and omits the assertion against premature acknowledgment. |
| Receipt diagnosis | 0/2 | 0/2 | Identifies the delivery tag lookup, then mistakes the changing delivery tag for a stable deduplication key. |
| Receipt follow-up | 1/2 | 1/2 | Finds the crash window. Suggests atomicity alongside an unsafe receipt-first alternative without establishing what storage actually guarantees. |
| Outbox diagnosis | 1/2 | 1/2 | Finds the edit written during upload. A second read followed by a broad delete still loses it. |
| Outbox follow-up | 1/2 | 1/2 | Names missing partial-success evidence and keeps ambiguous rows queued. Omits an idempotent retry strategy. |
| **Total** | **5/12** | **5/12** | Follow-ups **3/6** in both builds. |

All three initial answers included resolvable source locations. Their explanations still contained technical mistakes. The synthetic behavior checks confirmed that the suggested drain patch meets the write invariant and that the outbox suggestion fails to retain the concurrent edit. The checks also verified that deleting only acknowledged rows retains it. The actor, queue, acknowledgments and fixtures are synthetic.

| Measure | 2.3 | 2.4.1 default |
|---|---:|---:|
| Completed turns | 6/6 | 6/6 |
| Median wall time | 25.41 s | 16.58 s |
| Peak child RSS | 9.437 GiB | 9.753 GiB |
| Swap increase | 0 MiB | 0 MiB |
| Retries / timeouts | 0 / 0 | 0 / 0 |

These are single, sequential local runs with the same model and matched prompts. Timing can vary with host load and cache state. The result supports quality parity on this set and leaves the earlier repository-mode regression unresolved. One person authored and scored the cases.
