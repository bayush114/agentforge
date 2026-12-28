# AgentForge for Mac · Personal pilot

**Open AgentForge from the Dock.** If the icon is gone, open `~/Applications/AgentForge.app` in Finder, then use Options → Keep in Dock. The window starts without loading a model. No terminal, login, repository, API key or running server is needed after installation.

## Your first five minutes

1. Leave **Specialist** and **Model** on **Auto**. Ask “Explain an isolation anomaly with two transactions and quiz me.” Choose Send or press Command–Return. The first answer includes local model startup. The role and model appear above each reply.
2. Ask a follow-up. Each chat has its own recent context. Command–N starts a new one. Search the sidebar to find an older conversation. The guidance under the sliders button applies until you change chats.
3. Choose **Attach text** with a personal UTF-8 `.txt`, `.md` or `.markdown` file up to 128 KiB. A new chat opens if you were already talking. Ask “What changed, which lines support it, and what is missing?” Open the file chip to compare numbered lines. An excerpts label means only part of the document fit. Citations are generated and may be wrong.
4. Try “Review this pseudocode for races” or “Design a rollout with rollback criteria.” Select a role manually if Auto misses your intent. Code in a reply is an untested suggestion. Use the separate terminal edition for approved code execution or edits. The Mac app can read a personal repository snapshot you explicitly select.
5. **Stop** ends a generation and releases the worker. **Unload model** releases it between questions. It also unloads automatically after five idle minutes. Command–Q or closing the window quits the app. There is no background server to manage.

When installed, **GPT-OSS 20B** is the default for model answers. **Direct** means a short first-turn prompt. Attachments, follow-ups, style preferences and manual specializations use the longer guidance. **Qwen3.5 9B** remains available for a quicker start and a larger input budget. It remains the default without the optional GGUF runtime. For brief general or learning questions without attachments, “Quick answer” or “Fast reply” at the start of a new chat can select the smaller cached 7B. If only 7B is installed, short simple questions may fall back to it. An unavailable explicit model or harder task never falls back to an external service. New chats start on Auto. A manual Model choice is saved for that conversation. Choose Auto to clear its override.

## Choose Deep Reasoning

If the optional Inkling runtime is installed, select **Deep Reasoning · Inkling** from **Model** when analyzing a production failure, migration or cross-file concurrency bug. Include the facts you have, then ask for the evidence behind the diagnosis and what would disprove it. Check the cited source lines and validate any suggested change independently. GPT-OSS remains the default for everyday questions. For automatic selection, open **Response preferences** with the sliders button and turn on **Experimental Deep Routing** while **Model** is set to **Auto**. The setting stays saved on this Mac and starts off on a new profile. Selection and a short rationale appear with each answer. The Model menu overrides automatic selection for the current chat. See the [evaluation](deep-routing-validation.md) for typical wait times and known failure cases.

Inkling can spend a minute or more before displaying text. The status line distinguishes switching, warming, reading context and generating. The worker is limited to 420 seconds on a cold turn and 180 seconds on a warm turn. **Stop** releases it and saves the question. A failed start can lead to one clearly labeled GPT-OSS attempt. A pressure stop, an elapsed deadline or a partially visible answer requires you to choose whether to retry.

For terms that span multiple domains, include a few words of context such as “HTTP retries” or “electrical panel.” Auto asks a brief question when it cannot choose among known meanings. For a fenced Python artifact with recognized restrictions, the app checks the syntax before showing code, and can attempt one local repair. If the result fails its checks, the app keeps the question available for reuse. Run behavior tests independently. [Restricted Python validation](python-constraint-validation.md)

## Get a checkable answer

Start a **new conversation** with both selectors on **Auto**, no attachment and no style override. Try one example at a time, including the backticks around snippets.

- `Compute (1001 + 63) // 64` gives 16.
- SQLite rows? `SELECT 6*7` gives one row with 42.
- Python output? `sum(i*i for i in range(4))` gives 14.
- Is `R1(A) R2(B) W1(B) W2(A)` conflict serializable? The cycle rules it out.

A **Local check** label means the worker evaluated that one supplied example with no language-model call. It reports the method and scope. Use a single fenced block tagged `sql`, `python` or `schedule` for multiple lines. Provide SQL data inline using `VALUES` or a common table expression. Checks cannot see a database, repository or attachment. The Python subset handles small expressions, assignments, loops, conditions and selected built-ins. It rejects imports, attribute access and many valid Python programs. Arithmetic treats decimal literals as exact fractions. Schedule identifiers are case-sensitive.

Unsupported examples normally receive an ordinary model answer. A model label means the answer is unverified, even if it sounds certain. Ask a follow-up for an explanation or choose a model manually to bypass the checks. A verified example does not establish general correctness. See [measured results and limitations](reasoning.md).

## Ask for a structured result or an engineering check

Add one `Result schema:` line to your question to request a typed JSON result. For an object, use `Result schema: {"pending":"integer","stable":"boolean"}`. For positional output, use `Result schema: [{"pending":"integer"},{"stable":"boolean"}]`. The response should start with `Result:` followed by JSON. Ask for any explanation on the next line. Choices include integer, number, string, boolean, array, object and null. Type checks cover the named top-level values.

If the model returns a matching named object for an array request, the app can put those same values into the declared order. A repaired format can still contain wrong values. Extra keys, missing values and mismatched types stay visible with a format warning. The app waits for the response before validating structured output. Ordinary replies still stream.

For analysis that benefits from executing a small example, include an explicit verification block in the current first message. For instance, ask why a report doubled its amounts, then add the query with synthetic values.

````text
Verify example:
```sql
WITH invoice(v) AS (VALUES(7),(7))
SELECT SUM(v) FROM invoice
```
````

The worker can check one bounded example marked `sql`, `python`, `math` or `schedule`, and shows a separate **Local example check** receipt under the answer. Expand it to compare the observed value with the model's explanation. It uses the supplied snippet only. For document replies the app flags recognized line references outside the excerpts shown to the model. A reference to an available line can still misstate its contents.

## Work through a repository bug

Choose **Repository**, review the selected local source files, and continue in the same conversation for follow-ups. Turn on **Auto docs** when you want relevant bundled references. Set a persistent **Learning style** under response preferences. Repository snapshots disappear when you switch conversations or quit. Saved replies may quote source lines. See the [daily pilot workflow and limits](daily-pilot.md).

## Look up official technical references

Choose **Find docs** in the specialist picker for an immediate local lookup. Ask for a product, an error or an API. The result includes curated summaries and their official source links. If the index has no useful match, it says so.

For a model answer, select **Auto** and turn on **Auto docs** near the message box. Set **Auto docs by default** in **Response preferences** to make relevant bundled references available to new chats. The default starts off on a new profile. The message-box toggle applies only to the current chat and its override survives switching chats or quitting. Click **Use default** to let that chat follow the current default again.

Expand **Reference notes used** after a reply to inspect the version, original links and line identifiers. If you attach your own file, AgentForge keeps its separate line labels. Auto docs searches the local bundle when you send a question.

Read version-specific upstream docs before relying on a summary for production. AgentForge checks whether recognized reference citations were supplied to the model. It cannot certify the model's interpretation. For independent review using included subscriptions, see the [local engineering workflow](local-engineering.md).

## Privacy and limits

Personal material only. Keep company data, secrets and regulated information out. The app stores the text of saved chats and local attachment copies under `~/Library/Application Support/AgentForge/Personal/sessions.json`. This is an owner-only local JSON file, readable to your signed-in account. Use disk encryption. The app does not encrypt individual messages, control your Mac backups or prevent other processes under your account from reading the file. System input methods, clipboard sync and backups have their own settings.

The attachment picker rejects common secret markers, linked files and known cloud locations. This is a precaution with false positives and negatives. Choose a fully local file and check the contents first. Remove an attachment to stop sending that copy on future turns. Quoted material can persist in prior messages. Use the sidebar trash button and confirm to remove the conversation and its saved attachment from live history. This leaves the original file and existing backups alone.

Every answer is generated locally. Check calculations, compare source lines and test suggestions independently. Recent complete exchanges are prioritized within 4,608 prompt tokens on GPT-OSS and Inkling, and 8,192 on Qwen. These budgets include all instructions, the question, history and any excerpts. Incomplete replies are excluded. Output is bounded at 1,536 tokens, including internal reasoning, and a wall-time limit including startup. If a task is too large, ask for one section at a time.

## Troubleshooting

| Symptom | What to try |
|---|---|
| First answer takes longer | “Reasoning locally” can last tens of seconds before text appears. Cold startup reads several GB. Use Stop to cancel. |
| Memory warning | Close heavy applications, let memory pressure settle and retry. Do not bypass the guard. A smaller model is available if installed. |
| Missing model | For Qwen check the pinned Hugging Face cache. For GPT-OSS look for the dedicated Runtime/gguf directory. Follow setup below only when intentionally online. |
| Worker exits | Check the dedicated runtime, Python 3.13 framework, `/usr/bin/sandbox-exec`, installed weights and free disk space. Rebuild the pilot if needed. No unrestricted fallback is provided. |
| History is unreadable | Quit. Preserve a private copy of the Personal directory before recovery. Restore a known good same-account copy or move the damaged file aside for an empty start. |
| Unexpected role or answer | Pick a specific specialist, narrow the question and open the source. Use New conversation if old context no longer applies. |

## Setup for another Apple silicon Mac

This developer build targets macOS 14 or later and was exercised on an M5 with 24 GB. Use Xcode Command Line Tools, the python.org framework Python 3.13 at the path below, and uv. The existing terminal edition stays separate. Review the source before running. Setup may need internet for packages and weights. No automatic downloads occur during chat.

```sh
git clone https://github.com/bayush114/agentforge.git
cd agentforge
runtime="$HOME/Library/Application Support/AgentForge/Runtime"
uv venv --python /Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13 "$runtime"
uv pip sync --python "$runtime/bin/python" requirements-mac.lock
"$runtime/bin/python" -m agentforge download --model 9b
# Recommended for reasoning on a compatible Apple silicon Mac with enough headroom.
# Downloads approximately 12.1 GB. Verify free disk space and review the model terms.
"$runtime/bin/python" -BI pilot/setup_native.py oss-native
# Optional Deep Reasoning runtime. Allow at least 35 GB of free disk for setup.
"$runtime/bin/python" -BI pilot/setup_native.py inkling
# Optional second MLX model
"$runtime/bin/python" -m agentforge download --model 7b
bash pilot/build.sh "$HOME/Applications" --verified-routing
open "$HOME/Applications/AgentForge.app"
```

The GPT-OSS installer verifies pinned weights and llama.cpp, compiles the bridge with clang++ and refuses to replace an existing gguf directory. Use `--offline-source /path/to/artifacts` with the exact filenames and `include` tree from [the lock](../pilot/native.lock.json) for a fully offline install. To temporarily disable this engine, quit, move the gguf directory aside in Finder and reopen. Restoring it re-enables the engine. Keep a known-good copy when updating. If a bridge update changes its ABI, rebuild it alongside the old runtime and replace the directory only while the app is closed.

Inkling is installed separately under `Runtime/deep-inkling`. The build pins the public Apache-2.0 weights and uses a local receipt tied to the verified file. Quit first if you need to move that directory aside. GPT-OSS remains available independently.

The bundle uses a local ad hoc signature. The existing runtime and weights remain compatible. It is built on the Mac and has no updater. Do not disable Gatekeeper or sandbox protections. A newly installed Mac should run the synthetic checks before using real material.

## Update and roll back

Quit first. Back up Personal privately. In a clean checkout use `git pull --ff-only`, inspect release notes and any dependency changes. Run `bash pilot/build.sh "$(mktemp -d)" --verified-routing` to stage a replacement that offers the opt-in routing setting. Verify its signature with `codesign --verify --strict` followed by the bundle path. Move the existing installed app aside in Finder, replace it with the verified build and reopen it. The build script refuses to overwrite an existing bundle. Preserve the old runtime alongside the previous app when changing its model profile. The 2.5.1 verified path uses the approved batch-256 Inkling profile, installed with `--inkling-prefill-batch 256`. Restore the matching prior app and model profile together when rolling back. Keep v1 untouched. Roll back by restoring the prior app, matching runtime and backup if needed.
