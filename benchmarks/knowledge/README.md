# Local reference and subscription comparisons

## Documentation and local model settings

The [protocol](protocol.md) freezes the [eight questions and rubric](questions.json). Seven have one expected primary note, and one asks for an organizational policy the pack cannot know. The five marked questions use actual model generation in both variants. The first-use run uses the same Mac, weights and limit in both builds. Because response quality assessment was narrow and the reviewer created the cases, treat results as useful regression evidence.

```sh
# Build into unused private directories. Use a separate 2.2 checkout for the baseline.
bash /path/to/2.2/pilot/build.sh /private/path/base
bash pilot/build.sh /private/path/with-notes
python3 -BI benchmarks/knowledge/run.py /private/path/base/AgentForge.app baseline > baseline.jsonl
python3 -BI benchmarks/knowledge/run.py /private/path/with-notes/AgentForge.app notes > notes.jsonl
```

For the reasoning-budget diagnostic, copy the candidate bundle into another private path. Change only `reasoning_effort="low"` to `"medium"` in its bundled `pilot/native.py`, ad hoc sign the disposable copy, then use `run.py ... effort`. Do not modify the installed application. The runner uses the signed worker's filesystem, network, timeout and memory boundaries. Model deliberation stays in the worker's private channel. Record only visible replies. Evaluate the unchanged low answers for the same cases.

### Measured outcome

Apple M5 with 24 GB unified memory, same GPT-OSS 20B MXFP4 weights and read-only worker. The version-pinned source link and typographic citation handling were finalized after collecting predictions. Checks confirm the final version selects the same primary notes on all eight questions. The source URLs are displayed in receipts and are not part of the inference prompt. Ordinary 2.2 routing and prepared messages with notes off matched across ten inspected requests.

- The model-free lookup ranked the expected note first in **7/7** covered cases and abstained for the single uncovered request. The SwiftUI smoke run took **0.45 s** end to end for a covered query, including starting the worker, and **0.06 s** for the uncovered query. No model was resident.
- On the five paired model questions, the author marked the central conclusion correct in **3/5** baseline replies and **5/5** reference-enabled replies. All five reference replies cited a relevant note. This metric is separate from the correctness of all recommendations. All ten generations finished within their limits.
- Median time to completion fell from **50.55 s to 46.04 s**. The total measured request time fell from **334.94 s to 208.17 s**, including cold starts. Peak worker RSS was 9.31 GiB baseline and 9.85 GiB with notes. End-of-batch swap increased by 0.43 MiB in the notes run. The TypeScript case took longer with notes. The small sequential run is sensitive to warm-up, file cache and question mix.

| Case | Original GPT-OSS | With the same model and a note |
|---|---|---|
| PostgreSQL index | Central conclusion correct. Included questionable details about locks and timeout configuration. | Correctly identified the transaction constraint and invalid index. Its mention of looking for the validity column in `pg_class` was incorrect. |
| SQLite snapshot | Correctly rejected retrying in the stale transaction. Suggested checkpoint or busy-timeout behavior that does not repair a stale snapshot. | Cited the new-transaction and `BEGIN IMMEDIATE` remedies. Still suggested a busy timeout as a mitigation for this specific error. |
| asyncio timeout | Misattributed the delay to a blocked event loop and supplied an invalid mitigation example. | Correctly cited the wait for cancellation cleanup. The `create_task(shield(...))` example is invalid and shielding changes what gets cancelled. |
| HTTP If-Match | Incorrectly said it uses weak comparison. | Correctly required strong comparison, rejected the weak tag and proposed fetching and reconciling before retry. |
| TypeScript optional properties | Correctly distinguished omission from assigning undefined and compile-time checks from JSON validation. | Preserved those conclusions and cited the right reference, with confusing wording about the value type. |

**Medium effort did not justify a change.** On the same three reference cases, median completion was **73.56 s** at medium vs **46.04 s** at low. The medium run fixed the catalog-query detail, but still provided unsafe deadline advice and introduced a contradictory weak-tag explanation. Neither variant establishes that a generated recommendation is safe to apply. Retain the tested low-effort default and the existing faster model overrides. Use the source-only mode when an evidence lookup answers the question.

The [case metrics](results.json) preserve stop reasons and times. This is a targeted single-author comparison, without independent ratings or a broad software engineering competence claim.


## Independent subscription-based comparison

The owner has a separate frozen eight-case synthetic packet and a detached rubric under the private evaluation directory. It covers production debugging, architecture, SQL migration, repository tracing, reliability, evidence and output formats. It is independent of the deferred rented-GPU packet. The exporter materializes identical human-copyable messages; it performs no network action.

1. Open a fresh normal ChatGPT or Claude conversation for each case in the signed-in official UI. Pick the available model yourself and record its displayed name, mode, date and whether a fallback occurred. Use a fresh chat without project instructions or prior answers. Use temporary chat or the documented equivalent when available.
2. Paste only one case from the exported Markdown. Keep tools and search off when the product offers that control. Stop at the included plan cap. Do not purchase credits, enable extra usage, call an API, automate web controls, or tunnel an account session to AgentForge.
3. Copy the visible response and record `id`, `answer`, `stop` and optional `seconds` in one JSONL file per configuration. Keep model and usage notes separate. Treat unsupported controls, rate limits and UI changes as test conditions. Use `complete`, `length`, `timeout` or `error`. Do not retry a weak reply. Missing cases are counted separately.
4. Ask a reviewer who did not run the models to rate anonymized replies against the frozen rubric. Keep the mapping private until marks are recorded. Compare semantic items, evidence, material errors and latency separately. This packet does not exercise runnable grading. Keep coding-agent or API results separate from the chat-product comparison.

```sh
python3 -BI benchmarks/knowledge/manual.py export /path/to/packet.json > /path/to/prompts.md
python3 -BI benchmarks/knowledge/manual.py blind /path/to/packet.json /path/to/rubric.json \
  /path/to/review /path/to/chatgpt.jsonl /path/to/claude-sonnet.jsonl /path/to/claude-opus.jsonl
# Fill the marks template. Provider names are withheld from the reviewer.
python3 -BI benchmarks/scaling/score.py score /path/to/review/mapping.json /path/to/marks.json
```

No account sign-in, external inference or credit usage was exercised during setup. [Subscription guidance and model options](../../docs/local-engineering.md)
