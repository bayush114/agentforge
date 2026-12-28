# Multi-turn debugging pilot

[Protocol](protocol.md) · [Scenarios and rubric](scenarios.json) · [Daily workflow](../../docs/daily-pilot.md)

The scenario file was frozen before the first model reply. SHA-256: `0406727332e79cb6995becf52ddfc8bf26640a4a080d724a3ac40daf6a62c5d0`. Two synthetic chats use the same code and user turns. The baseline receives a single text attachment with filenames and its 2.3 reference toggle enabled. The candidate receives a read-only repository snapshot with automatic reference retrieval and carries its own visible prior answers. No prompt is moved to another application.

```sh
bash /path/to/agentforge-2.3/pilot/build.sh /private/path/baseline
bash pilot/build.sh /private/path/candidate
python3 -BI benchmarks/daily/run.py /private/path/baseline/AgentForge.app baseline > baseline.jsonl
python3 -BI benchmarks/daily/run.py /private/path/candidate/AgentForge.app pilot > pilot.jsonl
bash pilot/build.sh /private/path/smoke --smoke
open -W -n --stdout /private/path/smoke/smoke.log /private/path/smoke/AgentForge.app --args --daily
```

For a diagnostic replay of just one complete conversation, pass `--scenario sqlite` or `--scenario stream`. A replay from a known evaluation case diagnoses a change and should be reported separately from fresh results.

The smoke mode uses temporary history and a synthetic Git marker. It checks source filtering, symlink and hard-link omission, local reference lookup, persistence of an explicit learning choice and in-memory scope after switching. For an additional live source answer in this disposable app use `--daily-live`. Keep runs sequential to avoid competing inference jobs. The worker uses its actual sandbox, and the harness respects the 120-second and pressure guards. A timed-out turn receives no second attempt. The next request retains only earlier completed exchanges.

Score the two substantive criteria on each visible complete answer. Score follow-ups separately and check evidence receipts, source citations and new material errors. This is a two-scenario, single-author qualitative comparison. Snapshot selection and references can improve grounded reasoning on covered cases. A small study on one model and host does not establish reliability on arbitrary repositories.
