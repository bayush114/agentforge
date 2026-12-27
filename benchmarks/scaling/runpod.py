"""One Runpod at a time, with a provider deadline and verified cleanup."""

import json
import os
import re
import secrets
import shlex
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlencode

from transport import APIError, request

API = "https://api.runpod.io/v2"
PORT = 8080
CLEANUP_MARGIN = 150
POD_ID = re.compile(r"[a-z0-9_]{1,40}")


def utc_deadline(minutes):
    return (
        (datetime.now(UTC) + timedelta(minutes=minutes))
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def bootstrap(gpu):
    first = shlex.quote(gpu["artifacts"][0]["name"])
    label = shlex.quote(gpu["model"])
    # Wall clock also covers downloading. The provider's stopAt covers setup before entrypoint.
    seconds = gpu["minutes"] * 60 - CLEANUP_MARGIN
    downloads = []
    for file in gpu["artifacts"]:
        name = shlex.quote(file["name"])
        url = shlex.quote(file["url"])
        digest = shlex.quote(file["digest"])
        downloads.extend(
            (
                f"curl -q -fLsS --proto '=https' --proto-redir '=https' --max-time {seconds} --retry 0 --output {name} {url}",
                f'test "$(wc -c < {name})" -eq {file["bytes"]}',
                f"printf '%s %s\\n' {digest} {name} | sha256sum -c -",
            )
        )
    checks = "\n".join(downloads)
    return f"""set -eu
umask 077
work=$(mktemp -d)
cd "$work"
printf '%s\\n' "$TRIAL_API_KEY" > api.key
unset TRIAL_API_KEY
{checks}
exec /app/llama-server --model {first} --alias {label} --host 0.0.0.0 --port {PORT} \\
  --api-key-file api.key --no-webui --jinja --ctx-size 6144 --parallel 1 \\
  --n-gpu-layers 999 --fit off --reasoning-effort low --reasoning-format deepseek
"""


def body(spec, gpu, name, key, stop_at):
    seconds = gpu["minutes"] * 60 - CLEANUP_MARGIN
    return {
        "name": name,
        "cloud": "SECURE",
        "gpu": {"id": gpu["type"], "count": 1, "minCudaVersion": "12.8"},
        "image": spec["image"],
        "disk": gpu["disk_gb"],
        "ports": [f"{PORT}/http"],
        "startSsh": False,
        "startJupyter": False,
        "entrypoint": [
            "/usr/bin/timeout",
            "--kill-after=10",
            str(seconds),
            "/bin/bash",
            "-c",
        ],
        "cmd": [bootstrap(gpu)],
        "env": {"TRIAL_API_KEY": key},
        "stopAt": stop_at,
        "restarts": {"policy": "NEVER", "terminateOnExit": True},
    }


def atomic_json(path, value):
    tmp = path.with_suffix(".tmp")
    with tmp.open("x") as file:
        json.dump(value, file, indent=2)
        file.write("\n")
        file.flush()
        os.fsync(file.fileno())
    tmp.replace(path)


class Runpod:
    def __init__(self, key, send=request):
        self.headers = (f"Authorization: Bearer {key}",)
        self.send = send

    def api(self, method, path, payload=None):
        return self.send(method, API + path, headers=self.headers, payload=payload)

    def quote(self, gpu):
        data = self.api(
            "GET",
            "/catalog/gpus?include=AVAILABILITY&product=POD&cloud=SECURE&countryCodes=US&"
            + urlencode({"minCudaVersion": "12.8"}),
        )
        matching = [row for row in data["gpus"] if row["id"] == gpu["type"]]
        if len(matching) != 1:
            raise RuntimeError("GPU unavailable in catalog")
        row = matching[0]
        price = Decimal(str(row["price"]["secure"]))
        if (
            not row["secure"]
            or row["memory"] < gpu["vram_gb"]
            or not 0 < price <= Decimal(gpu["max_hour"])
        ):
            raise RuntimeError("Quote failed the resource or rate limit")
        sites = [
            site["id"]
            for site in row["dataCenters"]
            if site["availability"] in {"HIGH", "MEDIUM", "LOW"}
        ]
        if not sites:
            raise RuntimeError("No eligible US data center reported availability")
        return price, sites

    def recover(self, name):
        ids = []
        cursor = None
        for _ in range(10):
            query = {"limit": 100}
            if cursor:
                query["cursor"] = cursor
            data = self.api("GET", "/pods?" + urlencode(query))
            ids.extend(row["id"] for row in data["pods"] if row["name"] == name)
            cursor = data["pagination"].get("nextCursor")
            if not cursor:
                return ids
        raise RuntimeError("Could not exhaust pod list")

    def delete_and_verify(self, pod_id):
        if not POD_ID.fullmatch(pod_id):
            raise ValueError("Unexpected pod ID")
        path = "/pods/" + pod_id
        for _ in range(6):
            try:
                self.api("DELETE", path)
            except APIError as e:
                if e.status == "404":
                    return
            try:
                state = self.api("GET", path)
                if state["status"] == "TERMINATED":
                    return
            except APIError as e:
                if e.status == "404":
                    return
            time.sleep(2)
        raise RuntimeError(
            "Termination unconfirmed. Use the recovery journal and check the dashboard."
        )

    def clean(self, path):
        journal = json.loads(path.read_text())
        name = journal["name"]
        if not re.fullmatch(r"af-scale-[0-9a-f]{24}", name):
            raise ValueError("Invalid trial resource name")
        known = journal.get("pod_id")
        if known is None:
            ids = self.recover(name)
            if len(ids) != 1:
                raise RuntimeError(
                    "Create outcome unconfirmed. Check the dashboard for " + name
                )
            known = ids[0]
        else:
            if not POD_ID.fullmatch(known):
                raise ValueError("Unexpected pod ID")
            try:
                state = self.api("GET", "/pods/" + known)
            except APIError as e:
                if e.status != "404":
                    raise
                state = None
            if state is not None and state["name"] != name:
                raise ValueError("Recovery ID and name disagree")
        self.delete_and_verify(known)
        atomic_json(path, journal | {"pod_id": known, "state": "terminated"})


def run(provider, spec, gpu, out, collect, *, reserve=None):
    """Never retry creation. An ambiguous POST leaves a name for recovery."""
    quote, sites = provider.quote(gpu)
    if reserve:
        reserve(gpu["id"])
    name = "af-scale-" + secrets.token_hex(12)
    key = secrets.token_urlsafe(48)
    created = time.monotonic()
    end = created + gpu["minutes"] * 60 - CLEANUP_MARGIN
    stop_at = utc_deadline(gpu["minutes"])
    journal = out / (gpu["id"] + ".journal.json")
    entry = {
        "name": name,
        "stopAt": stop_at,
        "gpu": gpu["type"],
        "quote_hour_usd": str(quote),
        "state": "create_submitted",
    }
    atomic_json(journal, entry)
    applied_rate = quote
    try:
        pod = provider.api(
            "POST",
            "/pods",
            body(spec, gpu, name, key, stop_at) | {"dataCenterIds": sites},
        )
        pod_id = pod["id"]
        applied_rate = Decimal(str(pod["cost"]))
        atomic_json(
            journal,
            entry
            | {
                "pod_id": pod_id,
                "state": "provisioned",
                "applied_hour_usd": str(applied_rate),
            },
        )
        if (
            pod["name"] != name
            or not POD_ID.fullmatch(pod_id)
            or pod["gpu"]["id"] != gpu["type"]
            or pod["gpu"]["count"] != 1
            or pod["cloud"] != "SECURE"
            or pod["locked"]
            or not 0 < Decimal(str(pod["cost"])) <= Decimal(gpu["max_hour"])
            or datetime.fromisoformat(pod["stopAt"]) != datetime.fromisoformat(stop_at)
            or pod["restarts"]["policy"] != "NEVER"
            or not pod["restarts"]["terminateOnExit"]
        ):
            raise RuntimeError(
                "Provider did not honor trial admission or cleanup policy"
            )
        target = f"https://{pod_id}-{PORT}.proxy.runpod.net"
        collect(target, key, gpu, end, created)
    finally:
        # The provider deadline and container exit policy cover a controller interruption.
        clean_started = time.monotonic()
        provider.clean(journal)
        actual = time.monotonic() - created
        record = json.loads(journal.read_text())
        atomic_json(
            journal,
            record
            | {
                "elapsed_controller_seconds": round(actual, 3),
                "cleanup_seconds": round(time.monotonic() - clean_started, 3),
                "estimated_compute_usd": str(
                    (Decimal(str(actual)) * applied_rate / 3600).quantize(
                        Decimal(".0001")
                    )
                ),
            },
        )
