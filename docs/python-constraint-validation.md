# Restricted Python replies

The pinned GPT-OSS template rendered both the synthetic system instruction and user task at low reasoning effort. The earlier model response used builtins the user had excluded. The worker previously showed the response before its syntax warning.

The candidate places the applicable source requirements next to the user request. It recognizes explicit restrictions on calls, imports, Boolean operators, comprehensions and selected input bindings. It also checks a required final expression and an explicitly limited statement subset. The worker buffers the fenced response, checks the AST and withholds a draft that violates those restrictions. No generated program runs during this check.

An invalid draft can trigger one repair on the same local model. The second prompt contains the original task and syntax findings. It never receives the rejected code or private reasoning. The two attempts share the existing 1,536-sample limit and wall-clock deadline. If the correction cannot fit with the same evidence, or if it fails validation, the app reports a failure. Normal requests still stream, and the selected worker remains sandboxed.

The original constrained request passed both independent behavior groups with the final candidate. The visible answer arrived after 41.275 seconds, and the turn finished in 41.590 seconds with 215 samples and zero repairs. An earlier disposable configuration declined to show a draft containing a statement outside the requested subset.

## Fresh cases

Five private prompts passed the syntax check and all 18 behavioral cases. One prompt needed the single local repair. The median completion time was 22.162 seconds and the longest was 66.357 seconds. The maximum sampled output was 936 tokens, peak worker RSS was 9.838 GiB, and observed swap growth was zero with normal sampled pressure. [Aggregate measurements](../benchmarks/routine-reliability/constraints-summary.json)

The earlier 15-turn comparison remains the evidence for overall routing quality and batch 256. This continuation focuses on the prior Python release blocker. The signed app completed all four focused routing cases. A definition triggered a local clarification, arithmetic used the local verifier, GPT-OSS answered an ordinary question, and Inkling grounded an incident diagnosis in the supplied timeline. The Inkling switch and reply took 97.182 seconds. The answer correctly separated the outage timeline from causal claims. The local suite ran 165 tests with one optional skip. Signed controls passed for manual overrides, both model switches, cancellation, preference persistence, disclosed fallback, simulated guards, and recovery. The worker policy matched the installed baseline byte for byte. The fine-grained fixture and score data stay private.

The 2.5.1 verified build offers opt-in Deep Routing. GPT-OSS handles regular questions, and manual Inkling remains available. The installed release uses the locally validated batch-256 Inkling profile. Rollback restores both the signed 2.5.0 app and its batch-128 runtime.

## Reproduction

Build the signed smoke app and point it at a disposable local runtime using the [desktop validation procedure](../benchmarks/deep-routing/README.md). The original Python request and strict scoring code were published with the earlier benchmark. The fresh constraint cases and their expected outputs are maintained in the private evaluation archive. Their graders use the bounded interpreter and never execute generated code. A passed syntax check does not establish correctness on new inputs.
