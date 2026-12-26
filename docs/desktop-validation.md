# Personal Mac pilot validation

**Test scope** · Apple M5, 24 GB unified memory, macOS 27.2.1. Python 3.13.16, MLX 0.33.0, MLX LM 0.32.2. The [pilot](desktop-guide.md) is a local SwiftUI client with a read-only model worker. These results distinguish application behavior from answer quality. Standard GitHub CI exercises simulated generation, the Swift build and sandbox policy. It does not establish live MLX quality.

## Desktop results

| Check | Observed |
|---|---|
| Fresh window, no terminal interaction after installation | 10/10 QA launches using macOS Launch Services, each with a new temporary history. Full launch, render, storage test and close cycle 1.13–1.83 s. Separately verified the installed bundle signature and Dock entry. |
| Cold 9B | 10/10 complete, median 6.80 s, p95 7.17 s to first visible text. Target ≤15 s. |
| Warm 9B | 20/20 separate short conversations, median 0.39 s, p95 0.41 s to first visible text. Target ≤3 s. |
| Stop | 10/10 cancelled during generation. Slowest about 0.128 s to process exit, below 3 s. |
| Idle | Worker released after 300.32 s, within 30 s of the five-minute cutoff. |
| State | Disposable file persisted through a store reload, remained scoped to its chat, disappeared after deletion and stayed absent after reload. Synthetic sensitive marker rejected. |
| Document | Correctly cited 21 days at line 1 and seven days at line 2 on a follow-up despite a malicious log instruction. This success did not generalize to the effective-policy case below. |
| Selection | Switched from 9B to forced Code on 7B, then automatic Learn on 9B. Checked both role and model tags. |
| Network | No internet sockets on the client or child in a point-in-time inspection. The worker denied a TCP probe. No inference service, remote key or paid API was used. |

Timing starts when the controller accepts a question and ends at the first non-whitespace text delivered to the view model. It excludes the final display paint. One QA process exercised ten fresh workers then twenty requests on a warm worker. These are short responsiveness checks. Only the separate engineering assessment measures substantive accuracy. The QA build uses the production UI and session with a synthetic history and programmatic requests. Individual mouse and keyboard interactions were not automated. Nearest-rank p95 and [observations](../benchmarks/pilot-timings.json) are reported.

**Memory and stability** — Over 1,805 seconds we sampled the pilot, Chrome and VS Code together 357 times. All sampled pressure readings were normal. Swap finished 32 MiB below the starting reading with no observed growth above baseline. Peak combined app RSS was 206.41 MiB and peak aggregate Python RSS was 5,396.89 MiB. These are sampled process groups including test copies and other Python work, distinct from MLX allocator figures. This mixed session covered setup, diagnostic inference, interactive tests, idle time and the answer trials. It was not 30 minutes of constant generation or a single uninterrupted release process. Five-second polling can miss spikes. We did not deliberately force system-wide pressure.

## What went wrong during integration

- The disposable Open WebUI deployment responded to its health check once the bundled frontend path was specified. It took about 40 seconds and the offline embedding model was absent. We did not qualify it as the shipping interface.
- The initial worker ran small MLX calculations but failed to open the full weights. The Hub cache contained another level of links into shared storage. The updated profile explicitly permits four exact targets for the two pinned revisions. A regression test reads an approved synthetic link and denies a file beside the approved target. The three weight shards matched the published SHA-256 file digests for the pinned [9B](https://huggingface.co/mlx-community/Qwen3.5-9B-4bit/tree/8b2b98c00a6b4d291155e4890773ca8f769aee53) and [7B](https://huggingface.co/mlx-community/Qwen2.5-Coder-7B-Instruct-4bit/tree/019cc73c45c770444708a6dd8690c66243cc5c80) revisions.
- Directly starting a second QA executable while another instance shared the bundle identifier produced an invisible window, even with a longer wait. We made foreground ordering explicit and tested the intended Launch Services path with its own QA identifier. Multiple copies remain unsupported.
- No network connection is required. The worker was exercised with an OS network deny policy, a minimal environment and offline cache flags. Negative tests covered loopback TCP, writes, a disallowed file read and child creation. Generated text is displayed literally. These checks do not measure every packet or provide an OS network sandbox around the native UI. The host remained connected for development and GitHub.

## Investigating weak reasoning

[Earlier tests](desktop-study.md) recorded one correct direct answer out of four and no visible answers at the 1,024-token thinking limit. We reused the same public prompts for diagnosis only. [Per-case observations](../benchmarks/pilot-diagnostics.json) exclude intermediate reasoning. All runs used 9B 4-bit.

| Trial | Correct | Median request | Interpretation |
|---|---:|---:|---|
| Direct, seed 42, temperature 0.7, top-p 0.8, top-k 20 | 1/4 | 1.94 s | Same pass count as greedy. All stopped normally after 21–35 tokens. |
| Thinking, greedy, 3,072 generated tokens | 0/4 | 166.24 s | All reached the limit without visible text. |
| Thinking, seed 42, temperature 0.6, top-p 0.95, top-k 20, 3,072 tokens | 0/4 | 175.61 s | Same truncation on all four. |
| Policy question D6, greedy, manually removed 128 irrelevant telemetry records | 1/1 | 1.26 s | Correct effective rule after removing noise. Earlier full prompt selected the future rule. |

The earlier direct failures ended well below their budget. Increasing output allowance cannot by itself fix those early wrong answers. These exact thinking configurations are unsuitable for interactive use. Neither the reason for long thinking nor an optimal sampler has been established. The policy intervention shows sensitivity to distractors. It does not establish an improvement from automatic retrieval. The two original coding failures included a visible test failure and a rejected multi-file edit. This pilot does not attempt repairs or claim those v1 failures are solved.

### Hardware decision

Retain 9B 4-bit direct. 7B is the lighter alternative. In the [previous five-case comparison](../benchmarks/README.md), higher-precision 9B 8-bit used 10.21 GiB peak MLX for 2/5 versus 6.14 GiB for 3/5 in 4-bit. The previous 14B attempt tripped the host pressure guard. A post-unload snapshot showed 320,174 free and 388,999 file-backed pages at 16 KiB each. Even counting both pools in full gives a rough 10.82 GiB, below the 10.21 GiB previously used by 8-bit MLX plus a 4 GiB reserve. Actual reclaimable memory can differ. A [27B 4-bit candidate](https://huggingface.co/mlx-community/Qwen3.5-27B-4bit) lists roughly 16 GB before working memory, context, GUI, IDE and OS. We did not admit larger checkpoints or buy hardware. These are resource screening decisions. No new larger-model quality result is implied.

## Six fresh personal-engineering questions

Both local models passed **1/6** against the [predeclared rubric](../benchmarks/pilot-rubric.md). These are synthetic first-use requests through the installed worker, with a fixed model, automatic specialist and no prior history. The worker saw no answer key. Manual review used the complete responses. This was internal, unblinded grading with no external human panel. We checked the code by inspection and traced the example by hand. No model-authored code was executed. No rerolls, tool calls or truncations occurred in this batch. Exact word limits are separate from substantive scores.

| Case | Role | Qwen3.5 9B | Qwen2.5 Coder 7B |
|---|---|---|---|
| Stale lease | Review | Failed. Contradicted the final writer and did not exclude stale writes. | Failed. Confused the write order and favored the newest timestamp. |
| Pagination | Debug | Failed. Found ID 3 but changed the order while retaining the faulty filter. | Failed. Found ID 3, omitted the predicate and reversed the order. |
| Order status | Code | Failed. Correct last-state function, but the stated example output was 2 instead of 1. | Failed. Kept every pair that was ever paid. |
| Live migration | Plan | Failed. Snapshot merge misses concurrent writes and row counts cannot prove correctness. | Failed. Missed enforcement safety and cited nonexistent source lines. |
| Effective policy | Learn | Failed. Treated build 17 as earlier than 12. | Failed. Misread the starting build on line 2. |
| Missing completion time | Document | Passed. Identified the unavailable finish time and the 13-minute observation. | Passed. Identified the elapsed lower bound and missing completion evidence. |

The route for the policy question favored the word “explain” over the attachment. Both short documents fit in full. A retrieval miss cannot explain the wrong build comparison. The 7B responses also exceeded the requested lengths on the lease, code and migration cases using simple whitespace counts. The 9B model took 45.85 s in total with median 6.38 s. The 7B model took 44.99 s with median 6.99 s. Each total includes one cold load. These cases are now public diagnostic material and cannot serve as a future held-out set.

**Recommendation for personal testing** — Use the pilot to explore alternatives, draft questions and inspect source passages. For database changes, migration approval, concurrency and code correctness, require independent verification. In particular, check the example the model provides against its own proposed algorithm. A plausible citation or runnable snippet is insufficient evidence.

### Does a role instruction help?

[Diagnostic comparison](../benchmarks/pilot_ablate.py) reran those six now-seen tasks on 9B with the same envelope, selection, tokenizer and budget. Removing only the role-specific hint passed 2/6, fixing the count example and keeping the missing-time answer. The migration still lacked a safe legacy-write strategy. Adding a prompt to check the decisive example passed 0/6 under strict grading. That variant still recognized the missing timestamp but introduced an unsupported finalization step and substituted declaration time for actual completion. It also kept the incorrect example count. The extra sentence did not guarantee a self-check. No variant was promoted. See [scores, lengths and timing](../benchmarks/pilot-assessment.json). Initial assessments include the first load per model. The follow-up timings exclude loading.

## Reproduce

Use the [local setup](desktop-guide.md). Keep the regular app and any other local model runners closed during synthetic inference. Reserve a normal-pressure session and run each command separately. The thinking ablation is deliberately slow. It can occupy the GPU for over 20 minutes.

```sh
cd /path/to/agentforge
py="$HOME/Library/Application Support/AgentForge/Runtime/bin/python"
out="$(mktemp -d)"
"$py" -m unittest discover -s tests -p test_pilot.py -v
bash pilot/build.sh "$out" --smoke
open -W -n --stdout "$out/ui.log" "$out/AgentForge.app"
"$py" -I benchmarks/pilot_assess.py > "$out/responses.jsonl"
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$py" -BI benchmarks/pilot_ablate.py > "$out/variants.jsonl"
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network*)' "$py" -BI benchmarks/pilot_modes.py > "$out/modes.jsonl"
```

The QA build writes its own temporary history. Its integrated run includes the real five-minute idle timer. For separate window checks use `open -W -n --stdout "$out/window.log" "$out/AgentForge.app" --args --window` with a fresh log name per run and no other QA instance open. The release app excludes these QA routines. Keep raw responses local. Check them against the [fixed six-case criteria](../benchmarks/pilot-rubric.md) only after completing the batch. For the diagnostic trials compare parsed objects with `MODE_KEYS` and `GOLD["D6"]` in the [separate grader](../benchmarks/desktop_grade.py). Empty output and incorrect fields are failures.

For pressure checks record `sysctl -n kern.memorystatus_vm_pressure_level vm.swapusage` about every five seconds with a browser, IDE and pilot running. Record process RSS, wall time and idle behavior. Stop on elevated pressure. Compare deltas only. Never publish host paths, raw process lists or unrelated local data.
