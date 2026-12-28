"""Use the stock read-only worker as a disposable OpenAI-compatible Aider endpoint."""

import argparse
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tool_probe import aider_visible, memory, policy, source_digest, stop


def worker_args(app, runtime, home):
    code = app / "Contents/Resources"
    python = runtime / "bin/python"
    hub = home / ".cache/huggingface/hub"
    scopes = {
        "CODE": code,
        "ENV": runtime,
        "PYTHON": python.resolve(),
        "HUB": hub,
        "WEIGHTS9": hub / "models--mlx-community--Qwen3.5-9B-4bit",
        "WEIGHTS7": hub / "models--mlx-community--Qwen2.5-Coder-7B-Instruct-4bit",
    }
    args = ["/usr/bin/sandbox-exec"]
    for name, path in scopes.items():
        args += ["-D", f"{name}={path}"]
    return args + [
        "-f",
        str(code / "pilot/worker.sb"),
        str(python),
        "-BIu",
        str(code / "pilot/worker.py"),
    ]


def handle(worker, request):
    messages = request.get("messages", [])
    if request.get("stream") or not messages:
        raise ValueError("Expected a bounded non-streaming user request")
    index = next(
        i for i in range(len(messages) - 1, -1, -1) if messages[i].get("role") == "user"
    )

    def content(item):
        value = item.get("content", "")
        if isinstance(value, str):
            return value
        if isinstance(value, list) and all(
            isinstance(part, dict)
            and part.get("type") == "text"
            and isinstance(part.get("text"), str)
            for part in value
        ):
            return "\n".join(part["text"] for part in value)
        raise ValueError("Only text is supported")

    earlier = [content(item) for item in messages[:index]]
    question = content(messages[index])
    worker.stdin.write(
        json.dumps(
            {
                "question": question,
                "document": "\n\n".join(earlier),
                "model": "oss-native",
                "verify": False,
            }
        )
        + "\n"
    )
    worker.stdin.flush()
    visible = []
    for line in worker.stdout:
        event = json.loads(line)
        if "error" in event:
            raise RuntimeError(event["error"])
        if "delta" in event:
            visible.append(event["delta"])
        if event.get("done"):
            return "".join(visible), "length" if event.get("limit") else "stop"
    raise RuntimeError("The local worker ended without a final result")


def handler(worker, key):
    class Endpoint(BaseHTTPRequestHandler):
        calls = 0
        final_replies = 0
        diagnostics = {}

        def setup(self):
            self.request.settimeout(5)
            super().setup()

        def log_message(self, *_args):
            pass

        def reply(self, code, data):
            body = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/v1/models" and self.authorized():
                self.reply(
                    200,
                    {
                        "object": "list",
                        "data": [{"id": "study-oss", "object": "model"}],
                    },
                )
            else:
                self.reply(404, {"error": "Unsupported path"})

        def authorized(self):
            return hmac.compare_digest(
                self.headers.get("Authorization", ""), f"Bearer {key}"
            )

        def do_POST(self):
            cls = type(self)
            if self.path != "/v1/chat/completions" or not self.authorized():
                self.reply(403, {"error": "Forbidden"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if cls.calls or not 0 < length <= 65536:
                    raise ValueError("One bounded request is allowed")
                request = json.loads(self.rfile.read(length))
                cls.diagnostics = {
                    "stream": bool(request.get("stream")),
                    "roles": [item.get("role") for item in request.get("messages", [])],
                }
                cls.calls += 1
                answer, reason = handle(worker, request)
            except (
                ValueError,
                KeyError,
                OSError,
                RuntimeError,
                TypeError,
                StopIteration,
            ) as exc:
                cls.diagnostics["error"] = type(exc).__name__
                if isinstance(exc, RuntimeError):
                    cls.diagnostics["worker_status"] = str(exc)
                self.reply(
                    400, {"error": "The synthetic comparison request did not complete"}
                )
                return
            cls.final_replies += int(bool(answer) and reason == "stop")
            self.reply(
                200,
                {
                    "id": "study-01",
                    "object": "chat.completion",
                    "created": 0,
                    "model": "study-oss",
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": answer},
                            "finish_reason": reason,
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "total_tokens": 0,
                    },
                },
            )

    return Endpoint


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("python", type=Path)
    cli.add_argument("fixture", type=Path)
    cli.add_argument("scratch", type=Path)
    options = cli.parse_args()
    os.umask(0o077)
    repo, scratch = options.fixture.resolve(), options.scratch.resolve()
    home = Path.home()
    runtime = home / "Library/Application Support/AgentForge/Runtime"
    app = home / "Applications/AgentForge.app"
    executable = options.python.absolute()
    scratch.mkdir()
    before = source_digest(repo)
    pressure, swap = memory()
    if pressure != 1:
        raise SystemExit("Memory guard before probe")
    started = monotonic()
    key = secrets.token_urlsafe(32)
    model = subprocess.Popen(
        worker_args(app, runtime, home),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        cwd=app / "Contents/Resources",
        env={
            "PATH": "/usr/bin:/bin",
            "HOME": str(home),
            "HF_HUB_CACHE": str(home / ".cache/huggingface/hub"),
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "LANG": "en_US.UTF-8",
        },
    )
    endpoint = handler(model, key)
    answer = ""
    status = "timeout"
    client = None
    server = HTTPServer(("127.0.0.1", 0), endpoint)
    port = server.server_address[1]

    # Serve a model metadata read before the one model request if the client uses it.
    def serve():
        while not endpoint.calls:
            server.handle_request()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        paths = [
            Path(p)
            for p in (
                "/System",
                "/usr",
                "/bin",
                "/dev",
                "/private/etc",
                "/private/var/db",
            )
        ]
        sandbox = policy(
            [
                *paths,
                executable.parent.parent,
                executable.resolve().parent.parent,
                repo,
                scratch,
            ],
            [scratch],
            executable.resolve(),
            port,
            listener=False,
        )
        prompt = "Read the two supplied files. Trace why cache hits can cross tenants, cite concrete file lines, and propose the smallest safe fix. Do not change files or run commands."
        cmd = [
            "/usr/bin/sandbox-exec",
            "-p",
            sandbox,
            str(executable),
            "-I",
            "-m",
            "aider",
            "--model",
            "openai/study-oss",
            "--chat-mode",
            "ask",
            "--no-analytics",
            "--no-check-update",
            "--no-show-release-notes",
            "--openai-api-base",
            f"http://127.0.0.1:{port}/v1",
            "--no-auto-commits",
            "--no-gitignore",
            "--no-stream",
            "--no-show-model-warnings",
            "--no-pretty",
            "--no-auto-lint",
            "--no-auto-test",
            "--read",
            "src/importer.py",
            "--read",
            "src/cache.py",
            "--input-history-file",
            str(scratch / "input"),
            "--chat-history-file",
            str(scratch / "log"),
            "--message",
            prompt,
        ]
        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": str(scratch),
            "TMPDIR": str(scratch),
            "OPENAI_API_BASE": f"http://127.0.0.1:{port}/v1",
            "OPENAI_BASE_URL": f"http://127.0.0.1:{port}/v1",
            "OPENAI_API_KEY": key,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null",
            "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        }
        client = subprocess.Popen(
            cmd,
            cwd=repo,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        while monotonic() - started < 120:
            try:
                output, _ = client.communicate(timeout=0.5)
                answer = aider_visible(output).replace(key, "[local key]")
                status = (
                    "complete"
                    if not client.returncode and endpoint.final_replies and answer
                    else "no final tool answer"
                )
                break
            except subprocess.TimeoutExpired:
                current, used = memory()
                if current != 1 or used - swap > 512:
                    status = "pressure"
                    break
    finally:
        if client is not None:
            stop(client)
        stop(model)
        server.server_close()
    print(
        json.dumps(
            {
                "status": status,
                "answer": answer if status == "complete" else "",
                "seconds": round(monotonic() - started, 3),
                "model_calls": endpoint.calls,
                "final_replies": endpoint.final_replies,
                "request_shape": endpoint.diagnostics,
                "client_exit": client.returncode if client else None,
                "unchanged": before == source_digest(repo),
                "swap_delta_mib": round(memory()[1] - swap, 2),
            }
        )
    )


if __name__ == "__main__":
    main()
