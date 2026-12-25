# Architecture and trust boundaries

## Choosing a local stack

The development Mac has a 10-core M5 and 24 GiB of unified memory. The table compares public safetensors weight sizes in decimal GB. Runtime memory also includes the KV cache, Python and other apps.

| MLX checkpoint | Weights | Decision |
| --- | ---: | --- |
| [Qwen2.5-Coder 3B Instruct 4-bit](https://huggingface.co/mlx-community/Qwen2.5-Coder-3B-Instruct-4bit/tree/main) | 1.74 GB | Smaller candidate for constrained machines |
| [Qwen2.5-Coder 7B Instruct 4-bit](https://huggingface.co/mlx-community/Qwen2.5-Coder-7B-Instruct-4bit/tree/main) | 4.28 GB | Selected and exercised on two coding tasks |
| [Qwen3-Coder 30B A3B Instruct 4-bit](https://huggingface.co/mlx-community/Qwen3-Coder-30B-A3B-Instruct-4bit/tree/main) | 17.18 GB | Less headroom for the OS, editor and context |

Only the 7B checkpoint was run. This is a memory and integration comparison. No relative quality or speed ranking was measured.

[MLX LM](https://github.com/ml-explore/mlx-lm) provides Apple silicon inference, tokenization and generation. [Aider](https://aider.chat/docs/llms.html) already integrates local models and Git. [OpenHands](https://docs.openhands.dev/openhands/usage/llms/local-llms) supports local model servers and broader development workflows. This narrow controller needs a single exact replacement, separate test and write consent, and no service process. Keeping those decisions in a small Python loop makes them independently testable. Git handles patch application and unittest executes the suite.

## Execution contract

1. **Inspect.** `workspace.py` resolves only named files. It checks each path, HEAD blob, staged index entry and working bytes. A conservative name/content filter catches some likely secrets and can reject harmless code. It cannot find every credential. Select safe inputs yourself.
2. **Measure.** With consent, `runner.py` writes a fresh copy of the allowlisted files and runs the requested unittest modules. The model sees the task, source, tests and the tail of the diagnostic. Large projects and tests requiring fixtures outside the selection will fail.
3. **Propose.** `model.py` loads revision `019cc73c45c770444708a6dd8690c66243cc5c80` from the local cache. The prompt cap is 8,192 tokens. Greedy decoding emits up to 768 tokens. The only response fields are plan, old and new. No command or path is accepted from the model.
4. **Validate.** `engine.py` requires a unique exact match against the original source and compiles the result without running it. A failed attempt never becomes the next baseline. Failures inform the next proposal within the configured limit.
5. **Review and test.** A unified diff is shown before running edited code. The sandbox starts an isolated interpreter with no site packages, no inherited credentials and a new working directory for every test run. Only a successful runner exit with a completion marker counts. Empty and entirely skipped suites fail.
6. **Apply.** The controller writes a separate verified patch. Explicit final approval triggers a fresh snapshot comparison and Git patch check. Concurrent edits should be avoided because verification and application are separate operations. The journal records decisions, input names, HEAD, model revision, status, plan excerpts and patch names. It does not store the entire request or test output.

## Limits of isolation

The macOS sandbox policy defaults to deny. It allows interpreter and system runtime reads, metadata access and temporary work directory writes. The isolated child receives no network or process-fork grant. Limits include 8 CPU seconds, 15 wall seconds and 256 KiB per output file. Missing sandbox support stops execution. Other platforms can run controller tests only.

This is defense in depth for trusted personal code. A test can manipulate its own process, spoof its result, consume memory or read allowed system files. The controller, Git configuration and local model installation are trusted. No VM boundary, total disk quota or inference wall-clock watchdog is provided. Review every diff, especially under changes to imports or test behavior. Keep the trusted checkout and dependency environment separate from the project being edited.
