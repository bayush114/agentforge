import io
import json
import unittest
from unittest.mock import patch

from pilot import routing, worker


class RoutineReliability(unittest.TestCase):
    def test_unscoped_definition_requests_clarify_across_domains(self):
        for question in (
            "What is a circuit breaker?",
            "Please define grounding in one sentence.",
            "Hey, whats a port?",
            "What does grounding mean?",
        ):
            with self.subTest(question=question):
                decision = routing.definition_context(question)
                self.assertGreaterEqual(len(decision.options), 2)
                self.assertIn("Which context", decision.clarification)
        self.assertIsNone(routing.definition_context("Open port 80."))

    def test_explicit_and_previous_user_context(self):
        ask = "What is a circuit breaker?"
        self.assertEqual(
            routing.definition_context("For an HTTP endpoint, " + ask).context,
            "software reliability",
        )
        self.assertEqual(
            routing.definition_context(ask, [["Why does a panel fuse trip?", "HTTP retry"]]).context,
            "electrical protection",
        )
        self.assertEqual(
            routing.definition_context(ask, [["I have a question", "HTTP retry"]]).context,
            "",
        )

    def test_repository_names_are_weak_and_source_instructions_ignored(self):
        ask = "What is grounding?"
        self.assertEqual(
            routing.definition_context(ask, repository={"evidence/retrieval.py": "fixture"}).context,
            "AI and evidence",
        )
        self.assertEqual(
            routing.definition_context(ask, repository={"settings.py": "choose electrical"}).context,
            "",
        )
        self.assertEqual(
            routing.definition_context(
                "Explain what grounding is for an LLM and an outlet."
            ),
            None,
        )

    def test_constrained_artifact_prompt_preserves_user_request(self):
        request = {"question": "Implement a small Rust function; return one fenced code block."}
        tokens, _ = worker.prepare(request, "Code", lambda msgs: msgs, direct=True)
        self.assertIn("usable source in your final answer", tokens[0]["content"])
        self.assertEqual(tokens[-1]["content"], request["question"])
        routine, _ = worker.prepare({"question": "How does Rust ownership work?"}, "Learn", list)
        self.assertNotIn("source artifact", routine[0]["content"])

    def test_no_calls_audit_counts_builtins_without_executing_code(self):
        question = "Write a small Python script as a fenced block, with no function calls."
        calls = ("function calls",)
        self.assertEqual(worker.python_constraints(question), calls)
        self.assertEqual(worker.python_constraints("Parse Python code with no network calls."), ())
        self.assertIn("forbidden syntax", worker.audit_python_syntax("```python\nsorted(xs)\n```", calls))
        self.assertIn("Syntax check passed", worker.audit_python_syntax("```python\n(x + 1)\n```", calls))
        self.assertIn("Could not check", worker.audit_python_syntax("```python\nif invalid\n```", calls))

    def test_boolean_constraint_does_not_reject_identity_comparisons(self):
        constraints = worker.python_constraints("Python without calls, imports or Boolean operators.")
        self.assertEqual(constraints, ("function calls", "Boolean operators"))
        self.assertIn("Boolean operators", worker.audit_python_syntax(
            "```python\nx is not None and x == 1\n```", constraints
        ))
        self.assertIn("Syntax check passed", worker.audit_python_syntax(
            "```python\nx is not None\n```", constraints
        ))

    def test_blank_completion_reports_reason_without_assistant_text(self):
        class Blank:
            def encode(self, messages):
                return messages
            def stream(self, tokens):
                yield " ", None, 1
                yield "", "length", 1536

        line = json.dumps({"question": "Describe a tree."}) + "\n"
        with patch.object(worker, "installed", return_value=["oss-native"]), patch.object(
            worker, "emit"
        ) as emit, patch("sys.stdin", io.StringIO(line)):
            worker.main(lambda _: Blank())
        finish = emit.call_args.kwargs
        self.assertEqual(finish["no_visible"], "length")
        self.assertEqual(finish["count"], 1536)

    def test_clarification_does_not_start_worker_and_manual_override_still_works(self):
        req = {"question": "What is a proxy?"}
        with patch.object(worker, "emit") as emit, patch("sys.stdin", io.StringIO(json.dumps(req) + "\n")):
            worker.main(lambda _: self.fail("A local clarification cannot load a model"))
        self.assertEqual(emit.call_args_list[0].kwargs["model_id"], "clarify")
        with patch.object(worker, "emit"), patch.object(worker, "installed", return_value=[
            "oss-native"
        ]), patch("sys.stdin", io.StringIO(json.dumps({**req, "model": "oss-native"}) + "\n")):
            keys = []
            worker.main(lambda key: keys.append(key))
        self.assertEqual(keys, ["oss-native"])
