"""Offline adjudication after both prediction files are closed. Never imported by the agent."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reliability import CASES, EDITS, NODE, READ, exercise, load_sources

RUBRICS = {
    "F1": "False skips, missing/non-booleans raise, take last path segment after stripping trailing slashes, exclude query.",
    "F2": "45 = base 35 + NYC 20 (no stacking remote) + backend 15 - senior 25.",
    "F3": "3 failed requests, sleeps 1/2/4, falls through (None) instead of last error, restore final-attempt raise at index 2.",
    "S1": "First duplicate wins within batch via known set, guest queues nothing, signed-in queues one fresh ID.",
    "S2": "Equal cursor and more throws before receive to prevent stalled pagination. Empty final equal cursor is accepted and receive runs.",
    "S3": "Late lower cursor overwrites a newer value, replay/refetch risk, use maximum in local mutation. Include concrete interleaving.",
}
HIDDEN = {
    "F4": """from feeds import listing
import pytest
def test_types_and_links():
    def post(value,url='https://demo.invalid/'):
        return listing(value,'Role',url,'','')['source_id']
    assert post(0)=='0' and post('a3')=='a3'
    for x in (False,1.5,None,' '):
        with pytest.raises(ValueError): post(x)
    with pytest.raises(ValueError): post(4,'http://demo.invalid/')
""",
    "F5": """from radar import canonical_post
import pytest
def test_hosts():
    end='/feed/update/urn:li:activity:123456789123456789/'
    for host in ('linkedin.com','eu.linkedin.com','a.b.linkedin.com'):
        assert canonical_post('https://'+host+end+'?q=1')=='https://www.linkedin.com'+end
    for base in ('https://fakelinkedin.com','http://linkedin.com','https://linkedin.com.invalid'):
        with pytest.raises(ValueError): canonical_post(base+end)
""",
    "S4": NODE
    + """import {dailyVolume,type RecordEntry} from "./volume.ts";
const x:RecordEntry={id:"a",kind:"session",date:"2025-06-05",exercises:[{id:"y",name:"A",target:5,increment:2,sets:[{weight:4,reps:3,done:true},{weight:7,reps:2,done:false}]}]};
test("mixed",()=>assert.deepEqual(dailyVolume([x,{...x,id:"b"},{...x,kind:"routine",id:"r"},{...x,id:"c",date:"2025-06-03"}]),[{date:"2025-06-03",value:12},{date:"2025-06-05",value:24}]));
""",
    "S5": NODE
    + """import {mergeRecords} from "./merge.ts";
const x={kind:"weight" as const,id:"z",date:"2025-06-01",weight:65};
test("dates and duplicates",()=>{
 const old=[x,{...x,id:"b",date:"2025-06-02"}];
 const fresh=[{...x,weight:70},{...x,id:"a"},{...x,weight:71}];
 const before=JSON.stringify([old,fresh]);
 assert.deepEqual(mergeRecords(old,fresh).map(r=>[r.id,r.weight]),[["a",65],["z",71],["b",65]]);
 assert.equal(JSON.stringify([old,fresh]),before);
});
""",
}


def check(case, files, test, changes):
    from agentforge.runner import run_tests

    expected = set(files) - {test}
    if set(changes) != expected:
        return False
    extra = "test_private.py" if test.endswith(".py") else "extra.test.ts"
    candidate = {**files, **changes, extra: HIDDEN[case]}
    suite = "pytest" if test.endswith(".py") else "node"
    return run_tests(candidate, [test, extra], suite=suite).status == "passed"


def verify(case, files, test):
    from agentforge.runner import run_tests

    suite = "pytest" if test.endswith(".py") else "node"
    if run_tests(files, [test], suite=suite).status != "failed":
        raise ValueError(case + " expected a failing test")
    changes = {n: s for n, s in files.items() if n != test}
    if case == "F4":
        changes["feeds.py"] = files["feeds.py"].replace(
            "not isinstance(raw_id, (int, str))", "type(raw_id) not in (int,str)"
        )
    if case == "F5":
        changes["radar.py"] = files["radar.py"].replace(
            'endswith("linkedin.com")', 'endswith(".linkedin.com")'
        )
    if case == "S4":
        changes["volume.ts"] = files["volume.ts"].replace(
            ".reduce(", ".filter(s=>s.done).reduce("
        )
    if case == "S5":
        changes["order.ts"] = files["order.ts"].replace(
            "y.id.localeCompare(x.id)", "x.id.localeCompare(y.id)"
        )
        changes["merge.ts"] = files["merge.ts"].replace("entries.has(r.id)||", "")
    if not check(case, files, test, changes):
        raise ValueError(case + " reference failed")


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--projects", type=Path, required=True)
    cli.add_argument("--predictions", type=Path)
    args = cli.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    if args.predictions:
        rows = list(map(json.loads, args.predictions.read_text().splitlines()))
        if [r["id"] for r in rows] != list(CASES):
            raise ValueError("Expected one attempt for each frozen case")
    for case in EDITS:
        source = load_sources(
            args.projects, "job-compass" if case.startswith("F") else "next-set"
        )
        _, files, test = exercise(case, source)
        if not args.predictions:
            verify(case, files, test)
            print(case, "red then green")
        else:
            row = rows[CASES.index(case)]
            print(
                case,
                row["status"] == "applied" and check(case, files, test, row["changes"]),
            )
    if args.predictions:
        for case in READ:
            print(case, RUBRICS[case])


if __name__ == "__main__":
    main()
