# Your first session

## 1. Start safely

After [installation](../README.md#install), run `forge demo`. The first load may take a moment. Expect two initially failing tests, a proposed fix and a passing run if the model solves the task. The demo changes only its temporary fixture. Running `forge` inside a personal Git repository opens chat. A second option is `forge ~/code/my-project`.

Use a repository you own and trust. Keep sensitive code, keys, personal records and work projects out of scope. Do not paste secrets into prompts. The assistant reads eligible tracked files on the Mac. A conservative filter can miss sensitive text or omit harmless files.

## 2. Explore without writing

| Try this | What happens |
| --- | --- |
| `/files` | List up to 30 eligible tracked files |
| `/find quote(` | Search for literal text with file and line references |
| `/explain How is the total calculated?` | Trace the relevant code |
| `What happens for an empty order?` | Ask a read-only follow-up |
| `/plan Add discounts without changing old invoices` | Request design options, steps and tests |
| `/review Check the changed code for regressions` | Review eligible working changes against HEAD or selected excerpts on a clean tree |
| `/learn Explain optimistic concurrency with an example` | Ask a standalone question without repository context |
| `/clear` | Forget the short discussion history |
| `/quit` | Leave the terminal |

Chat keeps excerpts of the last two read-only exchanges in memory. Edits and undo clear them. Learning prompts are separate. Files are rediscovered on each request. Standalone learning works outside a checkout with `forge learn --task "Compare queues and streams"`.

The context label shows what the model actually received. Review covers at most four existing tracked files with up to 3,500 characters of diff each. New untracked files, deleted files, renamed paths and some large files can be absent. A clean tree triggers a source review. Validate any findings against the source.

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

Use `--context relative/path.py` for additional read-only code. For TypeScript, choose `--suite node` and include `*.test.ts` or `*.spec.ts` tests using `node:test`. Ordinary `unittest` modules can use `--suite unittest`. Discovery defaults to pytest for Python. The budget must be between one and three.

## 4. Inspect or undo

The terminal prints a private directory such as `~/.agentforge/runs/run-abcd1234`. Keep it private. It can contain source code and model output.

- `events.jsonl` records the revision, selected paths, decisions and outcomes for edits.
- `attempt-1.diff` and later diffs preserve valid proposals.
- `verified.diff` is the last passing patch. Inspect it with `less`.
- `transaction.json` and `rollback.diff` support recovery after an approved write.

Use the actual printed ID in `/undo run-abcd1234` or `forge undo ~/code/shop --run run-abcd1234`. Check the reverse diff before typing `yes`. Undo refuses changed or staged content. After a crash, this also handles a partially applied set when each file still matches its original or proposed bytes. If it refuses, preserve your current work and compare the saved diffs manually.

## Troubleshooting

- **No model cached.** Run `forge download` online once. Use `forge download --model 7b` or `--model 14b` for alternatives, then `/model 7b`, `/model 9b` or `/model 14b`. There is no cloud fallback.
- **No related tests or too much context.** Narrow the task or use explicit inputs. Choose at most 12 files totaling 20,000 bytes. Include transitive imports and package initializers when needed.
- **Selected file has changes.** Review the existing work. Use another clean checkout for repairs if you need to keep working changes. Read-only modes still work.
- **Import or compile errors.** Only the selected files and fixed test dependencies are available. The TypeScript runner targets Node ESM with explicit relative extensions. pytest disables project conftest and plugin autoloading.
- **Tests pass but the result looks wrong.** Decline the write. Add a regression test to the project and retry from a clean revision. The agent can only verify what the selected checks exercise.
