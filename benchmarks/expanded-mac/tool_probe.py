"""Read-only repository tool probe against one authenticated localhost model server."""

import argparse
import hashlib
import json
import os
import re
import resource
import secrets
import socket
import subprocess
import sys
import threading
from pathlib import Path
from time import monotonic, sleep
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "practical"))
from run_mac import memory


def policy(read_paths, write_paths, executable, port, *, listener):
    def entries(paths):
        return " ".join(f"(subpath {json.dumps(str(path))})" for path in paths)

    address = f'"localhost:{port}"'
    endpoint = (
        f"(allow network-bind network-inbound (local ip {address}))"
        if listener
        else f"(allow network-outbound (remote ip {address}))"
    )
    return "\n".join(
        [
            "(version 1)(allow default)(deny network*)(deny file-write*)(deny file-read-data)",
            f'(allow file-read-data (literal "/") {entries(read_paths)})',
            f"(allow file-write* {entries(write_paths)})" if write_paths else "",
            "(deny process-exec)",
            f'(allow process-exec (literal {json.dumps(str(executable))}) (literal "/usr/bin/git"))',
            endpoint,
        ]
    )


def source_digest(folder):
    return {
        str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file() and ".git" not in path.relative_to(folder).parts
    }


def stop(process):
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def read_events(pipe, answer, tools):
    for line in pipe:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        part = event.get("part", {})
        if event.get("type") == "text" and part.get("type") == "text":
            content = part.get("text")
            if isinstance(content, str):
                answer.append(content)
        if event.get("type") == "tool_use":
            tools.append(str(part.get("tool", "")))


def aider_visible(output):
    if "► **THINKING**" in output:
        _, marker, output = output.rpartition("► **ANSWER**")
        if not marker:
            return ""
    opening = re.search(r"<(think|thinking-content-[0-9a-f]+)>", output)
    while opening:
        end = output.find(f"</{opening[1]}>", opening.end())
        if end < 0:
            return output[: opening.start()].rstrip()
        output = output[: opening.start()] + output[end + len(opening[1]) + 3 :]
        opening = re.search(r"<(think|thinking-content-[0-9a-f]+)>", output)
    return output.strip()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("executable", type=Path)
    cli.add_argument("--client", choices=("opencode", "aider"), default="opencode")
    cli.add_argument("llama_server", type=Path)
    cli.add_argument("fixture", type=Path)
    cli.add_argument("scratch", type=Path)
    args = cli.parse_args()
    os.umask(0o077)
    executable = args.executable.absolute()
    server, repo, scratch = (
        path.resolve() for path in (args.llama_server, args.fixture, args.scratch)
    )
    scratch.mkdir()
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    before = source_digest(repo)
    token = secrets.token_urlsafe(32)
    local = f"http://127.0.0.1:{port}"
    key_file = scratch / "key"
    key_file.write_text(token + "\n")
    config = {
        "model": "local/study-oss",
        "providers": {
            "local": {
                "package": "@opencode/ai/providers/openai-compatible",
                "settings": {
                    "baseURL": local + "/v1",
                    "apiKey": "{env:STUDY_LOCAL_KEY}",
                },
                "models": {
                    "study-oss": {
                        "name": "Local study GPT-OSS",
                        "limit": {"context": 6144, "output": 1024},
                    }
                },
            },
        },
        "policies": [
            {"action": "provider.use", "resource": "*", "effect": "deny"},
            {"action": "provider.use", "resource": "local", "effect": "allow"},
        ],
        "permissions": [
            {"action": "*", "resource": "*", "effect": "deny"},
            *(
                {"action": name, "resource": "*", "effect": "allow"}
                for name in ("read", "list", "glob", "grep")
            ),
        ],
    }
    (scratch / "opencode.json").write_text(json.dumps(config))
    runtime = Path.home() / "Library/Application Support/AgentForge/Runtime"
    system = [
        Path(p)
        for p in ("/System", "/usr", "/bin", "/dev", "/private/etc", "/private/var/db")
    ]
    sb = "/usr/bin/sandbox-exec"
    server_policy = policy(
        [*system, server.parent, runtime, scratch], [], server, port, listener=True
    )
    client_policy = policy(
        [
            *system,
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
    server_args = [
        sb,
        "-p",
        server_policy,
        str(server),
        "-m",
        str(runtime / "gguf/oss-native.gguf"),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--api-key-file",
        str(key_file),
        "--alias",
        "study-oss",
        "--no-webui",
        "--no-warmup",
        "--fit",
        "off",
        "-np",
        "1",
        "-c",
        "6144",
        "-b",
        "128",
        "-ub",
        "128",
        "-ngl",
        "12",
        "-ncmoe",
        "99",
        "-fa",
        "on",
        "--temp",
        "0",
        "--chat-template-kwargs",
        '{"reasoning_effort":"low"}',
        "--reasoning-format",
        "auto",
    ]
    env = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(scratch),
        "TMPDIR": str(scratch),
        "XDG_CACHE_HOME": str(scratch / "cache"),
        "XDG_CONFIG_HOME": str(scratch / "config"),
        "XDG_DATA_HOME": str(scratch / "data"),
        "XDG_STATE_HOME": str(scratch / "state"),
        "OPENCODE_CONFIG": str(scratch / "opencode.json"),
        "OPENCODE_DISABLE_AUTOUPDATE": "true",
        "OPENCODE_DISABLE_MODELS_FETCH": "true",
        "STUDY_LOCAL_KEY": token,
        "OPENAI_API_BASE": local + "/v1",
        "OPENAI_API_KEY": token,
        "LITELLM_LOCAL_MODEL_COST_MAP": "True",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": "/dev/null",
    }
    pressure, swap = memory()
    if pressure != 1:
        raise SystemExit("Memory guard before launch")
    answer, tools = [], []
    status = "starting"
    started = monotonic()
    client = None
    started_client = None

    def pressure_ok():
        level, used = memory()
        return level == 1 and used - swap <= 512

    opener = build_opener(ProxyHandler({}), NoRedirect())
    worker = subprocess.Popen(
        server_args,
        cwd=scratch,
        env={"HOME": str(scratch), "PATH": "/usr/bin:/bin"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        while monotonic() - started < 120:
            if not pressure_ok() or worker.poll() is not None:
                status = "pressure" if not pressure_ok() else "runtime exit"
                break
            try:
                with opener.open(
                    Request(
                        local + "/health", headers={"Authorization": f"Bearer {token}"}
                    ),
                    timeout=0.5,
                ) as response:
                    if response.status == 200:
                        status = "ready"
                        break
            except (OSError, URLError):
                sleep(0.4)

        if status == "ready":
            listeners = subprocess.check_output(
                [
                    "/usr/sbin/lsof",
                    "-nP",
                    "-a",
                    "-p",
                    str(worker.pid),
                    "-iTCP",
                    "-sTCP:LISTEN",
                ],
                text=True,
            ).splitlines()[1:]
            if len(listeners) != 1 or not listeners[0].endswith(
                f"127.0.0.1:{port} (LISTEN)"
            ):
                raise RuntimeError(
                    "Study model server is not confined to one localhost listener"
                )
            started_client = monotonic()
            prompt = (
                "Read src/importer.py and src/cache.py in this synthetic repository. "
                "Explain why tenants with the same client ID can receive each other's cached normalization result. "
                "Cite file and line references and propose a minimal repair. Do not change files or run commands."
            )
            if args.client == "aider":
                client_command = [
                    "-I",
                    "-m",
                    "aider",
                    "--model",
                    "openai/study-oss",
                    "--chat-mode",
                    "ask",
                    "--no-analytics",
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
                    str(scratch / "inputs"),
                    "--chat-history-file",
                    str(scratch / "chat"),
                    "--message",
                    prompt,
                ]
            else:
                client_command = [
                    "run",
                    "--format",
                    "json",
                    "--model",
                    "local/study-oss",
                    prompt,
                ]
            client = subprocess.Popen(
                [sb, "-p", client_policy, str(executable), *client_command],
                cwd=repo,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )

            def collect():
                if args.client == "opencode":
                    read_events(client.stdout, answer, tools)
                else:
                    answer.extend(client.stdout)

            reader = threading.Thread(target=collect, daemon=True)
            reader.start()
            status = "timeout"
            while monotonic() - started_client < 120:
                if not pressure_ok():
                    status = "pressure"
                    break
                if client.poll() is not None:
                    reader.join(timeout=2)
                    status = (
                        "complete"
                        if client.returncode == 0 and answer
                        else "no visible client answer"
                    )
                    break
                sleep(0.4)
    finally:
        if client is not None:
            stop(client)
        stop(worker)
        key_file.unlink()
    visible = "".join(answer)
    if args.client == "aider":
        visible = aider_visible(visible)
    if status == "complete" and not visible.strip():
        status = "no visible client answer"
    print(
        json.dumps(
            {
                "status": status,
                "answer": visible.replace(token, "[local key]")
                if status == "complete"
                else "",
                "seconds": round(monotonic() - started, 3),
                "client_seconds": round(monotonic() - started_client, 3)
                if started_client
                else None,
                "file_tool_names": tools,
                "unchanged": before == source_digest(repo),
                "swap_delta_mib": round(memory()[1] - swap, 2),
                "peak_child_rss_gib": round(
                    resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**30, 3
                ),
            }
        )
    )


if __name__ == "__main__":
    main()
