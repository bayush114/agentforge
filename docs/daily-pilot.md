# Daily engineering pilot

AgentForge 2.4.1 uses the 2.3 chat defaults. Choose a read-only repository snapshot when you need code context, and turn on bundled notes when version-specific documentation would help. The Mac uses the existing local inference runtime. The rented GPU trial remains deferred.

## Start a debugging conversation

1. Choose **Repository** and select a local personal Git checkout. Review the preview and uncheck files you want to exclude. Start with a small checkout for the most useful coverage.
2. Ask naturally, for example “This Node.js worker sometimes duplicates a chunk. Trace the source and suggest a regression test.” The reply can cite paths and line numbers. Expand **Repository lines used** to inspect the exact excerpts.
3. Follow up in the same conversation. Ask “Why does that retry fail?” or “Which assertion would distinguish the two causes?” For an elliptical follow-up, retrieval can use a recent earlier user question. The reply sees recent complete exchanges that fit the model's prompt budget.
4. Turn on **Auto docs** to add relevant versioned technical notes to the current conversation. It looks in the bundled offline notes, including PostgreSQL, SQLite, Python, Node, TypeScript, Java and HTTP. When a question names a supported platform but describes only a symptom, the app can use API terms from relevant source excerpts to match a note within that platform and release. New conversations inherit **Auto docs by default** from **Response preferences**. It starts off on a new profile. A chat can override it independently. Use **Find docs** for a source lookup without a model.
5. Under response preferences, choose **Guided** for step-by-step explanation and a check for understanding, **Concise** for a conclusion and evidence, or **Standard** for the normal reply. The explicit choice is saved on this Mac. A free-text instruction in that panel remains conversation-specific.

Use **Verify example** in your own current message to check a small fenced SQLite, restricted Python, arithmetic or schedule case. In a repository follow-up, AgentForge can show an independent receipt while the model explains the connection. The repository must be explicitly selected to enable follow-up checks. This checks the supplied example only. The repository files and past messages cannot supply the code that runs. Attachment chats retain the earlier verifier restriction. For generated recommendations, inspect the evidence and run the relevant tests yourself or in the existing approved terminal workflow.

## What enters the worker

The app previews a copy of selected working-tree text. It reads at most 32 files, up to 24 KiB per file and 160 KiB total, stops after 512 directory entries and limits traversal depth. It favors common source directories. It skips hidden files, excluded dependency and build directories, symlinks, hard-linked files, cloud placeholders, files with common sensitive markers and unsupported extensions. These are bounded heuristics. Choose an explicitly personal, unsynced checkout and remove any file you do not want to expose to the local model. The preview may omit files needed for a conclusion. Reselect after changing code. Selecting a fresh snapshot from a conversation that already has turns opens a new conversation.

The snapshot and its repository evidence panel stay in memory. Changing conversations, removing the snapshot or quitting releases them. Chat history and ordinary attachments are still saved locally. Replies can quote repository text and those quotes remain in the saved conversation. Learning mode persists separately from both. The restricted model worker receives copied source data over its existing pipe. It gets no new filesystem permissions, credentials, subprocess access, repository write authority or network access.

Reference citations and repository citations are checked against the material actually supplied. This can catch missing sources and invalid locations. A valid location does not prove a conclusion. Any deployed state, logic outside the selected files, or behavior without a test remains uncertain.

## Pilot evidence

The Mac evaluation pairs the stable 2.3 app with the new workflow on SQLite WAL retry boundaries and Node stream backpressure. It separates substantive conclusions, follow-up answers, source traceability, latency and the deterministic example receipt. Results from two hand-authored scenarios inform this pilot and have limited coverage.

The evaluation used synthetic checkouts on the existing 24 GB M5. [Original pilot protocol](../benchmarks/daily/README.md) · [2.4.1 reliability comparison](../benchmarks/daily/reliability.md).
