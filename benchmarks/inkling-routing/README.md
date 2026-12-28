# Inkling optimization and routing gates

See the [registered protocol](protocol.md), [frozen inputs](questions.json) and [rubric](rubric.json). This uses the same 24 GB Mac, pinned b13723 Apple Silicon engine, Inkling UD-IQ4_XS and existing GPT-OSS 20B MXFP4 baseline as the [phase diagnosis](../../docs/mac-phase-diagnostics.md). Keep the signed installed app and its weights intact. The candidate bundles are disposable and use a byte-identical copy of the existing worker sandbox.

Follow the [pinned bridge staging instructions](../phase-diagnostics/README.md) and verify the [Inkling artifact lock](../expanded-mac/artifacts.json). The original and concise variants both use 24 of 49 GPU layers, CPU-mapped experts, the 6,144-token Q8 cache, four CPU threads and the unchanged 1,536-token generation cap. Concise switches template effort from `low` to `none`. Use one worker at a time. Record thermal, CPU and memory safety outcomes and wait for normal pressure after unloading. Early exits, timeouts and incomplete coverage remain visible.

```sh
umask 077
study="$PWD/benchmarks/inkling-routing"
phase="$PWD/benchmarks/phase-diagnostics"
assets=/absolute/path/to/verified-assets
out=/absolute/path/to/new/private-receipts
java_home=/absolute/path/to/verified/jdk/Contents/Home
mkdir -m 700 "$out"
bash "$phase/stage.sh" inkling normal "$assets" "$assets/Normal.app"
bash "$phase/stage.sh" inkling brief "$assets" "$assets/Brief.app"
# Only consider this narrower context if the recorded prefill warrants a trial.
bash "$study/stage.sh" compact "$assets" "$assets/Compact.app"

# Run calibration before the new inputs and choose the challenger on public cases only.
# Exact original-profile calibration receipts may be reused from the phase diagnosis.
python3 -BI "$study/run.py" "$assets/Normal.app" --instrumented --tune \
  --diagnostics "$out/normal-tune-native.log" > "$out/normal-tune.jsonl" 2> "$out/normal-tune.stats"
python3 -BI "$study/run.py" "$assets/Brief.app" --instrumented --tune \
  --diagnostics "$out/brief-tune-native.log" > "$out/brief-tune.jsonl" 2> "$out/brief-tune.stats"

python3 -BI "$study/run.py" "$HOME/Applications/AgentForge.app" \
  --diagnostics "$out/baseline-native.log" > "$out/baseline-heldout.jsonl" 2> "$out/baseline-heldout.stats"
python3 -BI "$study/run.py" "$assets/Normal.app" --instrumented \
  --diagnostics "$out/normal-native.log" > "$out/normal-heldout.jsonl" 2> "$out/normal-heldout.stats"
# Repeat the held-out command with the admitted challenger and a new receipt prefix.
python3 -BI "$study/behavior.py" "$out/baseline-heldout.jsonl" --java-home "$java_home" \
  > "$out/baseline-heldout-behavior.jsonl"

python3 -BI "$study/review.py" --blind --key "$out/review-key.json" --out "$out/blind.json" \
  "$out/baseline-heldout.jsonl" "$out/normal-heldout.jsonl"
```

Supply the selected challenger as the third receipt when available. Run `behavior.py` for each profile. Apply the fixed rubric to the anonymized open answers. Record grades as an object keyed by anonymized letter and case ID, each with two boolean `checks`, an `unsupported` boolean for an unsupported substantive claim, and an `evidence` boolean on the source cases. The behavior results supply the coding and SQL checks. Compute the paired gates with `review.py --grades "$out/grades.json" --key "$out/review-key.json" --out "$out/gates.json"`. The blind packet has no provider labels, timings or token counts. Keep the key, native stderr and raw receipts private.

Java checks use [the official temporary Temurin ARM64 JDK](https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.13.1%2B2/OpenJDK21U-jdk_aarch64_mac_hotspot_21.0.13.1_2.tar.gz), `199772678` bytes, SHA-256 `48067f2b7c958ed104a9d8a5749be7d25220b0a356b4d2d1bcfaab3e16ad0b14`. Extract it in a new directory after verification. Use the existing locked TypeScript dependencies and a supported local Node. Java compilation disables annotation processing, and compilation and execution use a new macOS sandbox with no network, fixed CPU and output limits, and writes confined to the fixture. TypeScript uses the existing production test sandbox. Python runs AST-only in the existing bounded subset and SQL uses the existing in-memory authorizer. The verifier treats missing or incomplete output as a failed case. It never sends any fixture result, expected answer, or score to the worker. The preregistered Python interpreter does not accept boolean short-circuit expressions. For a separate functional cross-check, run `python3 -B "$study/python_sandbox_check.py" <receipt>` on macOS. This reuses the same fixtures and AgentForge sandbox without replacing the primary scores.
