# Architecture and trust boundaries

AgentForge is a local CLI. The host selects files, asks for consent and executes fixed tools. MLX generates text. The model has no filesystem API, network tool, shell, Git command or independent approval mechanism.

```mermaid
sequenceDiagram
  participant U as Terminal
  participant H as Controller
  participant M as Local MLX
  participant S as macOS sandbox
  participant G as Working tree
  U->>H: Task in natural language
  H->>G: Inspect tracked sources and dependencies
  alt Read only
    H->>M: Selected excerpts or changes
    M-->>U: Answer with source references
  else Edit requested
    H->>U: Scope and baseline approval
    H->>S: Run selected tests after consent
    loop At most three proposals
      H->>M: Original inputs and failure evidence
      M-->>H: Plan and exact replacements
      H->>U: Preview validated diff
      H->>S: Test approved copy
      S-->>H: Pass or bounded diagnostic
    end
    H->>U: Offer verified diff
    H->>G: Recheck and apply only after approval
  end
```

## Repository understanding

`discovery.py` indexes eligible Python, TypeScript and Markdown tracked by Git. It skips links, hardlinks, generated directories, large files and probable secrets. Bounds are 128,000 bytes per file, 1,500 files and 12 MB overall. Search is literal and case insensitive. Ranking prioritizes path matches and token overlap. Python AST imports and relative TypeScript imports connect sources to tests and dependencies. The controller orders dependencies first, includes a short symbol map and follows transitive imports for context. Dynamic imports, path aliases, monorepo tooling and some package layouts can be missed.

`session.py` keeps read-only answers separate from edits. It sends bounded line-numbered excerpts, eligible raw changes against HEAD or no files for learning. Nothing in a response invokes tools. The terminal retains at most two truncated exchanges in memory. The journal omits full prompts and raw diagnostics. Review diffs and plan snippets are still sensitive.

## Model and controller

`model.py` uses a pinned local snapshot, disables implicit downloads at generation time and rejects custom remote code. Only the download command requests public weights. Greedy decoding uses a prompt limit of 8,192 tokens with up to 768 output tokens for edits or 1,024 for answers. This bounds generation length, not wall time.

`engine.py` accepts a JSON plan and exact replacements. Each path must be authorized and unique. The old text must match exactly once. Python changes must compile. Inputs must match HEAD and the Git index. Failure feedback includes a bounded diagnostic and the failed patch. New proposals start from the original snapshot. An invalid or duplicate attempt consumes budget. Each distinct executable proposal requires review. The fixed demo and benchmark grant consent only inside temporary synthetic fixtures.

## Test isolation

`runner.py` creates a disposable directory for each baseline and candidate. A trusted bootstrap sets limits before invoking macOS sandbox-exec. Each process has an eight-second CPU limit, 15-second wall timeout and 256 KiB per output file. Only the last 2,000 diagnostic bytes are returned. The deny-by-default policy permits system and runtime reads, metadata access and writes inside the temporary directory. No network or child-process fork grant is added. The environment excludes inherited credentials. There is no unrestricted fallback.

- Python runs in isolated mode without site initialization. unittest uses the built-in loader. pytest reads a separate pinned dependency directory, disables external plugins, project conftest, cache and logging sinks, and requires at least one passing case.
- TypeScript runs the pinned compiler with strict checks, ES2022 libraries and Node declarations. Only dependencies' declaration checks are skipped. A separate process runs emitted JavaScript with Node's test runner, JIT disabled and process isolation set to none inside the outer sandbox. Compiler and test processes each receive their own limits. Tests need a positive TAP pass count and successful exit.

This is defense in depth for trusted code. Malicious tests can spoof their own output. There is no VM, aggregate disk quota or full memory quota. Use a trusted PATH, checkout, Python installation and agent dependencies. File heuristics cannot guarantee that all sensitive content is excluded.

## Transaction semantics

`workspace.py` verifies the entire selected snapshot again after approval, regenerates the diff and runs Git's patch preflight. It persists the original commit and postimage digests, then stages sibling temporary files, preserves permission bits and flushes contents. Every target is rechecked before replacement. A failed write triggers reverse-order restoration, with a refusal to overwrite unexpected concurrent edits.

This provides all-or-rollback behavior for handled failures. Each rename is atomic. Readers can briefly observe a mixed state across paths. A crash or power failure may require `forge undo`. Undo reconstructs original bytes from the unchanged Git commit and checks staged state and postimages before reverse application. Conflicts require manual review. No global filesystem lock, snapshot isolation or preservation of extended attributes is promised.

## Reuse decisions

[MLX LM](https://github.com/ml-explore/mlx-lm) handles inference. [pytest](https://docs.pytest.org/en/stable/how-to/plugins.html), [TypeScript](https://www.typescriptlang.org/tsconfig/lib.html), [Node's test runner](https://nodejs.org/api/test.html) and Git supply execution and verification. [Aider's repository map](https://aider.chat/docs/repomap.html) is a useful reference for larger dependency graphs. [OpenHands](https://docs.openhands.dev/openhands/usage/llms/local-llms) supports local model servers and larger tool workflows. Neither framework was installed or performance-tested. This milestone keeps a small local controller to preserve exact file consent, fixed commands and the existing sandbox without another service. Consider a richer parser when alias resolution or large-repository retrieval becomes limiting.
