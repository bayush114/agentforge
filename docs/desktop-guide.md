# AgentForge for Mac · Personal pilot

**Open AgentForge from the Dock.** If the icon is gone, open `~/Applications/AgentForge.app` in Finder, then use Options → Keep in Dock. The window starts without loading a model. No terminal, login, repository, API key or running server is needed after installation.

## Your first five minutes

1. Leave **Specialist** and **Model** on **Auto**. Ask “Explain an isolation anomaly with two transactions and quiz me.” Choose Send or press Command–Return. The first answer includes local model startup. The role and model appear above each reply.
2. Ask a follow-up. Each chat has its own recent context. Command–N starts a new one. Search the sidebar to find an older conversation. The guidance under the sliders button applies until you change chats.
3. Choose **Attach text** with a personal UTF-8 `.txt`, `.md` or `.markdown` file up to 128 KiB. A new chat opens if you were already talking. Ask “What changed, which lines support it, and what is missing?” Open the file chip to compare numbered lines. An excerpts label means only part of the document fit. Citations are generated and may be wrong.
4. Try “Review this pseudocode for races” or “Design a rollout with rollback criteria.” Select a role manually if Auto misses your intent. Code in a reply is an untested suggestion. This app cannot access a repository, run tests, apply changes or open links.
5. **Stop** ends a generation and releases the worker. **Unload model** releases it between questions. It also unloads automatically after five idle minutes. Command–Q or closing the window quits the app. There is no background server to manage.

Auto normally chooses Qwen3.5 9B 4-bit. For brief general or learning questions without attachments, “Quick answer” or “Fast reply” at the start of a new chat can select the smaller cached 7B. If only 7B is installed, short simple questions may fall back to it. An unavailable explicit model or harder task never falls back to an external service. Manual choices apply until you change the conversation.

## Privacy and limits

Personal material only. Keep company data, secrets and regulated information out. The app stores the text of saved chats and local attachment copies under `~/Library/Application Support/AgentForge/Personal/sessions.json`. This is an owner-only local JSON file, readable to your signed-in account. Use disk encryption. The app does not encrypt individual messages, control your Mac backups or prevent other processes under your account from reading the file. System input methods, clipboard sync and backups have their own settings.

The attachment picker rejects common secret markers, linked files and known cloud locations. This is a precaution with false positives and negatives. Choose a fully local file and check the contents first. Remove an attachment to stop sending that copy on future turns. Quoted material can persist in prior messages. Use the sidebar trash button and confirm to remove the conversation and its saved attachment from live history. This leaves the original file and existing backups alone.

Every answer is generated locally. Check calculations, compare source lines and test suggestions independently. Recent complete exchanges are prioritized within 8,192 prompt tokens. Incomplete replies are excluded. Output is bounded at 1,536 tokens or 120 seconds. If a task is too large, ask for one section at a time.

## Troubleshooting

| Symptom | What to try |
|---|---|
| First answer takes longer | Wait for “Loading model” to change to “Generating”. Cold startup reads several GB. Use Stop to cancel. |
| Memory warning | Close heavy applications, let memory pressure settle and retry. Do not bypass the guard. A smaller model is available if installed. |
| Missing model | Confirm the requested pinned revision is cached in the default Hugging Face Hub directory. Follow setup below only when intentionally online. |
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
# Optional second local model
"$runtime/bin/python" -m agentforge download --model 7b
bash pilot/build.sh
open "$HOME/Applications/AgentForge.app"
```

The bundle uses a local ad hoc signature. It is built on the Mac and has no updater. Do not disable Gatekeeper or sandbox protections. A newly installed Mac should run the synthetic checks before using real material.

## Update and roll back

Quit first. Back up Personal privately. In a clean checkout use `git pull --ff-only`, inspect release notes and any dependency changes. Run `bash pilot/build.sh "$(mktemp -d)"` to build a replacement in staging. Verify its signature with `codesign --verify --strict` followed by the bundle path. Move the existing installed app aside in Finder, replace it with the verified build and reopen it. The build script refuses to overwrite an existing bundle. If a runtime change is required, preserve the old runtime and recreate the dedicated environment at the same path using the reviewed lock. Keep v1 untouched. Roll back by restoring the prior app, matching runtime and backup if needed.
