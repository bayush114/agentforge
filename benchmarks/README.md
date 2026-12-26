# Can AgentForge help with real application code?

This is a small development benchmark on an Apple M5 with 24 GB unified memory. Eight repository questions use a fixed subset of two personal projects. Four repairs use extracted functions, injected defects or new requirements, and synthetic inputs. Nothing runs against an account, production database or real deployment.

## Results

| Four-bit Qwen3.5 9B | Read rubric | Edit checks | Total | Median seconds | Max MLX GiB | Extra proposals |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| M2 baseline | 3/8 | 2/4 | 5/12 | 43.06 | 6.20 | 2 |
| M3 first evaluation | 5/8 | 2/4 | 7/12 | 17.37 | 6.14 | 3 |
| M3 latest observation per case | 6/8 | 3/4 | 9/12 | 17.33 | 6.14 | 2 |

The third row combines the first M3 pass with **three targeted reruns** after inspecting failures. It replaces J2, N2 and J5 even where the answer stayed wrong. It is a development score on known tasks. It is not an independent evaluation. The answer budget changed from 1,024 tokens to 512 and the new prompt requests short answers. Speed gains include shorter answers. N5's baseline refusal is included in latency. No claim of general speedup or accuracy follows from a single sample.

[Measured rows and unedited model answers](results.json) include incorrect statements. Read scores reflect a manual check of the specific facts in [the rubric](portfolio.py). Credit is given for a corrected conclusion containing all required facts, even where earlier reasoning, extra advice or some citations were wrong. A pass does not certify the whole answer. Reviewers can rescore independently. Edit checks require an applied change to the expected number of modules, preservation of the archive fixture and a fresh held-out test run. No regex or model grades the prose.

| Case | Task | M2 | First M3 | Rerun | Observations |
| --- | --- | --- | --- | --- | --- |
| J1 | Explain Lever pagination | Fail | Pass | | New answer found 100 items, 50 pages, the short page exit and the exception. |
| J2 | Debug timestamp updates on a duplicate import | Pass | Fail | Fail | Baseline corrected its initial confusion. Both M3 answers conflated ingestion with manual edits. Check the conflict guard and null or older timestamp predicate in [main.py](https://github.com/bayush114/job-compass/blob/4e7809a96bca72b06a5279660584b90f5c64a4c6/backend/main.py#L153-L163). |
| J3 | Review a removed optimistic write guard | Pass | Pass | | Both identified the lost update and version predicate. Disregard the baseline's locking advice. |
| J4 | Design an adapter with transactional failure handling | Fail | Pass | | M3 located normalization and failed-run rollback. Its proposed provider already exists and its rollback citation points at a success commit. See [the exception path](https://github.com/bayush114/job-compass/blob/4e7809a96bca72b06a5279660584b90f5c64a4c6/backend/main.py#L312-L324). |
| J5 | Refactor URL identity without breaking source IDs | Pass | Fail | Pass | Two invalid Python proposals were rejected. Omitting redundant hints for a fully visible single source restored the repair. |
| J6 | Trim IDs at two Python boundaries | Pass | Pass | | M2 needed a second proposal. Both preserved integer IDs. |
| N1 | Explain two migration indexes | Fail | Pass | | Exact names and ordered columns found. The index alone does not generate sequence numbers. |
| N2 | Trace overlapping periodic sync | Fail | Fail | Pass | Initial M3 found the 30-second timer but missed the immediate retry loop. The follow-up cited [the loop](https://github.com/bayush114/next-set/blob/36a1ea2bcfd50c7a53d8183f30dbac4b14c137f1/app/tracker.tsx#L233-L265). |
| N3 | Review a weakened acknowledgement check | Pass | Pass | | M3 initially gave a wrong-length example, then corrected to an equal-length mismatched ID list and restored membership validation. |
| N4 | Design idempotent upload recovery | Fail | Fail | | Baseline truncated. M3 suggested a regression test but omitted the composite key and explicit acknowledgement validation. |
| N5 | Repair UTF-8 upload capacity | Blocked | Pass | | 30,108 input bytes. M3 used 4,814 excerpt characters, rejected one proposal, then passed visible and hidden tests. |
| N6 | Repair progression and repeat logic in two TS modules | Fail | Fail | | Both exhausted the two-proposal limit. M3 rejected one response and the next candidate failed its checks. |

## Additional design check

Outside the scored set, a synthetic Java writer inserted into a table with a plain `CREATE INDEX` over account and external ID. The first design answer incorrectly claimed that the index prevented duplicates. After adding a declaration check to `/design`, the same local model correctly identified the non-unique index and the race in a pre-insert check. The terminal verified the SQL line and Java insert line against its excerpts. This single retest is separate from the 12 tasks and does not establish general SQL correctness.

## Precision comparison

The optional [8-bit MLX checkpoint](https://huggingface.co/mlx-community/Qwen3.5-9B-8bit) uses the same 9B model at higher precision. Both variants used the same five tasks and matching prompt paths. The four-bit column uses the latest observations above.

| Model | J2 | N2 | J6 | N5 | N6 | Total time | Median | Max MLX | Extra proposals |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 4-bit | Fail | Pass | Pass | Pass | Fail | 156.09 s | 21.67 s | 6.14 GiB | 2 |
| 8-bit | Fail | Pass | Fail | Pass | Fail | 198.55 s | 26.00 s | 10.21 GiB | 1 |

Keep four-bit as the default. Eight-bit solved N5 in one proposal but called `.strip()` on an integer before conversion in J6. Visible tests passed there and the independent holdout caught the bug. Both variants missed the duplicate-import guard and exhausted N6. Model load took 5.85 seconds for eight-bit and 1.93–3.31 seconds across the two M3 four-bit batches. A larger [Devstral Small 2 checkpoint](https://huggingface.co/mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit) would take roughly 15 GB for weights alone. It was screened for memory headroom and was not run.

## Reproduction

Use a trusted Apple silicon Mac. Follow the [installation guide](../README.md#install) first. From the AgentForge root, place public clones of [Job Compass](https://github.com/bayush114/job-compass) and [Next Set](https://github.com/bayush114/next-set) beside this checkout under their repository names. Only the specific committed blobs at the two SHAs in `PINS` are read. Working changes are ignored. The harness keeps line numbers while omitting sections of the backend and adds working changes only in two disposable review cases. This is a source-slice test, not a full application build.

```sh
projects="$(dirname "$PWD")"
.venv/bin/python -I benchmarks/verify.py --projects "$projects"
.venv/bin/python -I benchmarks/portfolio.py --agent . --projects "$projects" > current.jsonl
./forge download --model 9b-q8
.venv/bin/python -I benchmarks/portfolio.py --agent . --projects "$projects" \
  --model 9b-q8 --cases J2 N2 J6 N5 N6 > higher.jsonl
```

For historical comparisons use new, empty worktree paths. Never point `--agent` at a checkout you do not trust. It loads controller code from that path. Use the same Python environment for both. The historical controller needs its own test dependencies.

```sh
git worktree add --detach ../forge-m2 8d9d80515a34158e64d88e4c8240a154386efdcc
git worktree add --detach ../forge-first 898d35f878c19a20866b26869b1f255a69ab08f9
for controller in ../forge-m2 ../forge-first; do
  uv pip install --target "$controller/.pytest-deps" -r "$controller/requirements-test.lock"
  npm ci --prefix "$controller" --ignore-scripts --no-audit --no-fund
done
.venv/bin/python -I benchmarks/portfolio.py --agent ../forge-m2 --projects "$projects" \
  --cases J1 J2 J3 J4 N1 N2 N3 N4 > baseline-read.jsonl
.venv/bin/python -I benchmarks/portfolio.py --agent ../forge-m2 --projects "$projects" \
  --cases J5 J6 N5 N6 > baseline-edit.jsonl
.venv/bin/python -I benchmarks/portfolio.py --agent ../forge-first --projects "$projects" > initial.jsonl
.venv/bin/python -I benchmarks/portfolio.py --agent . --projects "$projects" --cases J2 N2 J5 > followup.jsonl
```

The working builds measured correspond to the M3 retrieval and prompt changes in `898d35f` and `bbe6bfa`. Subsequent formatting, reference display, memory checks and token-overflow handling were tested separately. The benchmark records one local load per process. Each row times the controller including retrieval, generation, approved primary tests and application, excluding fixture creation, model load, human review and held-out scoring. MLX cache and peak counters reset per task. GiB measures peak MLX allocation, excluding host tools and unrelated processes. A blocked task with no model calls can show zero. Generation uses greedy decoding. Output lengths, temporary paths, concurrent machine load and diagnostics can change measurements or edits across runs.

The harness simulates approvals only for its fixed temporary repositories. Approval gates in the interactive application are unchanged. Test copies run under the normal macOS sandbox. Journals stay under `~/.agentforge/runs`. Use only non-sensitive projects. Hosted CI exercises controller behavior with synthetic inputs and runs without model weights.
