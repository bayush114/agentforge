import io
import json
import unittest
from unittest.mock import patch

from pilot import python_artifact as artifact, routing, worker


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
        rules = artifact.request_constraints(question)
        self.assertEqual(rules.banned, ("function calls",))
        self.assertIsNone(artifact.request_constraints("Parse Python code with no network calls."))
        self.assertIsNone(artifact.request_constraints("Write Python.\n```text\nNo calls.\n```"))
        self.assertEqual(artifact.violations("```python\nsorted(xs)\n```", rules), ("forbidden function calls",))
        self.assertEqual(artifact.violations("```python\n(x + 1)\n```", rules), ())
        self.assertEqual(artifact.violations("```python\nreturn 1\n```", rules), ("valid Python syntax",))

    def test_boolean_constraint_does_not_reject_identity_comparisons(self):
        rules = artifact.request_constraints("Python without calls, imports or Boolean operators.")
        self.assertEqual(rules.banned, ("function calls", "imports", "Boolean operators"))
        self.assertEqual(artifact.violations(
            "```python\nx is not None and x == 1\n```", rules
        ), ("forbidden Boolean operators",))
        self.assertEqual(artifact.violations("```python\nx is not None\n```", rules), ())

    def test_other_explicit_restrictions_and_final_expression(self):
        rules = artifact.request_constraints(
            "Return Python with the final expression. No imports or comprehensions. Do not reassign item."
        )
        self.assertEqual(artifact.violations(
            "```python\nimport math\nitem = [n for n in (1, 2)]\n```", rules
        ), ("forbidden imports", "forbidden comprehensions",
             "changes to protected input bindings", "missing final expression"))

    def test_statement_subset_rejects_loop_control_but_allows_final_expression(self):
        rules = artifact.request_constraints(
            "Provide a fenced Python block. Use assignments, for, comparisons and if only. The final expression is the result."
        )
        bad = "```python\nfor x in values:\n    if x == 0:\n        continue\n0\n```"
        good = "```python\nn = 0\nfor x in values:\n    if x > 0:\n        n += 1\nn\n```"
        self.assertEqual(artifact.violations(bad, rules),
                         ("statements outside the requested subset: Continue",))
        self.assertEqual(artifact.violations(good, rules), ())

    def run_restricted(self, answers):
        class Model:
            def __init__(self):
                self.limits = []
                self.prompts = []
                self.responses = iter(answers)
            def encode(self, messages):
                self.prompts.append(messages)
                return messages
            def stream(self, tokens, max_tokens=1536):
                self.limits.append(max_tokens)
                yield next(self.responses), None, 20
                yield "", "stop", 20

        model = Model()
        request = {"question": "Write a fenced Python block that sums scores. No function calls."}
        line = json.dumps(request) + "\n"
        with patch.object(worker, "installed", return_value=["oss-native"]), patch.object(
            worker, "emit"
        ) as emit, patch("sys.stdin", io.StringIO(line)):
            worker.main(lambda _: model)
        events = [call.kwargs for call in emit.call_args_list]
        return model, events

    def test_first_valid_reply_needs_no_repair(self):
        draft = "```python\n42\n```"
        model, events = self.run_restricted([draft])
        self.assertEqual(model.limits, [640])
        self.assertEqual([e["delta"] for e in events if "delta" in e], [draft])

    def test_repair_hides_invalid_draft_and_shares_sample_budget(self):
        invalid = "```python\nsum(scores)\n```"
        accepted = "```python\ncount = 0\nfor score in scores:\n    count += score\ncount\n```"
        model, events = self.run_restricted([invalid, accepted])
        self.assertEqual(model.limits, [640, 1516])
        self.assertEqual([e["delta"] for e in events if "delta" in e], [accepted])
        self.assertEqual([e["constraint_issues"] for e in events if "repairing" in e],
                         [["forbidden function calls"]])
        self.assertIn("earlier attempt failed", model.prompts[1][-1]["content"])
        self.assertNotIn(invalid, str(model.prompts))
        self.assertEqual(events[-1]["count"], 40)

    def test_repair_can_decline_an_unfittable_request(self):
        class Model:
            def stream(self, tokens, max_tokens=1536):
                yield "```python\nsum(scores)\n```", "stop", 12

        rules = artifact.Restrictions(banned=("function calls",))
        with patch.object(worker, "emit") as emit:
            answer, count, issues = worker.checked_python(Model(), [], rules, lambda _: None, False)
        self.assertEqual((answer, count, issues), ("", 12, ("forbidden function calls",)))
        emit.assert_not_called()

    def test_failed_repair_is_an_explicit_failure_without_visible_code(self):
        invalid = "```python\nsum(scores)\n```"
        model, events = self.run_restricted([invalid, invalid])
        self.assertEqual(len(model.limits), 2)
        self.assertFalse(any("delta" in e for e in events))
        self.assertEqual(events[-1]["constraint_failure"], "forbidden function calls")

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
