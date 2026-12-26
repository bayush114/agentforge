# Frozen choice before held-out scoring

Use `candidate=oss-native` and `mode=plain` for the 20 paired first-use predictions. Use the worker's deterministic check on supported first turns and reuse all remaining predictions unchanged. Preserve specialist instructions for user-selected specializations, style, history and attachments outside this first-turn trial.

GPT-OSS-20B MXFP4 on llama.cpp with CPU-mapped experts, 6,144 context, low effort and greedy output scored **7/10** on the development questions with the shorter prompt and **6/10** with the specialist prompt. The first plain run completed all predictions but aborted during Metal cleanup. The corrected teardown finished cleanly on the paired run. A separate full-offload configuration tripped the pressure guard during load. Require the corrected hybrid runtime to complete cleanly on held-out predictions and pass an app sandbox trial before enabling it.

The baseline and six original application regression cases are separate. Keep Qwen3.5 9B available as the original fallback. No fresh answers or scores were consulted in this decision. See [the original protocol](protocol.md) for promotion criteria and limitations.
