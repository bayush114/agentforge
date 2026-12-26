# AgentForge v1 reliability check

**The candidate regressed on the fresh set.** Keep Qwen3.5 9B 4-bit. The release restores the M3 JSON edit prompt in place of the candidate's alternate TypeScript prompt. It retains source inspection, exact-match feedback on rejected proposals, privacy notices and the stricter compiler check. This conservative revision is covered by controller and sandbox tests. It has **no new held-out score** because these tasks have now been inspected. Do not use the candidate score as a measure of the revised release.

| Frozen version | Reads | Repairs | Total | Median s | Total s | MLX peak GiB | Retries |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| M3 `a7ce840` | 1/6 | 4/4 | 5/10 | 18.19 | 210.87 | 6.14 | 1 |
| M4 candidate `f654041` | 1/6 | 3/4 | 4/10 | 20.63 | 226.08 | 6.14 | 1 |

The one credited written answer on each side contains additional errors. Counting only fully reliable explanations would give zero of six on both sides. The measurements support using AgentForge with tests and direct source inspection. They do not support delegating correctness decisions to it. The task mix is intentionally small and insufficient for a general model ranking.

## What was measured

We froze [ten cases and a separate answer key](https://github.com/bayush114/agentforge/commit/ef118631a1028037382d015d593d9d676eba00f6) before editing the controller. The inputs are selected tracked blobs from [Job Compass](https://github.com/bayush114/job-compass/tree/4e7809a96bca72b06a5279660584b90f5c64a4c6) and [Next Set](https://github.com/bayush114/next-set/tree/36a1ea2bcfd50c7a53d8183f30dbac4b14c137f1). Review cases introduce a single working-tree change. Repairs use extracted functions, injected defects and synthetic data. There is no live database, account or network dependency. These are new tasks in familiar codebases, not unseen repositories.

The [prediction runner](reliability.py) creates one temporary Git repository per task. It does not import the [separate scoring module](score_v1.py). Read questions receive a source slice and the task. Repairs receive the implementation and visible test files. No answer key, hidden test, baseline answer or previous discussion is passed to the model. Each batch loads the same pinned Qwen3.5 9B 4-bit checkpoint once. Both controllers use greedy decoding, the same order and one request per question or up to two proposals per edit. Simulated approvals apply only to the disposable fixtures. No prediction is resampled.

Both prediction files were closed before scoring. The written answers were presented in shuffled pairs with version and timing labels removed. The same evaluator that designed the tasks checked the published criteria, so this is a blinded internal review, not independent third-party validation. A read pass requires the facts listed in the rubric. Incorrect additional claims and missing facts are reported separately. An edit passes only after application to all intended modules and a separate sandbox run with the visible and hidden tests. All four reference repairs passed and the original visible tests failed before measurement. Both batches are scored using the same M4 runner.

Measurements used an Apple M5 with 24 GB unified memory. Seconds include context selection, inference, candidate tests and local application. Model loading, repository preparation and post-run scoring are excluded. MLX peak is the allocator high-water mark after resetting counters for each case. This excludes host tools and is not total system memory. Single-run timings can vary with background load. Controller tests ran during portions of the measurements. A retry is a proposal after the first, including invalid or duplicate outputs.

## Case notes

| ID | Scenario | M3 | Candidate | Finding |
| --- | --- | --- | --- | --- |
| F1 | Ashby visibility and URL parsing | Fail | Fail | Both omitted non-Boolean flags, trailing slashes and query removal. |
| F2 | Compute a radar score | Fail | Pass* | Baseline truncated. Candidate reached 45 with correct adjustments, then proposed an unnecessary behavior change and an incomplete reproducer. |
| F3 | Review a final-attempt regression | Fail | Fail | Both missed the 1, 2, 4 second sleeps and eventual fallthrough to None. |
| S1 | Duplicate records and guest queues | Fail | Fail | The baseline attributed the pending entry to the discarded record. Candidate wrongly kept both for signed-in owners. |
| S2 | Diagnose stalled pagination | Fail | Fail | Neither traced the rejection before persistence and acceptance of an empty terminal page. |
| S3 | Review a cursor regression | Pass* | Fail | Baseline supplied the interleaving, refetch risk and maximum fix, but misstated the range and claimed an infinite loop. Candidate lacked a concrete example and claimed discarded records. |
| F4 | Reject Boolean posting identifiers | Pass | Pass | Both retained integer zero and link validation. |
| F5 | Reject lookalike domains | Pass | Pass | Both preserved genuine subdomains and canonical output. |
| S4 | Exclude incomplete workout sets | Pass | Pass | Both handled mixed sets, multiple days and templates. |
| S5 | Merge and order records across modules | Pass | Fail | Both made an initial syntax error. M3 recovered. The candidate kept stale rows, bypassed the shared comparator and exhausted its budget. |

\* Credit for the frozen requested facts only. Do not use these answers as implementation guidance. See [all predictions and timings](reliability-results.json).

## Earlier failures, separate development work

- **J2, duplicate imports.** The old retrieval mixed a manual edit handler with the insertion path. The new question scope emphasizes the actual conflict handler and conditional update. The first development answer still misstated RETURNING. A bounded AST extract now shows the branch, row predicate and assignments. In the final answer the numbered trace correctly described the skipped insert, no returned row, the supplied timestamp requirement, null or older timestamp and preserved payload and version. The opening sentence still contradicts that trace. Treat this as a partial result. A separate terminal note explains the conflict action. An in-memory SQLite test verifies equal, older, newer and null cases. See the [source](https://github.com/bayush114/job-compass/blob/4e7809a96bca72b06a5279660584b90f5c64a4c6/backend/main.py#L145-L163).
- **N4, acknowledgement recovery.** The answer identified the exact composite conflict target, the rejected incomplete acknowledgement, local pending-list removal and a lost-response retry test. The suggestion to resend only selected IDs is speculative. Retain full-batch retries unless independently justified. See the [client guard](https://github.com/bayush114/next-set/blob/36a1ea2bcfd50c7a53d8183f30dbac4b14c137f1/lib/sync-client.ts#L56-L68).
- **N6, two-file TypeScript progression.** The first run edited one module and then emitted invalid JSON. Expression hints produced a patch that passed visible tests while disabling progression, which the hidden suite caught. The final controller checks unused parameters. It still chose the first set's weight and repeated a failed patch. No autonomous pass. The actual Next Set source already implements the intended logic. The defect is seeded only in this benchmark.
- **Scoped recovery.** In a separate diagnostic, [two manually scoped requests](split_repair.py) were each limited to one proposal on the original synthetic exercise. The first module passed its targeted test. The second generated a missing brace and the compiler blocked it. No end-to-end model success is claimed. The [reference patch](verify.py) is available for comparison. A separate controller run using the known correct substitutions passed both visible and held-out tests and rolled both files back cleanly. This only verifies the application and rollback path.

## Privacy and daily use

The filter excluded seven otherwise eligible Job Compass files by content and two in Next Set during the local audit. Job Compass's main module has five matching lines, including one harmless standard library import and other matches in configuration and authentication code. A blanket exception would be unsafe. The controller retains whole-file exclusions and displays only an aggregate count. A sanitized benchmark excerpt does not make its full source eligible for daily use. No bypass was added. Keep sensitive data out of projects used for inference.

For important changes, reproduce the failure first. Include a positive example of the behavior that must survive. Add a distinct existing test via `--regression` for a second gate. For future ledger work, keep financial examples synthetic and test replay, reversal, rounding and balance invariants independently. Review exact predicates before trusting a model explanation.

## Reproduce

Complete the [Mac setup](../README.md#install) and put public clones of the two application repositories beside AgentForge. The pinned objects must be available locally. Run from the current AgentForge root with fresh worktree locations.

```sh
projects="$(dirname "$PWD")"
git worktree add --detach ../forge-before-v1 a7ce8407be2573640e04ca72c39ed244646d74e7
git worktree add --detach ../forge-v1 f6540414a14ade4f19749fb2b0fc1d4e8346c204
for controller in ../forge-before-v1 ../forge-v1; do
  uv pip install --target "$controller/.pytest-deps" -r "$controller/requirements-test.lock"
  npm ci --prefix "$controller" --ignore-scripts --no-audit --no-fund
done

.venv/bin/python -I benchmarks/score_v1.py --projects "$projects"
.venv/bin/python -I benchmarks/reliability.py --projects "$projects" --agent ../forge-before-v1 > before.jsonl
.venv/bin/python -I benchmarks/reliability.py --projects "$projects" --agent ../forge-v1 > after.jsonl
.venv/bin/python -I benchmarks/blind.py before.jsonl after.jsonl --key labels.json > pairs.txt
for batch in before.jsonl after.jsonl; do
  .venv/bin/python -I benchmarks/score_v1.py --projects "$projects" --predictions "$batch"
done
```

Only use trusted controllers and locally generated predictions. The scorer executes proposed source in the same restricted test runner. Review the six pairs in `pairs.txt` against the frozen criteria and record A/B grades before opening `labels.json`. The key lists the version for A then B in each pair. The JSONL files contain source and model output. Keep them private until reviewed. The [published observations](reliability-results.json) include incorrect model output for auditability.
