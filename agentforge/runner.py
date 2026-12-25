"""Run selected unittest files in a fresh, restricted macOS process."""

import os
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


def sandbox(work):
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").exists():
        raise RuntimeError(
            "Tests require macOS sandbox-exec. No unrestricted fallback."
        )
    # Use parameters for paths, never interpolate model or repository strings into policy.
    policy = """(version 1)
    (deny default)
    (allow process-exec (literal (param "PYTHON")))
    (allow sysctl-read file-read-metadata)
    (allow file-read* file-map-executable
      (literal "/") (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share")
      (subpath "/private/var/db/dyld") (literal "/dev/null") (literal "/dev/urandom")
      (subpath (param "RUNTIME")) (subpath (param "WORK")))
    (allow file-write* (subpath (param "WORK")))
    """
    python = Path(sys.executable).resolve()
    framework = Path(sys.base_prefix) / "Resources/Python.app/Contents/MacOS/Python"
    if framework.is_file():
        python = framework.resolve()
    return [
        "/usr/bin/sandbox-exec",
        "-D",
        f"WORK={work}",
        "-D",
        f"PYTHON={python}",
        "-D",
        f"RUNTIME={Path(sys.base_prefix).resolve()}",
        "-p",
        policy,
        str(python),
    ]


def run_tests(files, tests, timeout=15):
    with (
        tempfile.TemporaryDirectory(dir="/private/tmp") as directory,
        tempfile.TemporaryFile() as output,
    ):
        work = Path(directory).resolve()
        for name, source in files.items():
            dest = work / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(source.encode())
        cmd = [*sandbox(work), "-I", "-B", "-S", "-c", HARNESS, *tests]
        with subprocess.Popen(
            cmd,
            cwd=work,
            env={"HOME": directory, "TMPDIR": directory},
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        ) as child:
            try:
                code = child.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
                return Result("timeout")
        output.seek(max(0, output.tell() - 2000))
        detail = output.read(2000).decode(errors="replace").replace(directory, "<work>")
        ok = code == 0 and detail.endswith("FORGE_TESTS_OK\n")
        return Result("passed" if ok else "failed", detail)
