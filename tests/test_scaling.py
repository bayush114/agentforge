"""No provider credentials, inference, network, or billable resources."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCALING = Path(__file__).resolve().parents[1] / "benchmarks/scaling"
sys.path.insert(0, str(SCALING))
from budget import budget, intent, plan
from packet import CASE_COUNT, MAX_INPUT_TOKENS, OUTPUT_TOKENS
from runpod import Runpod, body, run
from score import decode_patch, score
from transport import APIError
from trial import claude_preflight, claude_run, gpu_collect, main


class FakeRunpod:
    def __init__(self, mode="normal"):
        self.calls = []
        self.mode = mode
        self.pod = None

    def send(self, method, url, *, headers, payload=None, **kw):
        self.calls.append((method, url))
        if "catalog" in url:
            assert "product=POD" in url and "countryCodes=US" in url
            return {
                "gpus": [
                    {
                        "id": "NVIDIA L40S",
                        "secure": True,
                        "memory": 48,
                        "price": {"secure": 1.09},
                        "dataCenters": [{"id": "US-TEST", "availability": "HIGH"}],
                    }
                ]
            }
        if method == "POST":
            self.pod = {**payload, "id": "syntheticid", "locked": False, "cost": 1.09}
            if self.mode == "ambiguous":
                raise APIError("transport")
            if self.mode == "expensive":
                self.pod["cost"] = 2.0
            return self.pod
        if method == "DELETE":
            self.pod = None
            return None
        if "/pods?" in url:
            return {
                "pods": [self.pod] if self.pod else [],
                "pagination": {"nextCursor": None},
            }
        if self.pod is None:
            raise APIError("404")
        return self.pod


class Scaling(unittest.TestCase):
    def test_plan_is_bounded_and_offline(self):
        spec = plan()
        self.assertEqual(budget(spec)["planned_upper_usd"], "8.49896")
        self.assertEqual(len(intent(spec)), 64)
        spec["gpu"][1]["minutes"] += 60
        with self.assertRaises(ValueError):
            budget(spec)
        with (
            patch("trial.request", side_effect=AssertionError("network")),
            patch("builtins.print") as output,
        ):
            main(["plan"])
            self.assertFalse(json.loads(output.call_args.args[0])["side_effects"])

    def test_approval_required_before_credentials(self):
        with (
            patch(
                "trial.credential", side_effect=AssertionError("credential accessed")
            ),
            patch("sys.stderr"),
            self.assertRaises(SystemExit),
        ):
            main(
                [
                    "execute",
                    "--packet",
                    "xxx",
                    "--out",
                    "nowhere",
                    "--approved-plan",
                    "unapproved",
                ]
            )

    def test_pod_configuration_scopes_price_time_and_storage(self):
        spec = plan()
        gpu = spec["gpu"][0]
        config = body(
            spec, gpu, "af-scale-test", "synthetic-token", "2030-01-01T00:00:00Z"
        )
        self.assertIn("sha256:", config["image"])
        self.assertEqual(
            config["restarts"], {"policy": "NEVER", "terminateOnExit": True}
        )
        self.assertEqual(config["stopAt"], "2030-01-01T00:00:00Z")
        self.assertNotIn("mounts", config)
        self.assertEqual(config["ports"], ["8080/http"])
        self.assertIn("sha256sum -c", config["cmd"][0])
        self.assertIn("--api-key-file", config["cmd"][0])

    def test_cleanup_on_success_failure_and_lost_create_response(self):
        for mode in ("normal", "failed-collection", "ambiguous", "expensive"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as directory:
                fake = FakeRunpod(mode)
                provider = Runpod("synthetic", send=fake.send)
                out = Path(directory)
                spec = plan()

                def collect(*args, mode=mode):
                    if mode == "failed-collection":
                        raise RuntimeError("collection failure")

                if mode == "normal":
                    run(provider, spec, spec["gpu"][0], out, collect)
                else:
                    with self.assertRaises(RuntimeError):
                        run(provider, spec, spec["gpu"][0], out, collect)
                self.assertIsNone(fake.pod)
                self.assertEqual(sum(m == "POST" for m, _ in fake.calls), 1)
                self.assertEqual(sum(m == "DELETE" for m, _ in fake.calls), 1)
                journal = json.loads((out / "gpu48.journal.json").read_text())
                self.assertEqual(journal["state"], "terminated")
                self.assertNotIn("TRIAL_API_KEY", json.dumps(journal))

    def test_reject_overpriced_catalog_before_create(self):
        fake = FakeRunpod()
        spec = plan()
        spec["gpu"][0]["max_hour"] = "0.01"
        with (
            tempfile.TemporaryDirectory() as directory,
            self.assertRaises(RuntimeError),
        ):
            run(
                Runpod("synthetic", send=fake.send),
                spec,
                spec["gpu"][0],
                Path(directory),
                lambda *_: None,
            )
        self.assertFalse(any(method == "POST" for method, _ in fake.calls))

    def test_claude_only_persists_visible_output_and_money(self):
        model = plan()["claude"][0]
        cases = [{"id": str(i), "question": "synthetic"} for i in range(CASE_COUNT)]

        def send(method, url, *, headers, payload, **kw):
            if url.endswith("/count_tokens"):
                return {"input_tokens": MAX_INPUT_TOKENS - 150}
            self.assertEqual(payload["max_tokens"], OUTPUT_TOKENS)
            self.assertNotIn("tools", payload)
            return {
                "model": model["model"],
                "usage": {"input_tokens": 123, "output_tokens": 77},
                "stop_reason": "end_turn",
                "content": [
                    {"type": "thinking", "thinking": "omit"},
                    {"type": "text", "text": "visible"},
                ],
            }

        headers, packets = claude_preflight([model], cases, "synthetic", send=send)
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            claude_run(model, packets[model["id"]], headers, out, send=send)
            raw = (out / "sonnet.jsonl").read_text()
            self.assertNotIn("omit", raw)
            rows = list(map(json.loads, raw.splitlines()))
            self.assertEqual(len(rows), CASE_COUNT)
            self.assertEqual(
                (rows[0]["answer"], rows[0]["estimated_usd"]), ("visible", "0.001016")
            )

    def test_gpu_collection_requires_auth_and_filters_thoughts(self):
        import time

        gpu = plan()["gpu"][0]

        def send(method, url, **kwargs):
            if url.endswith("/health"):
                return {"status": "ok"}
            if url.endswith("/models"):
                if not kwargs.get("headers"):
                    raise APIError("401")
                return {"data": [{"id": gpu["model"]}]}
            self.assertEqual(kwargs["payload"]["max_tokens"], OUTPUT_TOKENS)
            return {
                "model": gpu["model"],
                "choices": [
                    {
                        "message": {"content": "answer", "reasoning_content": "omit"},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"completion_tokens": 22},
            }

        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            gpu_collect(send, [{"id": "sample", "question": "synthetic"}], out)(
                "https://synthetic",
                "key",
                gpu,
                time.monotonic() + 130,
                time.monotonic(),
            )
            raw = (out / "gpu48.jsonl").read_text()
            self.assertNotIn("omit", raw)
            self.assertEqual(json.loads(raw)["answer"], "answer")

    def test_no_hidden_or_unlisted_file_patch(self):
        originals = {"a.py": "x=1\n"}
        self.assertEqual(
            decode_patch('{"files":{"a.py":"x=2\\n"},"answer":"yes"}', originals),
            {"a.py": "x=2\n"},
        )
        with self.assertRaises(ValueError):
            decode_patch(
                '{"files":{"heldout_test.py":"pass\\n"},"answer":"yes"}', originals
            )
        with self.assertRaises(ValueError):
            decode_patch('{"files":{"../a.py":"pass\\n"},"answer":"yes"}', originals)

    def test_missing_and_broken_replies_count_as_failures(self):
        mapping = {
            "A": {
                "run": "x",
                "id": "one",
                "stop": "missing",
                "visible": False,
                "coding": None,
                "seconds": None,
            },
            "B": {
                "run": "x",
                "id": "two",
                "stop": "complete",
                "visible": True,
                "coding": "passed",
                "seconds": 3,
            },
        }
        marks = {
            tag: {"semantic": [True, True], "evidence": True, "material_error": False}
            for tag in mapping
        }
        result = score(mapping, marks)["x"]
        self.assertEqual(
            (
                result["n"],
                result["semantic_items"],
                result["coding_passed"],
                result["evidence_cases"],
            ),
            (2, 2, 1, 1),
        )
