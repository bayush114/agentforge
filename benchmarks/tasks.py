"""Derive repair exercises from pinned source and synthetic fixtures."""

import ast
import json


def function(source, name):
    tree = ast.parse(source)
    return (
        ast.get_source_segment(
            source,
            next(
                x
                for x in tree.body
                if isinstance(x, ast.FunctionDef) and x.name == name
            ),
        )
        + "\n"
    )


def exercise(case, source):
    if case.startswith("J"):
        main = source["backend/main.py"].splitlines(True)
        key = "import re\nfrom urllib.parse import urlsplit\n\n" + function(
            "".join(main[82:93]), "key"
        )
        body = """from identity import key

def job(**kw):
    return dict(dict(source_id='', source='API', company='  Demo   Labs', title='Engineer', location='Remote', url=''), **kw)
"""
        if case == "J5":
            return (
                "Refactor key in identity.py: ignore both query and fragment in the URL fallback. Preserve source ID priority, case folding and company fallback.",
                {
                    "identity.py": key,
                    "test_identity.py": body
                    + """
def test_campaign():
    assert key(job(url='https://Example.invalid/Job/#apply'))=='https://example.invalid/job'
    assert key(job(url='https://Example.invalid/Job/?x=1'))=='https://example.invalid/job'
""",
                },
                body
                + """
def test_priority():
    assert key(job(source_id='CaseA',url='https://example.invalid/'))=='api:CaseA'
    assert key(job())=='demo labs|engineer|remote'
    assert key(job(url='https://Example.invalid/J#apply?via=feed'))=='https://example.invalid/j'
""",
            )
        listing = "from urllib.parse import urlsplit\n\n" + function(
            source["backend/feeds.py"], "listing"
        )
        calls = (
            body
            + """from feeds import listing

def normalize(raw):
    return listing(raw, 'Engineer','https://example.invalid/1','','')['source_id']
"""
        )
        return (
            "Fix whitespace duplicates across listing in feeds.py and key in identity.py. Strip surrounding whitespace from each source_id at both boundaries. Keep case and the integer conversion in listing.",
            {
                "identity.py": key,
                "feeds.py": listing,
                "test_identity.py": calls
                + """
def test_padding():
    assert normalize('  Ac9 ')=='Ac9'
    assert key(job(source_id='  Ac9 '))=='api:Ac9'
""",
            },
            calls
            + """
def test_preserve():
    import pytest
    assert normalize(42)=='42'
    assert key(job(source_id=' X Y '))=='api:X Y'
    assert normalize(' A B ')=='A B'
    with pytest.raises(ValueError): normalize(' ')
""",
        )
    model = source["lib/model.ts"].splitlines(True)
    harness = (
        'import test from "node:test";\nimport assert from "node:assert/strict";\n'
    )
    if case == "N5":
        client = source["lib/sync-client.ts"]
        upload = client[
            client.index("export function uploadBatch") : client.index(
                "export async function syncAccount"
            )
        ]
        upload = upload.replace(
            "encoder.encode(JSON.stringify(clean)).length",
            "JSON.stringify(clean).length",
        )
        types = "".join(model[:3]) + model[14]
        prefix = (
            types
            + "type Cache={pending:string[],records:RecordEntry[]};\nconst batchLimit=1024*1024;\n"
        )
        rows = [
            {
                "kind": "session",
                "id": str(i),
                "date": "2026-01-01",
                "name": "Training",
                "exercises": [
                    {
                        "id": "x",
                        "name": "Press",
                        "target": 8,
                        "increment": 2.5,
                        "sets": [{"weight": 85, "reps": 8, "done": True}],
                    }
                ],
            }
            for i in range(140)
        ]
        fixture = (
            'import type {RecordEntry} from "./upload.ts";\nexport const archive:RecordEntry[]=[\n'
            + ",\n".join(json.dumps(r) for r in rows)
            + "\n];\n"
        )
        helper = (
            harness
            + """import {uploadBatch} from "./upload.ts";
import {archive} from "./archive.ts";
"""
        )
        return (
            "Debug uploadBatch in upload.ts. Count UTF-8 bytes of the serialized canonical records, not JS string length. Preserve the envelope, 50-item limit and pending filtering. The archive fixture is read-only.",
            {
                "upload.ts": prefix + upload,
                "archive.ts": fixture,
                "upload.test.ts": helper
                + """
test("international names",()=>{
  const records=archive.map(r=>({...r,name:"界".repeat(8000)}));
  const batch=uploadBatch({pending:records.map(r=>r.id),records});
  assert.equal(batch.length,43);
});
""",
            },
            helper
            + """
test("capacity and ordering",()=>{
  assert.equal(uploadBatch({records:archive,pending:archive.map(r=>r.id)}).length,50);
  const records=archive.map(r=>({...r,name:"a".repeat(8000)}));
  assert.equal(uploadBatch({records,pending:["1"]})[0].id,"1");
  assert.equal(uploadBatch({records,pending:records.map(r=>r.id)}).length,50);
  assert.throws(()=>uploadBatch({records,pending:[]}));
});
""",
        )
    helper = (
        harness
        + """import {suggestion,type Exercise} from "./progress.ts";
import {nextExercises} from "./repeat.ts";
const set={done:true,reps:8,weight:105};
const exercise:Exercise={id:"x",name:"Press",sets:[set,{...set,weight:100}],target:8,increment:2.5};
"""
    )
    return (
        "Repair progression across progress.ts and repeat.ts. suggestion should only increase when every set is done at target with identical weights. nextExercises must reset completion and preserve each original weight on mixed sets even if increase was requested.",
        {
            "progress.ts": "".join(model[:2]) + model[11].replace("s.done&&", ""),
            "repeat.ts": 'import {suggestion,type Exercise} from "./progress.ts";\n'
            + model[12].replace("increase&&s.increase", "increase"),
            "progress.test.ts": helper
            + """
test("mixed",()=>assert.deepEqual(nextExercises([exercise],true)[0].sets.map(s=>s.weight),[105,100]));
test("unfinished",()=>assert.equal(suggestion({...exercise,sets:[{...set,done:false}]}).increase,false));
""",
        },
        helper
        + """
test("qualified",()=>{
 const item={...exercise,sets:[set,set]};
 assert.equal(nextExercises([item],true)[0].sets[1].weight,107.5);
 assert.equal(nextExercises([item],false)[0].sets[1].weight,105);
 assert.equal(nextExercises([item],true)[0].sets[0].done,false);
 assert.equal(suggestion({...item,sets:[{...set,reps:7}]}).increase,false);
 assert.ok(set.done);
});
""",
    )


def check(root, case, files, hidden, status):
    from agentforge.runner import run_tests

    if status != "applied":
        return False
    changed = [n for n in files if files[n] != (root / n).read_text()]
    if len(changed) != (2 if case in ("N6", "J6") else 1) or "archive.ts" in changed:
        return False
    snapshot = {n: (root / n).read_text() for n in files}
    extra = "test_holdout.py" if case.startswith("J") else "holdout.test.ts"
    snapshot[extra] = hidden
    result = run_tests(
        snapshot, [extra], suite="pytest" if extra.endswith(".py") else "node"
    )
    return result.status == "passed"
