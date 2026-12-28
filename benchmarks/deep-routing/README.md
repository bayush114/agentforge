# Inkling integration evaluation

The [registered protocol](protocol.md) fixes the twelve root scenarios, two follow-ups and scoring criteria. The CLI prints synthetic answers and evaluation metadata. It should only be used with the supplied synthetic fixtures.

On an Apple silicon Mac with the two pinned native models installed, quit AgentForge first. Leave the network worker profile intact. Create a disposable runtime and signed build. Use a volume with enough space for a copy if the filesystem cannot clone files.

```sh
work="$(mktemp -d)"
umask 077
runtime="$HOME/Library/Application Support/AgentForge/Runtime"
mkdir "$work/runtime" "$work/results"
cp -cR "$runtime" "$work/runtime/Runtime"
shasum -a 256 -c benchmarks/deep-routing/fixtures.sha256
bash pilot/build.sh "$work/build" --smoke
app="$work/build/AgentForge.app"
codesign --verify --strict "$app"
bin="$app/Contents/MacOS/AgentForge"
export FORGE_SMOKE_ROOT="$work/runtime"
fixture="$PWD/benchmarks/deep-routing/questions.json"
"$bin" --routing-study "$fixture" baseline > "$work/results/baseline.log" 2>&1
"$bin" --routing-study "$fixture" route > "$work/results/route.log" 2>&1
"$bin" --routing-controls > "$work/results/controls.log" 2>&1
```

The smoke build uses a separate identifier and owner-only temporary conversation files. The app opens a disposable window and uses its regular worker supervisor. Between models, the app must release the first worker and start a new one. Every log should end in `complete`. Retain incomplete turns and stop notices as data. Peak RSS is the high-water observed worker process resident size sampled by the app, and can include mapped pages. Unified memory allocation and the rest of the system can differ from that figure.

Use `score.py BASELINE ROUTE KEY --blind SHEET` before examining any model labels. Grade the randomized A/B answer sheet in a separate file with entries like `{"case":{"A":{"criteria":[1,0],"unsupported":1},"B":{"criteria":[1,1],"unsupported":0}}}`. Add `"grounded": 0` or `"grounded": 1` to each extract, lease-trace and incident judgment, requiring valid pointers to all decisive evidence for the case. Treat valid source pointers and the interpretation of those pointers as separate judgments. Record specific unsupported claims or missing evidence in the evaluation report. Reproducible code checks use a bounded Python interpreter and a read-only in-memory SQLite evaluator. Supply the review with `score.py BASELINE ROUTE KEY --reviews REVIEW` after grading.

Run the template-only probe with the configured runtime's Python and the verified Inkling file. It compares fresh Jinja compilation to reuse of the compiled template. It loads no model tensors and checks that both forms render the same bytes. To compare prefill batches, use the earlier [phase diagnostics](../phase-diagnostics/README.md). Compile its instrumented bridge once with the default batch of 128 and once with `-DFORGE_PREFILL_BATCH=256`. Pin the same weight file, placement, context, effort and samples. Run `python3 benchmarks/deep-routing/calibrate.py TRIAL_BUNDLE NEW_DIAGNOSTICS_FILE` on both profiles for the same earlier public trace case. The runner uses pressure, swap, thermal and time guards. Keep the held-out study separate from tuning.
