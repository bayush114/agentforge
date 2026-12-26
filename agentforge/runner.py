"""Run approved test suites in a fresh, restricted macOS process."""

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

HARNESS = """
import os, resource, runpy, sys, unittest
resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
resource.setrlimit(resource.RLIMIT_FSIZE, (262144, 262144))
sys.path.insert(0, os.getcwd())
suite = unittest.TestSuite()
for name in sys.argv[1:]:
    import types
    mod = types.ModuleType('selected_tests')
    mod.__dict__.update(runpy.run_path(name, run_name=mod.__name__))
    suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
if not suite.countTestCases():
    sys.exit('No tests found')
result = unittest.TextTestRunner().run(suite)
if not result.wasSuccessful() or result.testsRun <= len(result.skipped):
    sys.exit(1)
print('FORGE_TESTS_OK', flush=True)
"""


@dataclass(frozen=True)
class Result:
    status: str
    detail: str = ""


BASE = Path(__file__).resolve().parents[1]
PYTEST = BASE / ".pytest-deps"
MODULES = BASE / "node_modules"
LIMITS = """
import os, resource, sys
resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
resource.setrlimit(resource.RLIMIT_FSIZE, (262144, 262144))
os.execv(sys.argv[1], sys.argv[1:])
"""
PYTEST_MAIN = """
import os, sys
sys.path.insert(0, sys.argv[1])
import pytest
class Counts:
    passed = 0
    def pytest_runtest_logreport(self, report):
        if report.when == "call" and report.passed and not hasattr(report, "wasxfail"):
            self.passed += 1
counts = Counts()
sys.path.insert(0, os.getcwd())
code = pytest.main(["--disable-plugin-autoload", "--noconftest", "-p", "no:cacheprovider", "-p", "no:logging",
                    "-q", "--tb=short", *sys.argv[2:]], plugins=[counts])
if code or not counts.passed:
    sys.exit(1)
print("FORGE_TESTS_OK", flush=True)
"""


def sandbox(work, node=False, deps=None):
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists():
        raise RuntimeError(
            "Tests require macOS sandbox-exec. No unrestricted fallback."
        )
    binary = Path(sys.executable).resolve()
    framework = Path(sys.base_prefix) / "Resources/Python.app/Contents/MacOS/Python"
    if node:
        found = shutil.which("node")
        if not found or not Path(found).is_absolute():
            raise RuntimeError("Install Node 24.12+ or 26 first")
        binary = Path(found).resolve()
    elif framework.is_file():
        binary = framework.resolve()
    policy = """(version 1)
    (deny default)
    (allow process-exec (literal (param "BIN")))
    (allow sysctl-read file-read-metadata)
    (allow file-read* file-map-executable
      (literal "/") (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share")
      (subpath "/private/var/db/dyld") (literal "/dev/null") (literal "/dev/urandom")
      (literal (param "BIN")) (subpath (param "DEPS"))
      (subpath (param "RUNTIME")) (subpath (param "WORK")))
    (allow file-write* (subpath (param "WORK")))
    """
    return [
        sys.executable,
        "-I",
        "-S",
        "-c",
        LIMITS,
        "/usr/bin/sandbox-exec",
        "-D",
        f"WORK={work}",
        "-D",
        f"BIN={binary}",
        "-D",
        f"RUNTIME={work if node else Path(sys.base_prefix).resolve()}",
        "-D",
        f"DEPS={deps or work}",
        "-p",
        policy,
        str(binary),
    ]


def invoke(work, cmd, timeout, marker):
    with (
        tempfile.TemporaryFile() as output,
        subprocess.Popen(
            cmd,
            cwd=work,
            env={
                "HOME": str(work),
                "TMPDIR": str(work),
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            },
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as child,
    ):
        try:
            code = child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            return Result("timeout")
        output.seek(max(0, output.tell() - 2000))
        detail = (
            output.read(2000)
            .decode(errors="replace")
            .replace(str(work), "<work>")
            .replace(str(BASE), "<tools>")
        )
        ok = code == 0 and re.search(marker, detail)
        if not ok and not detail.strip():
            detail = f"Sandbox process exited with status {code} and no test report"
        return Result("passed" if ok else "failed", detail)


def run_tests(files, tests, timeout=15, *, suite="unittest"):
    from .workspace import SAFE

    if (
        not tests
        or not set(tests) <= files.keys()
        or any(not SAFE.fullmatch(n) for n in files)
    ):
        raise ValueError("Unsafe test paths")
    with tempfile.TemporaryDirectory(dir="/private/tmp") as directory:
        work = Path(directory).resolve()
        for name, source in files.items():
            dest = work / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(source.encode())
        if suite == "node":
            if not (MODULES / "typescript/bin/tsc").exists():
                raise RuntimeError("Run npm ci --ignore-scripts in AgentForge")
            (work / "package.json").write_text('{"type":"module"}')
            cmd = [
                *sandbox(work, True, MODULES),
                "--jitless",
                str(MODULES / "typescript/bin/tsc"),
                "--rewriteRelativeImportExtensions",
                "--noEmitOnError",
                "--strict",
                "--noUnusedParameters",
                "--skipLibCheck",
                "--lib",
                "es2022",
                "--target",
                "es2022",
                "--module",
                "nodenext",
                "--allowImportingTsExtensions",
                "--typeRoots",
                str(MODULES / "@types"),
                "--types",
                "node",
                *files,
            ]
            compiled = invoke(work, cmd, timeout, "")
            if compiled.status != "passed":
                return Result(
                    compiled.status, "TypeScript check failed\n" + compiled.detail
                )
            cmd = [
                *sandbox(work, True),
                "--jitless",
                "--test",
                "--test-isolation=none",
                "--test-reporter=tap",
                *(n[:-3] + ".js" for n in tests),
            ]
            return invoke(work, cmd, timeout, r"(?m)^# pass [1-9]\d*$")
        if suite == "pytest":
            if not (PYTEST / "pytest").is_dir():
                raise RuntimeError("Install requirements-test.lock into .pytest-deps")
            cmd = [
                *sandbox(work, deps=PYTEST),
                "-I",
                "-B",
                "-S",
                "-c",
                PYTEST_MAIN,
                str(PYTEST),
                *tests,
            ]
        elif suite == "unittest":
            cmd = [*sandbox(work), "-I", "-B", "-S", "-c", HARNESS, *tests]
        else:
            raise ValueError("Unsupported suite")
        return invoke(work, cmd, timeout, r"FORGE_TESTS_OK\n\Z")
