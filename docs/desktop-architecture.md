# Personal pilot architecture

The terminal edition is unchanged. The desktop bundle contains the v1 model adapter and its import dependencies. It has no editing controller, repository connection or action tools. Its only supported backend is a pinned local MLX worker. The Mac app exchanges newline-delimited JSON with one subprocess using private pipes. No HTTP server, API keys or browser are involved.

```mermaid
flowchart LR
  U[User] --> W[SwiftUI window]
  F[Selected local text] -->|bounded UTF-8 copy| W
  W <--> S[(Private chat file)]
  W -->|request pipe| R[Router and tokenizer]
  R --> E[Bounded context]
  E --> P[Provider contract]
  P --> M[MLX generation]
  M -->|visible text and status| W
  G[Session watchdog] -->|cancel, timeout, pressure, idle| R
  subgraph macOS restricted worker
    R
    E
    P
    M
  end
```

## Why the interface changed

An isolated [Open WebUI](https://docs.openwebui.com/tutorials/maintenance/offline-mode/) 0.14.3 wheel on Python 3.12 was tested with outbound networking denied. The first direct launch missed the frontend path. With that corrected the health check succeeded around poll 40, about 790 MiB process RSS. The default offline embedder was missing. We did not complete a signed-in chat or prove retrieval scope. Pre-caching assets and tuning startup could make a future trial viable. [LibreChat](https://www.librechat.ai/docs/local/npm) adds a MongoDB dependency. For one local user with plain text files, SwiftUI, system file panels, built-in text selection and MLX meet the narrower pilot scope without a database service. A graphical style and specialist selector replaces a full agent builder in this phase.

## Request path

1. The UI selects one chat and sends the current message, optional style, current attachment and recent complete turns. A new chat has no previous turns. Deleting a conversation removes its local saved copy. No repository folder is read.
2. Leading task requests take priority over terms later in the question. Auto routes to general, learning, debugging, design, review, coding, planning or document instructions. Only the question and presence of an attachment affect role selection. Presets change style and focus only. There is no background classifier or separate title generation.
3. The default is 9B direct. A short, explicitly speed-oriented first question without documents in General or Learn can use the cached 7B, as can a short simple request if 9B is missing. Both routes are deterministic and manually overridable. Only approved snapshot names are eligible. A cache check is not a cryptographic integrity check. No model or network endpoint is supplied by generated text.
4. Number document lines, retain boundaries and lexical hits with neighboring lines, deduplicate and restore source order. Limit a passage to 1,500 characters per line and 9,000 characters overall initially. Reduce excerpts if needed. Count the fully templated prompt with the selected tokenizer. Keep up to six recent complete exchanges in order, omit incomplete answers, show trimming and fail if the current request cannot fit 8,192 input tokens. Citations are model claims for human inspection.
5. Stream a single direct response with a 1,536-token limit. The worker exposes role, model, status and visible text. The session marks partial answers, cancels at 120 seconds and never retries an uncertain or failed request silently. A change of model closes the old worker before launching the new one. Cancellation, pressure, idle timeout, manual release and quit end the subprocess. A missing or non-normal pressure value blocks launch. The UI checks it once a second while running.
6. Chat history and selected attachment copies live in an owner-only personal directory. Saves use atomic file replacement. An unreadable history file disables saving. There is no v1 import, automatic knowledge store or shared memory. A single JSON archive suits a small pilot. Large histories, encrypted per-record storage and backup management remain outside this phase.

## Boundaries and extension

- The worker receives a small environment allowlist and a read-only macOS sandbox profile. Network, child processes and file writes are denied. Runtime reads are scoped to system locations, the app resources, the dedicated Python environment and two model directories. Environment paths and model caches must be trusted. Sandbox startup failure stops inference. There is no unsandboxed fallback.
- The native UI is a regular local app with no networking or tool code. The worker's OS policy does not sandbox the whole desktop session. Nested profiles were rejected on the test Mac. No external content rendering, clickable model commands or automatic links. The OS file picker, input methods, clipboard, backup, device management and other same-account applications remain outside this boundary.
- Input and output are untrusted. Special chat tokens are escaped. A file containing instructions can still mislead a model. This app cannot execute those instructions. The user must verify important reasoning, code and source references.
- A provider implements `encode(messages)` and `stream(tokens)` with text, finish reason and token count. The worker accepts a factory for tests. To support another local engine, supply its tokenizer, lifecycle and cache checks and requalify the exact version. A private inference server would require a separate reviewed transport and security policy. There is no remote switch in the shipped build.
- One personal app instance is assumed. Do not launch additional copies against the same history or run benchmarking jobs alongside a loaded desktop model. The pressure watchdog is reactive and cannot guarantee absence of short spikes.

See the [user guide](desktop-guide.md) and [validation report](desktop-validation.md).
