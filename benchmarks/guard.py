import json
import os
import re
import subprocess as sp
import sys
import time
from pathlib import Path


def state():
    out = sp.check_output(
        [
            "/usr/sbin/sysctl",
            "-n",
            "kern.memorystatus_vm_pressure_level",
            "vm.swapusage",
        ],
        text=True,
    )
    return int(out.splitlines()[0]), float(re.search(r"used = ([\d.]+)M", out)[1])


def launch(name, cmd):
    os.umask(0o077)
    start, swap = state()
    if start != 1:
        raise SystemExit("Pressure guard before load")
    t = time.monotonic()
    peak = 0
    delta = 0
    with open(name + ".jsonl", "x") as results, open(name + ".err", "x") as errors:
        proc = sp.Popen(
            [
                "/usr/bin/sandbox-exec",
                "-p",
                "(version 1)(allow default)(deny network*)",
                sys.executable,
                "-BI",
                "benchmarks/intelligence.py",
                *cmd,
            ],
            stdout=results,
            stderr=errors,
            env={
                "HOME": os.environ["HOME"],
                "PATH": "/usr/bin:/bin",
                "FORGE_NATIVE": os.environ.get(
                    "FORGE_NATIVE", str(Path(sys.prefix) / "gguf")
                ),
                "HF_HUB_OFFLINE": "1",
                "TOKENIZERS_PARALLELISM": "false",
            },
        )
        reason = "finished"
        try:
            while proc.poll() is None:
                pressure, used = state()
                delta = max(delta, used - swap)
                output = sp.run(
                    ["/bin/ps", "-p", str(proc.pid), "-o", "rss="],
                    capture_output=True,
                    check=False,
                    text=True,
                )
                peak = max(peak, int(output.stdout.strip() or "0"))
                if pressure != 1 or delta > 512 or time.monotonic() - t > 2400:
                    reason = (
                        "pressure"
                        if pressure != 1
                        else "swap"
                        if delta > 512
                        else "deadline"
                    )
                    proc.kill()
                    break
                time.sleep(0.45)
        finally:
            if proc.poll() is None:
                proc.kill()
            code = proc.wait()
            if code and reason == "finished":
                reason = "worker exit"
            stats = {
                "reason": reason,
                "exit": code,
                "peak_rss_gib": round(peak / 2**20, 3),
                "swap_growth_mib": round(delta, 2),
                "seconds": round(time.monotonic() - t, 2),
            }
            print(name, stats, flush=True)
            Path(name + ".stats").write_text(json.dumps(stats))
            if code:
                raise SystemExit(1)


if __name__ == "__main__":
    launch(sys.argv[1], sys.argv[2:])
