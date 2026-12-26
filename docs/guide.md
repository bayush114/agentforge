# Your first session

## 1. Start safely

After [installation](../README.md#install), run `forge demo`. The first load may take a moment. Expect two initially failing tests, a proposed fix and a passing run if the model solves the task. The demo changes only its temporary fixture. Running `forge` inside a personal Git repository opens chat. A second option is `forge ~/code/my-project`.

Use a repository you own and trust. Keep sensitive code, keys, personal records and work projects out of scope. Do not paste secrets into prompts. The assistant reads eligible tracked files on the Mac. A conservative filter can miss sensitive text or omit harmless files.

## 2. Explore without writing

| Try this | What happens |
| --- | --- |
| `/files` | List up to 30 eligible tracked files |
| `/symbol quote` | Find declarations by name, including Java methods and SQL indexes |
| `/deps pricing.py` | See static imports and importers, or Java and SQL symbol hints |
| `/debug Why is an invoice charged twice?` | Ask for likely causes, a reproducer and a regression test |
| `/design Add a durable retry queue` | Compare options, risks and a migration test against current code |
| `/find quote(` | Search for literal text with file and line references |
| `/explain How is the total calculated?` | Trace the relevant code |
| `What happens for an empty order?` | Ask a read-only follow-up |
| `/plan Add discounts without changing old invoices` | Request design options, steps and tests |
| `/review Check the changed code for regressions` | Review eligible working changes against HEAD or selected excerpts on a clean tree |
| `/learn Explain optimistic concurrency with an example` | Ask a standalone question without repository context |
| `/clear` | Forget the short discussion history |
| `/quit` | Leave the terminal |

Chat keeps excerpts of the last two read-only exchanges in memory. Edits and undo clear them. Learning prompts are separate. Files are rediscovered on each request. Standalone learning works outside a checkout with `forge learn --task "Compare queues and streams"`.

The context label shows what the model actually received. Review covers at most three existing tracked files with up to 1,800 characters of diff each. New untracked files, deleted files, renamed paths and some large files can be absent. A clean tree triggers a source review. Validate any findings against the source.

Look for **Source lines checked locally**. These are lines the agent actually saw. Check their meaning yourself. A warning indicates missing or out-of-context references. Ask a narrower question with the exact method, path or column name. Java, SQL and TSX are available for reading only. Try `/learn Explain composite indexes with a small example` for standalone tutoring.

### When the answer looks incomplete

Start with `/symbol` and `/find` to check the exact spelling and path. For a mistaken write, name the field and give the smallest input that reproduces it. Look for the actual precondition and assignment in the cited source. For a failed sync, check both ends of the request and local state after an interrupted response. Compare the explanation to a regression test before relying on it.

A **Privacy filter omitted** message counts candidate paths or contents excluded from discovery. The count can include harmless strings such as Python's `import secrets`. The agent omits the entire matching file and never offers an override. No eligible source means a project question stops. Use `/learn` for a general question. When possible, keep configuration and authentication separate from pure application logic. For a restricted module, build a minimal independent example with synthetic values in a disposable repository. Keep real credentials and sensitive files out of prompts, notes and fixtures.

### Remember a project

Memory starts off. In chat, try

```text
/memory on
/note Store all prices as integer cents
/design Where should rounding happen?
/checkpoint Check the invoice boundary tests
```

Confirm the displayed task and next step only if safe to store. Next time, open the same checkout and type `/resume`, then ask a follow-up. A changed HEAD blocks resume. Review `/memory show` and ask a new question. Edits always require a fresh task and approvals.

- `/memory off` stops using notes, keeps saved data and clears the discussion. `/clear` clears the discussion alone.
- `/forget` asks before deleting this checkout's memory. It leaves run journals intact.
- Files under `~/.agentforge/projects` are private plaintext. Save only short, non-sensitive notes. There is no automatic transcript, code or tool history in project memory. Backups and journals are separate. Moving a checkout can leave a disconnected memory file. Keep one session open per project.

## 3. Make a change

Start with a specific behavior and an existing failing test. For example, type

```text
/edit Fix shipping quotes so a partial carton rounds up using exact integer arithmetic and the free shipping threshold includes equality. Preserve the 325 cent rate.
```

1. Check **Editable**, **Tests** and **Context**. If the set looks wrong, decline. A normal message asking for a fix is still read-only.
2. Type `yes` to run the baseline. Inspect the plan and every file in the diff. The actual patch can differ from the model's explanation.
3. Type `yes` to test that patch in a disposable directory. A failure can trigger a new proposal. A repeated failed diff is rejected. The default budget is two proposals.
4. After a passing result, type `yes` to change the working files. Any other response leaves a reviewable patch. No changes are staged, committed or pushed.
5. Check `git diff` and run your complete suite before committing. Stop any format-on-save tools during application.

For exact control, run a one-shot task from the shell. Repeat file options for additional inputs.

```sh
forge run ~/code/shop --task "Fix carton rounding and threshold equality" \
  --edit packing.py --edit pricing.py --test test_shipping.py \
  --suite pytest --attempts 2
```

Add `--regression test_returns.py` for an existing second suite. The controller runs it in a fresh sandbox after a passing primary check. A failure blocks application and uses the remaining proposal budget. Large inputs can show a shortened view to the model. Tests still receive the entire selected snapshot.

Use `--context relative/path.py` for additional read-only code. For TypeScript, choose `--suite node` and include `*.test.ts` or `*.spec.ts` tests using `node:test`. Ordinary `unittest` modules can use `--suite unittest`. Discovery defaults to pytest for Python. The budget must be between one and three.

## 4. Inspect or undo

The terminal prints a private directory such as `~/.agentforge/runs/run-abcd1234`. Keep it private. It can contain source code and model output.

- `events.jsonl` records the revision, selected paths, decisions and outcomes for edits.
- `attempt-1.diff` and later diffs preserve valid proposals.
- `verified.diff` is the last passing patch. Inspect it with `less`.
- `transaction.json` and `rollback.diff` support recovery after an approved write.

Use the actual printed ID in `/undo run-abcd1234` or `forge undo ~/code/shop --run run-abcd1234`. Check the reverse diff before typing `yes`. Undo refuses changed or staged content. After a crash, this also handles a partially applied set when each file still matches its original or proposed bytes. If it refuses, preserve your current work and compare the saved diffs manually.

## Troubleshooting

- **No model cached.** Run `forge download` online once. Use `forge download --model 7b` or `--model 14b` or `--model 9b-q8` for alternatives, then `/model 7b`, `/model 9b` or `/model 14b`. There is no cloud fallback.
- **No related tests or too much context.** Narrow the task or use explicit inputs. Choose at most 32 files totaling 512,000 bytes, with at most 256,000 bytes per explicit file. Discovery skips files over 128,000 bytes. A dense prompt can still exceed 8,192 tokens. Include transitive imports and package initializers when needed.
- **Selected file has changes.** Review the existing work. Use another clean checkout for repairs if you need to keep working changes. Read-only modes still work.
- **Import or compile errors.** Only the selected files and fixed test dependencies are available. The TypeScript runner targets Node ESM with explicit relative extensions and checks unused parameters. TS6133 can block a proposal when an input stops affecting behavior. Existing unused parameters in a selected dependency can also block a run. Review the affected function and keep both default and non-default cases covered. pytest disables project conftest and plugin autoloading.
- **Tests pass but the result looks wrong.** Decline the write. Add a regression test to the project and retry from a clean revision. The agent can only verify what the selected checks exercise.
