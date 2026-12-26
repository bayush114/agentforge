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
  H->>G: Rank tracked paths and index symbols
  H->>H: Expand through two reference hops
  alt Read only
    H->>M: Numbered excerpts, changes and optional notes
    M-->>H: Answer with references
    H->>H: Compare cited lines to visible source
    H-->>U: Answer, checked lines and warnings
  else Edit requested
    H->>U: Scope and baseline approval
    H->>S: Run selected tests after consent
    loop At most three proposals
      H->>M: Original inputs and failure evidence
      M-->>H: Plan and exact replacements
      H->>U: Preview validated diff
      H->>S: Test approved copy
      S-->>H: Pass or bounded diagnostic
      opt Primary suite passed and regression checks selected
        H->>S: Run independent suite on the candidate
        S-->>H: Regression result
      end
      H->>H: Focus retry on frames and declarations
    end
    H->>U: Offer verified diff
    H->>G: Recheck and apply only after approval
  end
```

## Repository understanding

`discovery.py` indexes eligible Python, TypeScript, TSX, JavaScript, JSX, MTS, Java, SQL and Markdown tracked by Git. It skips links, hardlinks, generated directories, large files and probable secrets. Bounds are 128,000 bytes per file, 1,500 files and 12 MB overall. Search is literal and case insensitive. Ranking prioritizes path matches and token overlap. Python AST imports and relative TypeScript imports connect sources to tests and dependencies. The controller orders dependencies first, includes a short symbol map and follows transitive imports for context. Dynamic imports, path aliases, monorepo tooling and some package layouts can be missed.

### Evidence selection

`retrieval.py` splits files into windows of up to 18 lines, scores uncommon query terms, path hits, declarations and review hunks, then follows symbols and neighboring imports for two rounds. Up to two neighbors per round and 12 windows overall share roughly 11,500 characters with the diff. The index is rebuilt locally on demand. Only excerpts enter inference. Source lines over 1,200 characters may be clipped. Python declarations use the AST. Other languages use line patterns. References to names with one known definition are hints. Comments, aliases, generated code, overloaded methods and incomplete syntax can mislead. None of these inferred edges grant edit permission. The `/deps` display uses static import edges for Python and JS-family files. Java and SQL results are labeled symbol hints.

`session.py` keeps read-only answers separate from edits. It sends bounded line-numbered excerpts, eligible raw changes against HEAD or no files for learning. Nothing in a response invokes tools. The terminal retains at most two truncated exchanges in memory. Questions and debugging can highlight identifier matches and control flow. Design mode labels up to eight visible, single-line SQL index declarations as plain or UNIQUE. This lexical hint cannot validate a deployed schema, parse arbitrary SQL comments or prove a uniqueness guarantee for a given request. The host compares parseable path and line references against both visible and current indexed lines. This verifies locations only. Unparsed references and unsupported reasoning require human review.

### Reliability controls

The host marks gaps in noncontiguous read excerpts before tokenization. For questions about writes, retries and deduplication, `evidence.py` detects SQL conflict clauses and ORM conflict handlers inside the selected source. It narrows the excerpts around those sites, named identifiers, relevant operations and explicitly requested files. The model receives nearby predicates and assignments to distinguish prospective values from actual mutations. The projection cannot acquire additional paths. For short contiguous Python branches with a direct `filter(...).update({...})`, an AST walk extracts the branch expression, filter arguments and assignment dictionary. No repository code runs. Supported literal conflict targets also get a separate terminal note. A skipped insert does not yield an existing record through RETURNING. See [SQLite RETURNING](https://www.sqlite.org/lang_returning.html) and [PostgreSQL INSERT](https://www.postgresql.org/docs/current/sql-insert.html). These summaries are conditional on the displayed statements being reached. Diff reviews retain their original scope. This lexical analysis can miss dynamic SQL, split clauses and hidden control flow. A nearby predicate is a lead, not proof that it guards the write.

Discovery reports an aggregate count of privacy exclusions in the terminal. No blocked path, snippet or reason specific to a file enters the model through this count. Source questions stop without eligible evidence. Other exclusions, including links, large files and ignored directories, are separate. The name and content policy remains identical for discovery and the existing clean-file checks still run at application time.

### Optional project memory

`memory.py` hashes the canonical checkout path, device and inode to select a private JSON file outside the checkout. It stores at most six explicit notes and one confirmed task with next step and HEAD. Each field accepts up to 800 printable characters and uses heuristic sensitive-text rejection. Writes use a mode 0600 temporary file, flush, fsync and replace in an owned mode 0700 directory. Concurrent sessions have last-writer-wins behavior. Files are plaintext. Enabled notes are sent to local project questions only. Resume restores discussion, checks HEAD and cannot issue an edit or replay consent. Working files can change at the same HEAD, so read them again. Standalone learning receives no notes or history.

The journal omits full prompts and raw diagnostics. Review diffs and plan snippets are still sensitive.

## Model and controller

`model.py` uses a pinned local snapshot, disables implicit downloads at generation time and rejects custom remote code. Only the download command requests public weights. Greedy decoding uses a prompt limit of 8,192 tokens with up to 768 output tokens for edits and standalone learning, or 512 for answers with excerpts. This bounds generation length, not wall time.

A repair snapshot can contain up to 32 tracked files, 256,000 bytes each and 512,000 bytes total. The complete snapshot goes to the sandbox. `diagnostics.py` resolves stack frame hints only inside those files, follows symbols appearing near failed assertions and selects up to 14,500 characters of exact excerpts around relevant lines. Emitted JS positions are approximate for TypeScript. When tokenization exceeds 8,192 tokens, edits can refocus twice before generation. Read-only requests can reselect a 5,200-character scope once, dropping memory and discussion for that answer. Overflows still fail closed. A retry uses diagnostics from the failed candidate and original source. A distinct optional regression suite runs in a second disposable directory before the write gate.

`engine.py` accepts a JSON plan and exact replacements. Each path must be authorized and unique. The old text must appear inside one supplied passage and match exactly once in the full original. Python changes must compile. Inputs must match HEAD and the Git index. Failure feedback includes a bounded diagnostic and the failed patch. New proposals start from the original snapshot. An invalid or duplicate attempt consumes budget. Each distinct executable proposal requires review. The fixed demo and benchmark grant consent only inside temporary synthetic fixtures.

The release keeps the earlier JSON prompt for multi-file TypeScript. After a rejected anchor, short unique literal expressions such as array predicates and ternary operators can be suggested as anchors for the retry. An anchor is neither a proposed fix nor permission to edit. The controller still requires one exact unique replacement per affected file. On rejection, it counts matches only inside visible segments for allowed names. The next attempt must submit a complete proposal against the originals. No fuzzy application or partial staging occurs.

## Test isolation

`runner.py` creates a disposable directory for each baseline and candidate. A trusted bootstrap sets limits before invoking macOS sandbox-exec. Each process has an eight-second CPU limit, 15-second wall timeout and 256 KiB per output file. Only the last 2,000 diagnostic bytes are returned. The deny-by-default policy permits system and runtime reads, metadata access and writes inside the temporary directory. No network or child-process fork grant is added. The environment excludes inherited credentials. There is no unrestricted fallback.

- Python runs in isolated mode without site initialization. unittest uses the built-in loader. pytest reads a separate pinned dependency directory, disables external plugins, project conftest, cache and logging sinks, and requires at least one passing case.
- TypeScript runs the pinned compiler with strict checks, unused parameter diagnostics, ES2022 libraries and Node declarations. Only dependencies' declaration checks are skipped. A separate process runs emitted JavaScript with Node's test runner, JIT disabled and process isolation set to none inside the outer sandbox. Compiler and test processes each receive their own limits. Tests need a positive TAP pass count and successful exit.

This is defense in depth for trusted code. Malicious tests can spoof their own output. There is no VM, aggregate disk quota or full memory quota. Use a trusted PATH, checkout, Python installation and agent dependencies. File heuristics cannot guarantee that all sensitive content is excluded.

## Transaction semantics

`workspace.py` verifies the entire selected snapshot again after approval, regenerates the diff and runs Git's patch preflight. It persists the original commit and postimage digests, then stages sibling temporary files, preserves permission bits and flushes contents. Every target is rechecked before replacement. A failed write triggers reverse-order restoration, with a refusal to overwrite unexpected concurrent edits.

This provides all-or-rollback behavior for handled failures. Each rename is atomic. Readers can briefly observe a mixed state across paths. A crash or power failure may require `forge undo`. Undo reconstructs original bytes from the unchanged Git commit and checks staged state and postimages before reverse application. Conflicts require manual review. No global filesystem lock, snapshot isolation or preservation of extended attributes is promised.

## Reuse decisions

[MLX LM](https://github.com/ml-explore/mlx-lm) handles inference. [pytest](https://docs.pytest.org/en/stable/how-to/plugins.html), [TypeScript](https://www.typescriptlang.org/tsconfig/lib.html), [Node's test runner](https://nodejs.org/api/test.html) and Git supply execution and verification. [Aider's repository map](https://aider.chat/docs/repomap.html) is a useful reference for larger dependency graphs. [OpenHands](https://docs.openhands.dev/openhands/usage/llms/local-llms) supports local model servers and larger tool workflows. Neither framework was installed or performance-tested. This milestone keeps a small local controller to preserve exact file consent, fixed commands and the existing sandbox without another service. Consider a richer parser when alias resolution or large-repository retrieval becomes limiting.
