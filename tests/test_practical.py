"""Exercise the structured worker path with synthetic inputs and no model."""

import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from pilot import worker
from pilot.grounding import citation_note, witness
from pilot.structured import contract, normalize

SCHEMA = 'Result schema: [{"value":"integer"},{"safe":"boolean"}]'


class Practical(unittest.TestCase):
    def test_exact_repair_and_preserve_evidence(self):
        spec = contract(SCHEMA)
        for source in (
            'Result: {"safe":false,"value":7}\n\nEvidence follows.',
            '```json\n{"value":7, "safe":false}\n```\n\nEvidence follows.',
            "Result: `[7,false]`\n\nEvidence follows.",
        ):
            with self.subTest(source=source):
                answer, status = normalize(source, spec)
                self.assertEqual(status, "normalized")
                self.assertEqual(answer, "Result: [7, false]\n\nEvidence follows.")
        answer = "Result: [7, false]\nEvidence follows."
        self.assertEqual(normalize(answer, spec), (answer, "valid"))

    def test_do_not_coerce_guess_or_extract_later_json(self):
        spec = contract(SCHEMA)
        for source in (
            'Result: {"value":7,"safety":false}',
            'Result: {"value":7,"safe":false,"extra":0}',
            'Result: {"value":7,"safe":false,"safe":true}',
            "Result: [true, false]",
            'Result: ["7", false]',
            "Result: [7, 0]",
            "Result: [7, false, 4]",
            "I think 9.\nResult: [7, false]",
            "Result: [7, false] and more",
        ):
            self.assertEqual(normalize(source, spec), (source, "invalid"))

    def test_contract_scope_and_numbers(self):
        self.assertIsNone(contract(f"```markdown\n{SCHEMA}\n```"))
        self.assertIsNone(contract(f"{SCHEMA}\n{SCHEMA}"))
        self.assertIsNone(contract('Result schema: [{"x":"integer"},{"x":"boolean"}]'))
        spec = contract('Result schema: {"value":"number"}')
        for text in ("NaN", "Infinity", "1e9999", "true"):
            value = 'Result: {"value":' + text + "}"
            self.assertEqual(normalize(value, spec), (value, "invalid"))

    def test_verifier_needs_one_explicit_safe_example(self):
        req = {
            "question": "Review this SQL.\nVerify example:\n```sql\nSELECT 7*11\n```"
        }
        self.assertEqual(witness(req).value, [[77]])
        for override in (
            {"document": "doc"},
            {"history": [["a", "b"]]},
            {"verify": False},
            {"question": req["question"] + "\n" + req["question"]},
            {"question": "```text\n" + req["question"] + "\n```"},
            {"question": req["question"].replace("7*11", "load_extension('x')")},
        ):
            self.assertIsNone(witness(req | override))

    def test_normalize_keyed_members_without_touching_valid_nested_values(self):
        spec = contract(SCHEMA)
        answer, status = normalize('Result: [{"safe":false},{"value":7}]', spec)
        self.assertEqual((answer, status), ("Result: [7, false]", "normalized"))
        nested = contract('Result schema: [{"payload":"object"}]')
        expected = 'Result: [{"different":2}]'
        self.assertEqual(normalize(expected, nested), (expected, "valid"))
        duplicate = 'Result: [{"value":7},{"value":2}]'
        self.assertEqual(normalize(duplicate, spec), (duplicate, "invalid"))

    def test_citation_bounds_keep_visible_text_unchanged(self):
        self.assertEqual(citation_note("Evidence [L1–L2].", {1, 2, 4}), "")
        self.assertIn("outside", citation_note("Evidence [L2-L4].", {1, 2, 4}))
        self.assertIn("outside", citation_note("Evidence [L999999].", {1, 2, 4}))
        lines = set()
        worker.prepare(
            {"question": "Read", "document": "one\n\nthree"},
            "Document",
            lambda messages: messages,
            source_lines=lines,
        )
        self.assertEqual(lines, {1, 3})

    def test_worker_repairs_visible_json_with_single_generation(self):
        prompts = []

        class Fake:
            def __init__(self, key):
                pass

            def encode(self, messages):
                prompts.append(messages)
                return [1]

            def stream(self, _):
                yield 'Result: {"safe":false,', None, 1
                yield '"value":77}\nDerived from the example.', "stop", 2

        output = io.StringIO()
        req = {
            "question": "Review this SQL example.\nVerify example:\n```sql\nSELECT 7*11\n```\n"
            + SCHEMA
        }
        with (
            patch.object(worker, "installed", return_value=["oss-native"]),
            patch.object(sys, "stdin", io.StringIO(json.dumps(req) + "\n")),
            redirect_stdout(output),
        ):
            worker.main(Fake)
        route, ready, verification, reply, done = map(
            json.loads, output.getvalue().splitlines()
        )
        self.assertIn("GPT-OSS", route["model"])
        self.assertIn("Checking requested JSON", ready["note"])
        self.assertIn("Result: [[77]]", verification["verification"])
        self.assertEqual(prompts[0][-1]["content"], req["question"])
        self.assertEqual(len(prompts), 1)
        self.assertEqual(
            reply["delta"], "Result: [77, false]\nDerived from the example."
        )
        self.assertEqual(done["format"], "normalized")
