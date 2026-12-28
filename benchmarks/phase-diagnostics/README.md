# Mac inference phase diagnosis

This study follows the [expanded Mac comparison](../expanded-mac/README.md) for Qwen3.8 27B UD-IQ4_XS and Inkling 2 Mini mainline UD-IQ4_XS. Both use the same b13723 llama.cpp build, 6,144-token Q8 cache and GPU placement as the preceding comparison. The existing signed AgentForge bundle, bundled worker policy and runtime remain the baseline. Both benchmark adapters are used only in disposable bundles.

## Frozen inputs and evidence

The eight [questions](questions.json) and [scoring checks](rubric.json) were frozen before the first inference or setting change. The SHA-256 digests are `1f0e1113401601610b1ba7e1ffc4bb36c3b8ce24f8ccbb47938c8847bab19662` and `984a1adaae6c093922b51c86ac292d5334d07e70435371be23a472a32ba3aed7`. The runner sends only the questions, synthetic attachments and the model’s own visible prior turns. The SQLite checks use the existing read-only, in-memory authorizer. The Python checks use the existing bounded interpreter and reject reassignment of the fixture input. Grade the open answers against the sources, format and recorded rubric. Only count completed responses toward full comparison.

## Stage an instrumented worker

Use an Apple Silicon Mac. Follow the pinned [artifact manifest](../expanded-mac/artifacts.json), size and SHA-256 checks. Stage only the two GGUFs needed here, with names `qwen38.gguf` and `inkling.gguf`. Use the installed b13723 engine or the release and headers in the [native lock](../../pilot/native.lock.json). When staging the engine, copy verified libraries from that release directory to `$assets/gguf-engine/llama-b13723` and let `headers` identify the verified include directory. Keep the initial AgentForge app and its copy of the weights intact.

```sh
umask 077
study="$PWD/benchmarks/phase-diagnostics"
assets=/absolute/path/to/private/verified-assets
headers=/absolute/path/to/verified/include
evidence=/absolute/path/to/new/private/receipts
mkdir -m 700 "$evidence"
python3 -BI "$study/bridge.py" "$assets/observed.cpp"
clang++ -O2 -std=c++17 -dynamiclib -Wl,-install_name,@rpath/inference.dylib \
  -I"$headers" -L"$assets/gguf-engine/llama-b13723" -Wl,-rpath,@loader_path/llama-b13723 \
  "$assets/observed.cpp" -lllama -lggml -lggml-base -o "$assets/gguf-engine/inference.dylib"
codesign --sign - "$assets/gguf-engine/inference.dylib"
bash "$study/stage.sh" qwen38 normal "$assets" "$assets/Trial.app"
python3 -BI "$study/observe.py" "$assets/Trial.app" --instrumented --screen \
  --diagnostics "$evidence/screen-native.log" > "$evidence/screen.jsonl" 2> "$evidence/screen.stats"
```

Run one model process at a time. The benchmark permits 420 seconds for the first turn, 180 for each warm turn, and 115 seconds without a phase or sampled token on instrumented workers. It uses the unchanged 1,536-token generation limit, the existing level-1 system pressure and 512 MiB swap-growth guard, and refuses an observed CPU or thermal throttle. CPU decoding stays at four threads. A stop kills the worker and records memory recovery. A raw diagnostic file belongs in private storage. Publish only timings, counts, verified compatibility information and synthetic final-answer grades.

A candidate must complete the public screen with visible, plausible final text and normal resources. Run the held-out questions by omitting `--screen`. Compare with the installed app on the same inputs:

```sh
python3 -BI "$study/observe.py" "$HOME/Applications/AgentForge.app" \
  --diagnostics "$evidence/baseline-native.log" > "$evidence/baseline.jsonl" 2> "$evidence/baseline.stats"
python3 -BI "$study/behavior.py" "$evidence/baseline.jsonl"
```

Cold phases are emitted by the disposable bridge and timed by the supervisor. The private native receipt also timestamps Metal library compilation and loading messages. Known compilation messages count as startup progress. The template receipt verifies which known control markers are single tokens and which are printed as end-of-generation metadata. Markers are reported as `0` for multiple or unavailable, `1` for a non-EOG token and `2` for atomic EOG. No sampled text outside the model’s final channel is captured. Warm turns reuse the worker and weights, with the same KV reset and full prompt prefill as the installed behavior. Collecting row times around Metal work does not measure all device memory or separately profile kernel dispatch and expert transfers.

For one controlled dense-model offload trial, generate the bridge with `--dense-gpu-layers 44` and build it in a separate assets tree. Stage that bundle in `normal` mode. This changes the Qwen GPU layers only. The baseline bridge default stays at 28 and Inkling keeps 24 GPU layers with CPU expert placement.

The optional `brief` staged profile changes only official template thinking settings, using Qwen’s non-thinking mode and Inkling’s `none` effort. Run it only after count evidence warrants a controlled follow-up. It retains the same caps, sampler, model, offload and cache. Treat it as its own configuration. [Qwen model card](https://huggingface.co/Qwen/Qwen3.8-27B) · [Inkling mainline runtime](https://huggingface.co/unsloth/Inkling-2-Mini-GGUF/blob/main/Mainline_Support/README.md)
