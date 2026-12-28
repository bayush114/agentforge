# Bounded local model comparison

[Screening and recommendations](../../docs/local-model-study.md)

Freeze [inputs](questions.json) and [rubric](rubric.json) before either local run. Their SHA-256 digests are respectively `abecbbdf2ede97bcb4a799c293348042168dab84c1663c093aa54319e0dca249` and `d0c7d31ad8f6843ca4ff6e5a62322840f421a2b8af63a8df751a019ee4446426`. Inputs include ambiguity and typos, follow-ups, an incident evidence gap, duplicate notification debugging and two restricted coding exercises. Only the input file enters the model requests. Previous visible answers are fed back only to the same model within a thread.

Use the installed signed 2.4.1 application with its cached GPT-OSS model and llama.cpp b13723 ABI. For the challenger, create an isolated copy of the resources and reuse the worker profile. The profile denies network, writes, child processes and access to personal files. It is applied to the trial through the same `sandbox-exec` launcher. The bench worker exposes only final messages. The trial is not an installable app or a persistent model setting.

Obtain the publisher-issued `Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf` from [the pinned checkpoint](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/blob/bbc8a6ab0a85539b4c45ec3712d09414fd3b1726/Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf). Check that the file is 15,686,273,440 bytes and SHA-256 is `ded20b3bb3e98b9872a53e6e4c59b4b2e4c77d793c9559ac5c534d415addeb91`. No projector, speculative decoder or external services are part of this comparison.

```sh
installed="$HOME/Applications/AgentForge.app"
runtime="$HOME/Library/Application Support/AgentForge/Runtime"
study="$PWD/benchmarks/local-models"
trial="$(mktemp -d)/Trial.app"
resources="$trial/Contents/Resources"
mkdir -p "$resources/trial-engine"
ditto "$installed/Contents/Resources" "$resources"
ditto "$runtime/gguf/llama-b13723" "$resources/trial-engine/llama-b13723"
cp "$runtime/gguf/inference.dylib" "$resources/trial-engine/"
cp -c /path/to/verified-glimmer.gguf "$resources/trial-engine/gem12.gguf"
mv "$resources/pilot/worker.py" "$resources/pilot/base_worker.py"
cp "$study/glimmer_worker.py" "$resources/pilot/worker.py"
cmp "$installed/Contents/Resources/pilot/worker.sb" "$resources/pilot/worker.sb"
python3 -BI "$study/run.py" "$trial" --screen > trial-screen.jsonl
python3 -BI "$study/run.py" "$installed" > baseline.jsonl 2> baseline.stats
python3 -BI "$study/run.py" "$trial" > glimmer.jsonl 2> glimmer.stats
python3 -BI "$study/verify.py" baseline.jsonl
python3 -BI "$study/verify.py" glimmer.jsonl
```

Run one inference process at a time. Continue after the public screening prompt only when the worker completed with visible output and safe host pressure. Both heads keep the 6,144-token context, a 1,536-token generation cap, greedy sampling and low reasoning as rendered by each embedded template. GPT-OSS uses the installed CPU-expert profile with FP16 cache. The trial reuses the compact Q8 cache profile under a fixture-only weight filename. The tested setting differs from vendors' larger reasoning and temperature recommendations. It measures one bounded profile on this Mac.

A timeout earns no points and is never retried on the same turn. Preserve incomplete observations. Record wall times, child process peak RSS and final swap change. The run monitor polls pressure and halts when pressure is abnormal or swap grows by more than 512 MiB. RSS does not measure all unified memory. The optional standalone comparison uses `cli_screen.py` with the verified llama.cpp b13723 release folder and its existing GPT-OSS weights. It starts no server and captures only the final visible segment. Match it against `run.py "$installed" --screen`. It is one public regression case, not a benchmark of an editor agent.

Score semantic criteria and source grounding separately. Bench code checks interpret a small Python subset and an authorizer-restricted in-memory SQLite query. They never execute a model's arbitrary program or contact a real database. Keep code behavior and format as separate observations. Neither deterministic verification nor normalization is applied to model-only request answers. Grade model quality without feeding answers, tests, or scores back to either model.

Promote only with at least 20 percentage points of paired semantic gain, preserved follow-up and coding quality, no invented basic facts in ambiguity probes, and verified app and resource safeguards. A small data set and one author and grader limit the conclusion. A result that misses the gate is evidence for retaining the installed configuration.
