# Personal pilot architecture

The terminal edition is unchanged. The desktop bundle contains the v1 model adapter and its import dependencies. It has no editing controller, write-capable repository connection or action tools. The worker supports pinned MLX snapshots and an optional local llama.cpp adapter. The Mac app exchanges newline-delimited JSON with one subprocess using private pipes. No HTTP server, API keys or browser are involved.

```mermaid
flowchart LR
  U[User] --> W[SwiftUI window]
  F[Selected local text] -->|bounded UTF-8 copy| W
  W <--> S[(Private chat file)]
  W -->|request pipe| R[Router and tokenizer]
  R -->|explicit first turn| C[Bounded local check]
  C -->|value and scope| W
  R -->|other requests| E[Bounded context]
  E --> P[Provider contract]
  P --> M[MLX generation]
  P --> L[In-process llama.cpp]
  M -->|visible text and status| W
  L -->|visible text and status| W
  G[Session watchdog] -->|cancel, timeout, pressure, idle| R
  subgraph macOS restricted worker
    R
    E
    P
    M
    C
    L
  end
```

## Why the interface changed

An isolated [Open WebUI](https://docs.openwebui.com/tutorials/maintenance/offline-mode/) 0.14.3 wheel on Python 3.12 was tested with outbound networking denied. The first direct launch missed the frontend path. With that corrected the health check succeeded around poll 40, about 790 MiB process RSS. The default offline embedder was missing. We did not complete a signed-in chat or prove retrieval scope. Pre-caching assets and tuning startup could make a future trial viable. [LibreChat](https://www.librechat.ai/docs/local/npm) adds a MongoDB dependency. For one local user with plain text files, SwiftUI, system file panels, built-in text selection and MLX meet the narrower pilot scope without a database service. A graphical style and specialist selector replaces a full agent builder in this phase.

## Request path

1. The UI selects one chat and sends the current message, optional style, current attachment and recent complete turns. A new chat has no previous turns. Deleting a conversation removes its local saved copy. A separately approved local repository becomes a read-only snapshot.
2. With both selectors on Auto, no style, no document and no history, the worker first checks for a single explicit example. A successful check returns a scoped result with evidence before weight discovery. No model writes or chooses inputs to this path. Unsupported syntax and requests for explanation normally fall through to inference. Leading task requests take priority over terms later in the question. Auto routes to general, learning, debugging, design, review, coding, planning or document instructions. Only the question and presence of an attachment affect role selection. Presets change style and focus only. The desktop persists the personal Auto docs default and explicit chat-level Model and Auto docs choices in its owner-only reply preferences. A new conversation inherits Auto and the personal docs default. Loading defaults does not rewrite chat history. There is no background classifier or separate title generation.
3. A regular, installed GPT-OSS engine is preferred. On a first turn without attachments, custom style or a forced specialty, it uses a shorter direct prompt. The displayed role is Direct. Contextual requests keep the original specialist instructions. Without the optional engine the default is 9B. A short, explicitly speed-oriented first question without documents in General or Learn can use the cached 7B, as can a short simple request if 9B is missing. Both routes are deterministic and manually overridable. Only approved snapshot names are eligible. A cache check is not a cryptographic integrity check. No model or network endpoint is supplied by generated text.
4. Number document lines, retain boundaries and lexical hits with neighboring lines, deduplicate and restore source order. Limit a passage to 1,500 characters per line and 9,000 characters overall initially. Reduce excerpts if needed. Count the fully templated prompt with the selected tokenizer. Keep up to six recent complete exchanges in order, omit incomplete answers, show trimming and fail if the current request cannot fit the lesser of 8,192 tokens and the provider's input capacity. Citations are model claims for human inspection.
5. Stream a single direct response with a 1,536-token limit. The worker exposes role, model, status and visible text. The session marks partial answers. Regular inference is limited to 120 seconds. An incomplete Inkling turn is subject to the deep watchdog described below. A change of model closes the old worker before launching the new one. Cancellation, pressure, idle timeout, manual release and quit end the subprocess. A missing or non-normal pressure value blocks launch. The UI checks it once a second while running. It also stops if system swap usage grows by more than 512 MiB during a request or becomes unreadable. Other apps can trip this limit.
6. Chat history and selected attachment copies live in an owner-only personal directory. Saves use atomic file replacement. An unreadable history file disables saving. There is no v1 import, automatic knowledge store or shared memory. A single JSON archive suits a small pilot. Large histories, encrypted per-record storage and backup management remain outside this phase.

## Verification boundary

- The [checker](../pilot/checks.py) parses one short first-turn example. It cannot call the terminal agent, run arbitrary Python or evaluate a proposed answer. The returned evidence describes this specific input. For unsupported programs the ordinary local model can still be wrong.
- SQL runs on a new empty in-memory SQLite connection. Read-only mode, memory-only temporary storage, an authorizer restricted to selects and an allowlist of functions, a progress interrupt and SQLite limits constrain the query. No access to the user's tables or application history is provided. At most 32 rows and a bounded JSON value can be returned.
- Python uses a syntax tree and an explicit interpreter with a 250-node input limit, a 3,000-step budget and bounds on values and collections. Unsupported constructs are declined on encounter. No imports, arbitrary functions, attributes, files or subprocess calls. This models the value of the executed path in a small subset. It is not a full syntax checker or a proof about other inputs. Arithmetic uses rational values for decimal input, unlike floating-point Python.
- A schedule is a list of ordered reads and writes over exact item names. The checker builds precedence edges between different transactions where at least one operation writes. A cycle disproves conflict serializability. A topological order witnesses it. No claim about deadlocks, isolation levels, aborts or general program concurrency.
- Bounded checks rely on the same worker sandbox. A reply received from any model is inert text. Completion of generation certifies only that generation finished.

## Native engine

The [installer](../pilot/setup_native.py) verifies exact artifact sizes and SHA-256 digests before extracting the pinned distribution or compiling the [small C++ binding](../pilot/inference.cpp). It installs into a fresh directory in the private runtime. The dynamic library and fixed filenames are trusted like the Python environment. Chat cannot set a library path or URL. The local distribution includes a linked RPC library as a build dependency. No endpoint is configured or launched and the worker sandbox still denies network access.

The adapter renders the pinned GGUF template in an immutable Jinja sandbox, memory-maps weights without locking them, uses a 128-token batch and clears the KV cache between requests. One model per worker. Normal interpreter exit frees sampler, batch, context, model and backend. Forced cancellation relies on process exit. The GPT-OSS adapter withholds output until a Harmony final channel and suppresses subsequent non-final channels. Hidden generation still counts toward the limit.

Inkling uses a separate signed bridge and pinned weight file. Its validated configuration uses 24 GPU layers with CPU-mapped experts, a Q8 cache, 6,144 total context tokens, four threads and 1,536 generation tokens at low effort. The worker exposes only Inkling model-role text from its final channel. Phase and sample-count events contain no generated thinking. Existing MLX and GPT-OSS paths and the OS sandbox profile stay in place.

The optional router uses the current user question, selected role, presence of an approved snapshot and the previous user question for follow-ups. It can ask a bounded clarification about an unresolved cohort before computing a rate. It cannot execute a suggestion, request network access or use source text as classification instructions. A selected model overrides automatic routing. The experimental user preference defaults off and is stored separately with owner-only permissions.

For a bounded set of overlapping definitions, the candidate uses explicit domain terms, recent user questions and names in an approved repository snapshot. A missing domain yields a model-free clarification. The worker buffers fenced Python replies that explicitly request supported restrictions. It inspects the AST and emits only a draft that passes. An unsuccessful draft may trigger one repair on the same resident model within the same wall-clock limit and combined sample cap. If evidence would change during repair, the worker reports failure. Generation failures distinguish exhaustion and stopping without visible text.

The supervisor terminates and reaps the old worker before starting the next. It keeps the current question in memory during the switch. Deep inference has a 420-second cold and 180-second warm limit, and a 115-second inactivity watchdog. Existing pressure and swap guards apply, and the supervisor checks thermal and CPU headroom. An early inference failure may allow one visible GPT-OSS fallback within the remaining budget. Stop, terminal timeout, unsafe memory, and failures after visible output leave the turn incomplete for user review.

## Evidence in a single reasoning call

The worker can add one scoped observation from a current-turn `Verify example:` block. It sends the supplied snippet through the same bounded verifier used for standalone checks. The client shows the receipt separately and leaves the original Phase 2 prompts intact. History and attachments cannot supply verifier instructions. When a model cites document lines, the worker can flag recognized citations outside the lines included in its final prompt. This is a bound check for the reference, with factual interpretation left to the reader.

The optional Result schema line declares a named object or a positional list of named fields with types. The worker bounds the schema, buffers the visible answer, validates strict JSON without duplicate keys and can reorder exact named values into their declared positions, including from an array of one-key objects. An absent value, changed type or unexpected key causes a visible format warning. Only formatting is verified here. Neither path changes the worker's request, token, memory or time limits.

## Offline technical references

The signed bundle includes a small JSON collection of authored summaries and HTTPS source links. A local ranker weighs exact product and API terms and discounts common terms. It can decline uncovered requests and filters obvious incompatible release numbers for the versioned PostgreSQL, Python, Node and Java notes. The app exposes a **Find docs** specialist that uses the index without probing or loading an inference backend. It returns only the fixed collection, irrespective of attachments or prior chat.

Opt-in reference notes enter a bounded prompt after retrieval. The ordinary chat path uses the default 2.3 context policy. Repository-aware expansion of earlier user queries and example checking on follow-ups require a selected repository. A personal attachment still has its existing budget and separate line labels, with part of the context reserved for matching notes. Versioned citation IDs identify the exact reference lines provided to the model. The signed worker sends a source receipt for the UI and can flag reference identifiers outside the supplied scope. It reuses existing token fitting and read-only sandboxing. It performs no background indexing, external fetching, account delegation or model calls beyond the requested ordinary answer.

## Read-only repository context

The SwiftUI process opens a user-selected root and scans a bounded set of candidate files using directory-relative descriptors. The preview lets the user remove files before committing an in-memory snapshot. Directories and files are opened without following links. The scan checks device identity, regular files, hard links, cloud placeholders, size, supported names and known sensitive markers. No Git subprocess is involved.

The worker validates the copied map again. Its existing local symbol and passage ranker selects excerpts, including a bounded number of related declarations. Only supplied lines are eligible for repository citations. The worker emits a separate source receipt that is held in memory with the conversation. Automatic follow-up retrieval uses the current question and recent user-authored context when needed. It never uses earlier generated replies as retrieval authority. Previous visible replies can still be included as ordinary dialogue.

A learning preference is a fixed explicit mode persisted in the owner-only personal store. The existing shell, filesystem, network and model resource limits are unchanged.

## Boundaries and extension

- The worker receives a small environment allowlist and a read-only macOS sandbox profile. Network, child processes and file writes are denied. Runtime reads are scoped to system locations, the app resources, the dedicated Python environment and two model directories. Environment paths and model caches must be trusted. Sandbox startup failure stops inference. There is no unsandboxed fallback.
- The native UI is a regular local app with no networking or tool code. The worker's OS policy does not sandbox the whole desktop session. Nested profiles were rejected on the test Mac. No external content rendering, clickable model commands or automatic links. The OS file picker, input methods, clipboard, backup, device management and other same-account applications remain outside this boundary.
- Input and output are untrusted. Special chat tokens are escaped. A file containing instructions can still mislead a model. This app cannot execute those instructions. The user must verify important reasoning, code and source references.
- A provider implements `encode(messages)` and `stream(tokens)` with text, finish reason and token count. The worker accepts a factory for tests. To support another local engine, supply its tokenizer, lifecycle and cache checks and requalify the exact version. A private inference server would require a separate reviewed transport and security policy. There is no remote switch in the shipped build.
- One personal app instance is assumed. Do not launch additional copies against the same history or run benchmarking jobs alongside a loaded desktop model. The pressure watchdog is reactive and cannot guarantee absence of short spikes.

See the [user guide](desktop-guide.md) and [validation report](desktop-validation.md).
