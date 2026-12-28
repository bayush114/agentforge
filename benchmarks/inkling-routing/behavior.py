"""Evaluate four languages with frozen fixtures and fail-closed execution."""

import argparse
import ast
import json
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agentforge.runner import LIMITS, invoke, run_tests
from pilot.checks import Trace, Unsupported, query

JAVA_CASES = (
    ((0, 5, 3, 3), (1, 5, 40, 10), (3, 5, 40, 40), (4, 3, 55, 48)),
    ((2147483647, 0, 9223372036854775807, 0),
     (2147483647, 1, 9223372036854775807, 9223372036854775807),
     (1, 4611686018427387904, 9223372036854775807, 9223372036854775807),
     (99, 7, 0, 0)),
)
TS_CASES = (
    (([[8, 9], [6, 8], [1, 4], [2, 3], [3, 6]], [[1, 9]]),),
    (([[-2, 0], [8, 9], [1, 4]], [[-2, 0], [1, 4], [8, 9]]), ([], [])),
)
PY_CASES = (
    ((6, [-7, 2, -8, -1, -2], (0, 3)), (0, [-1, 1, -1, -1], (0, 2))),
    ((4, [], (4, 0)), (1, [-2, -3, 8, -4], (5, 2)), (5, [-5, 0], (0, 0))),
)
SQL_CASES = (
    ([4, 1, 5, 2, 3],
     [(1, 1, 10, "done"), (1, 2, 11, "failed"), (2, 4, 20, "done"),
      (2, 4, 21, "failed"), (3, 1, 22, "failed"), (3, 1, 23, "done"),
      (4, 7, 24, "done"), (99, 3, 25, "done"), (None, 9, 26, "done")], [[3], [4]]),
    ([7, 1, 4], [(7, 5, 32, "done"), (7, 3, 90, "failed"), (4, 2, 31, "done"),
                 (1, 1, 30, "retry")], [[4], [7]]),
)
LANGUAGES = ("java", "typescript", "python", "sql")


def fenced(text, kind):
    answer = text.strip()
    aliases = {"typescript": r"(?:typescript|ts)", "python": r"(?:python|py)"}
    language = aliases.get(kind, kind)
    pattern = rf"```{language}[ \t]*\n(.*?)\n```"
    blocks = list(re.finditer(pattern, answer, re.IGNORECASE | re.DOTALL))
    if len(blocks) == 1 and len(blocks[0][1]) <= 6000:
        return blocks[0][1].strip(), blocks[0][0] == answer
    return None, False


def python_check(source):
    tree = ast.parse(source)
    if any(
        isinstance(node, ast.Call)
        or isinstance(node, ast.Name) and node.id == "changes" and isinstance(node.ctx, ast.Store)
        for node in ast.walk(tree)
    ):
        raise Unsupported()
    def matches(balance, changes, expected):
        program = f"balance = {balance}\nchanges = {changes!r}\n{source}"
        nodes = ast.parse(program)
        if len(list(ast.walk(nodes))) > 250 or not isinstance(nodes.body[-1], ast.Expr):
            raise Unsupported()
        interpreter = Trace(program, False)
        interpreter.statements(nodes.body[:-1])
        return interpreter.expr(nodes.body[-1].value) == expected

    return [all(matches(*case) for case in group) for group in PY_CASES]


def sql_literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, str):
        return "'" + value.replace("'", "''") + "'"
    return str(value)


def sql_check(source):
    if not re.match(r"(?i)^select\b", source):
        raise Unsupported()
    checks = []
    for jobs, events, expected in SQL_CASES:
        jb = ",".join(f"({job})" for job in jobs)
        ev = ",".join("(" + ",".join(map(sql_literal, row)) + ")" for row in events)
        result = query(
            f"WITH jobs(id) AS (VALUES {jb}), events(job_id,seq,event_id,state) AS (VALUES {ev})\n{source}"
        )
        checks.append(result.value == expected and re.match(r"\d+ row\(s\) · id\.", result.detail) is not None)
    return checks


def typescript_check(source):
    checks = []
    for group in TS_CASES:
        test = """import { strict as assert } from 'node:assert';
import test from 'node:test';
import { mergeWindows } from './solution.ts';
test('merges and preserves input', () => {
"""
        for incoming, expected in group:
            data = json.dumps(incoming)
            test += "{ " + f"const input: Array<[number, number]> = {data};\n" + (
                f"assert.deepEqual(mergeWindows(input), {json.dumps(expected)});\n"
                f"assert.deepEqual(input, {data});\n"
            ) + "}\n"
        test += "});\n"
        result = run_tests({"solution.ts": source, "verify.ts": test}, ["verify.ts"], suite="node")
        checks.append(result.status == "passed")
    return checks


def java_command(work, home, executable, arguments):
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise RuntimeError("Java evaluation requires the verified macOS sandbox")
    binary = (home / "bin" / executable).resolve(strict=True)
    if home not in binary.parents:
        raise ValueError("Java executable is outside the verified JDK")
    policy = """(version 1)
    (deny default)
    (allow process-exec (literal (param "BIN")))
    (allow sysctl-read file-read-metadata)
    (allow file-read* file-map-executable
      (literal "/") (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share")
      (subpath "/private/var/db/dyld") (literal "/dev/null") (literal "/dev/urandom")
      (subpath (param "JDK")) (subpath (param "WORK")))
    (allow file-write* (subpath (param "WORK")))
    """
    return [
        sys.executable, "-I", "-S", "-c", LIMITS, "/usr/bin/sandbox-exec",
        "-D", f"BIN={binary}", "-D", f"JDK={home}", "-D", f"WORK={work}",
        "-p", policy, str(binary), *arguments,
    ]


def java_check(source, home):
    if home is None:
        raise RuntimeError("A verified offline Temurin JDK is required")
    jvm = ["-Xint", "-Xms16m", "-Xmx64m", "-XX:ActiveProcessorCount=2",
           "-XX:+UseSerialGC", "-XX:-UsePerfData", "-XX:+DisableAttachMechanism"]
    checks = []
    for group in JAVA_CASES:
        rows = "\n".join(
            f"    if (Retry.delay({attempts}, {base}L, {cap}L) != {expected}L) throw new AssertionError();"
            for attempts, base, cap, expected in group
        )
        harness = (
            "class Verify { public static void main(String[] args) {\n"
            + rows + '\n    System.out.println("FORGE_JAVA_OK");\n} }\n'
        )
        with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="forge-route-java-") as folder:
            work = Path(folder).resolve()
            (work / "Retry.java").write_text(source)
            (work / "Verify.java").write_text(harness)
            jvm_flags = [*jvm, f"-Djava.io.tmpdir={work}"]
            javac = [*("-J" + flag for flag in jvm_flags), "-proc:none", "-classpath", str(work),
                     "Retry.java", "Verify.java"]
            compiled = invoke(work, java_command(work, home, "javac", javac), 12, "")
            if compiled.status != "passed":
                checks.append(False)
                continue
            command = java_command(work, home, "java", [*jvm_flags, "-cp", str(work), "Verify"])
            checks.append(invoke(work, command, 8, r"(?m)^FORGE_JAVA_OK$").status == "passed")
    return checks


def evaluate(row, kind, java_home=None):
    source, format_ok = fenced(row.get("answer", ""), kind)
    status = row.get("stop", "missing")
    checks = [False, False]
    if source and status == "complete":
        try:
            if kind == "java":
                checks = java_check(source, java_home)
            elif kind == "typescript":
                checks = typescript_check(source)
            elif kind == "python":
                checks = python_check(source)
            elif kind == "sql":
                checks = sql_check(source)
        except (ValueError, TypeError, SyntaxError, KeyError, IndexError, OverflowError,
                RecursionError, sqlite3.Error) as error:
            status = type(error).__name__
    return {"id": kind, "format": format_ok, "checks": checks, "status": status}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("results", type=Path)
    parser.add_argument("--java-home", type=Path, required=True)
    opts = parser.parse_args()
    answers = {r["id"]: r for r in map(json.loads, opts.results.read_text().splitlines())}
    for kind in LANGUAGES:
        print(json.dumps(evaluate(answers.get(kind, {}), kind, opts.java_home.resolve())))


if __name__ == "__main__":
    main()
