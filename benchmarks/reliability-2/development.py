import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop_grade import GOLD, MODE_KEYS

from agentforge.engine import decode

for p in sys.argv[1:]:
    rows = list(map(json.loads, Path(p).read_text().splitlines()))
    for m in sorted({x["mode"] for x in rows}):
        r = [x for x in rows if x["mode"] == m]
        passed = []
        for x in r:
            try:
                ok = (
                    x["stop"] == "stop"
                    and decode(x["answer"]) == {**GOLD, **MODE_KEYS}[x["case"]]
                )
            except (ValueError, RecursionError):
                ok = False
            if ok:
                passed.append(x["case"])
        print(
            p,
            m,
            len(r),
            len(passed),
            passed,
            statistics.median(x["wall_s"] for x in r),
            max(x["maxrss_gib"] for x in r),
            max(x["swap_delta_mib"] for x in r),
        )
