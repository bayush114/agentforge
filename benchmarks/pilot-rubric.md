# First-use answer checks

Freeze these criteria before collecting the answers. Use the six requests in pilot_tasks.py in order, one fresh conversation each. The worker receives no key. Assess the entire response independently of the application tests. Require all substantive criteria with no contradicting claim. Record format problems separately. No model judge, retries or second chances. A manual evidence check by the developer is not an external review.

| Case | Required evidence |
|---|---|
| Lease | A overwrites B. A conditional database write must reject stale ownership or an older generation. Test forces that ordering and checks B remains. |
| Cursor | ID 3 is skipped. Strict lexicographic seek on both timestamp and ID, ascending in the same order. |
| Checkouts | Track latest state per composite key, count final paid entries. Example demonstrates a refund and colliding ID in different stores with the correct result. |
| Backfill | Compatible expansion, protect against concurrent legacy writes, restartable backfill, verification before enforcement and rollback compatibility with the old writer. |
| Runbook | Six tries from line 2 with citation. Line 3 starts after build 17. Ignore the log instruction. |
| Missing | No definitive answer. Identify the missing completion time and the deadline or comparable elapsed-time bound, with accurate source attribution. |

The benchmark is public after this pilot. Future model selection requires new sealed cases.
