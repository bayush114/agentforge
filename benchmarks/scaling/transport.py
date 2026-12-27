"""Narrow HTTPS transport using the OS curl trust store and no redirects or proxies."""

import json
import subprocess
import tempfile
from pathlib import Path


class APIError(RuntimeError):
    def __init__(self, status):
        super().__init__(f"HTTPS request returned {status}")
        self.status = status


def request(method, url, *, headers=(), payload=None, timeout=20):
    # Credentials are supplied through stdin, never process arguments or logs.
    if not url.startswith("https://") or any("\n" in h or "\r" in h for h in headers):
        raise ValueError("Invalid HTTPS request")
    with tempfile.TemporaryDirectory() as tmp:
        args = [
            "/usr/bin/curl",
            "-q",
            "--silent",
            "--show-error",
            "--proto",
            "=https",
            "--noproxy",
            "*",
            "--max-time",
            str(max(1, min(120, int(timeout)))),
            "--max-filesize",
            "1048576",
            "--request",
            method,
            "--header",
            "@-",
            "--write-out",
            "\n%{http_code}",
            url,
        ]
        if payload is not None:
            body = Path(tmp) / "request"
            body.write_text(json.dumps(payload))
            args += ["--data-binary", "@" + str(body)]
        proc = subprocess.run(
            args,
            input="\n".join(("Content-Type: application/json", *headers)) + "\n",
            text=True,
            capture_output=True,
            check=False,
        )
    if proc.returncode:
        raise APIError("transport")
    body, _, status = proc.stdout.rpartition("\n")
    if status not in {"200", "201", "202", "204"}:
        raise APIError(status)
    return json.loads(body) if body.strip() else None
