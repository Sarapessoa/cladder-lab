import json
import io
import contextlib
import shutil
import tempfile
import unittest
from pathlib import Path

from cladder_lab.dataset import read_jsonl
from cladder_lab.experiment import (initial_messages, ledger_state, load_plan, load_templates,
                                   plan_pilot, report_pilot, run_one_call, run_pilot)
from cladder_lab.metrics import parse_answer, parse_query, score_graph, score_item, summarize_scores
from cladder_lab.providers import ProviderError, build_payload, normalize_response

ROOT = Path(__file__).resolve().parents[1]


def fixture_response(model, text="Yes", input_tokens=20, output_tokens=10, complete=True):
    if model["provider"] == "openai":
        return {"id": "fixture-openai", "model": model["model"], "status": "completed" if complete else "incomplete",
                "output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
                "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens, "input_tokens_details": {"cached_tokens": 0}}}
    if model["provider"] == "zai":
        return {"id": "fixture-zai", "model": model["model"],
                "choices": [{"finish_reason": "stop" if complete else "length", "message": {"role": "assistant", "content": text}}],
                "usage": {"prompt_tokens": input_tokens, "completion_tokens": output_tokens,
                          "prompt_tokens_details": {"cached_tokens": 0}}}
    return {"id": "fixture-deepseek", "model": model["model"],
            "choices": [{"finish_reason": "stop" if complete else "length", "message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": input_tokens, "completion_tokens": output_tokens,
                      "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": input_tokens}}


class MetricTests(unittest.TestCase):
    def test_answer_parser_does_not_extract_yes_from_ambiguous_prose(self):
        for text in ('"Yes"', "**Yes**", "Yes."):
            self.assertEqual(parse_answer(text), "yes")
        self.assertEqual(parse_answer("No."), "no")
        for text in ("yes or no", "I cannot answer yes or no", "Yesterday", "", "The answer is yes"):
            self.assertIsNone(parse_answer(text))

    def test_att_does_not_get_classified_as_ate(self):
        self.assertEqual(parse_query('"average treatment effect on treated" (ATT)'), "ett")
        self.assertEqual(parse_query("average treatment effect (ATE)"), "ate")
        self.assertIsNone(parse_query("ATE or conditional probability"))

    def test_graph_alignment_requires_names_or_explicit_aliases(self):
        mapping = {"X": "treatment", "Y": "outcome", "V1": "risk"}
        gold = "V1->X,V1->Y,X->Y"
        self.assertEqual(score_graph("V1->X,V1->Y,X->Y", mapping, gold)["status"], "unresolved_nodes_or_format")
        result = score_graph("Let A = treatment; B = outcome; Z = risk.\nZ -> A, Z -> B, A -> B", mapping, gold)
        self.assertTrue(result["correct"])
        self.assertEqual(result["shd_reversal_cost_1"], 0)

    def test_reversal_cost_is_one_and_cycles_are_not_correct(self):
        mapping = {"X": "treatment", "Y": "outcome"}
        self.assertEqual(score_graph("outcome -> treatment", mapping, "X->Y")["shd_reversal_cost_1"], 1)
        cyclic = score_graph("treatment -> outcome, outcome -> treatment", mapping, "X->Y")
        self.assertFalse(cyclic["is_dag"])
        self.assertFalse(cyclic["correct"])

    def test_truncated_yes_is_not_counted_as_correct(self):
        reference = {"question_id": 1, "rung": 1, "story_type": "commonsense", "query_type": "marginal", "answer": "yes"}
        result = {"provider": "openai", "condition": "direct", "final": {"text": "Yes", "complete": False}}
        summary = summarize_scores([score_item(result, reference)], 36, False)
        self.assertEqual(summary["accuracy"], 0)
        self.assertEqual(summary["invalid_answers"], 1)
        self.assertEqual(summary["pending"], 35)

    def test_empty_report_has_no_fabricated_accuracy(self):
        summary = summarize_scores([], 36, True)
        self.assertIsNone(summary["accuracy"])
        self.assertIsNone(summary["mean_shd_reversal_cost_1"])


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pilot = json.loads((ROOT / "config/pilot.json").read_text())
        cls.models = json.loads((ROOT / "config/experiment-plan.json").read_text())["large_model_candidates"]

    def test_payloads_pin_temperature_and_disable_deepseek_thinking(self):
        message = [{"role": "user", "content": "Question"}]
        for model in self.models:
            payload = build_payload(model, message, 32)
            self.assertEqual(payload["temperature"], 0)
            self.assertNotIn("tools", payload)
        model = {**self.models[1], "thinking": {"type": "enabled"}}
        with self.assertRaisesRegex(ValueError, "desativado"):
            build_payload(model, message, 32)

    def test_deepseek_peak_price_and_truncation(self):
        raw = fixture_response(self.models[1], input_tokens=1000, output_tokens=100, complete=False)
        raw["usage"].update(prompt_cache_hit_tokens=400, prompt_cache_miss_tokens=600)
        output = normalize_response("deepseek", raw, self.pilot["pricing_usd_per_million"]["deepseek"])
        self.assertEqual(output["estimated_cost_micro_usd"], 1206)
        self.assertFalse(output["complete"])

    def test_usage_pricing_accounts_for_openai_cached_input(self):
        raw = fixture_response(self.models[0], input_tokens=1000, output_tokens=100)
        raw["usage"]["input_tokens_details"]["cached_tokens"] = 400
        output = normalize_response("openai", raw, self.pilot["pricing_usd_per_million"]["openai"])
        self.assertEqual(output["estimated_cost_micro_usd"], 3100)

    def test_missing_usage_is_not_free(self):
        with self.assertRaisesRegex(ValueError, "sem usage"):
            normalize_response("openai", {}, self.pilot["pricing_usd_per_million"]["openai"])

    def test_input_does_not_leak_reference_fields(self):
        row = dict(question_id=1, background="Background", given_info="Numbers", question="Question",
                   answer="SECRET_ANSWER", reasoning="SECRET_REASONING", gold_graph="SECRET_GRAPH", mapping_details="SECRET_MAPPING")
        for condition in ("direct", "causal_cot_original_six_steps"):
            self.assertNotIn("SECRET_", json.dumps(initial_messages(row, condition, load_templates(ROOT))))


@unittest.skipUnless((ROOT / "data/processed/validation.jsonl").exists(), "Execute prepare antes dos testes do piloto")
class PilotIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        for directory in ("config", "prompts", "cladder_lab", "data/processed"):
            shutil.copytree(ROOT / directory, cls.root / directory)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def new_plan(self):
        directory = self.root / self._testMethodName
        return directory, plan_pilot(self.root, directory)

    def test_plan_is_validation_only_stratified_and_frozen(self):
        directory, plan = self.new_plan()
        self.assertEqual(len(plan["question_ids"]), 36)
        self.assertEqual(len(plan["jobs"]), 144)
        self.assertEqual(plan["max_api_calls"], 216)
        self.assertEqual({row["count"] for row in plan["strata"]}, {4})
        self.assertEqual(len(plan["query_counts"]), 10)
        self.assertEqual(len(plan["graph_counts"]), 10)
        self.assertEqual({job["provider"] for job in plan["jobs"]}, {"openai", "deepseek"})
        test_ids = {row["question_id"] for row in read_jsonl(self.root / "data/processed/test.jsonl")}
        self.assertFalse(test_ids & set(plan["question_ids"]))
        self.assertEqual(plan_pilot(self.root, directory), plan)
        path = self.root / "prompts/direct.txt"
        original = path.read_bytes()
        try:
            path.write_bytes(original + b"altered")
            with self.assertRaisesRegex(ValueError, "mudaram"):
                load_plan(self.root, directory)
        finally:
            path.write_bytes(original)

    def test_resume_never_reissues_completed_provider_calls(self):
        directory, plan = self.new_plan()
        calls = []
        def transport(model, payload, key, timeout):
            calls.append(payload)
            messages = payload.get("input", payload.get("messages"))
            text = "Step 1) unknown -> unknown\nStep 2) marginal probability" if "Guidance:" in messages[-1]["content"] else "Yes"
            return fixture_response(model, text), {}
        with contextlib.redirect_stdout(io.StringIO()):
            first = run_pilot(self.root, directory, {"openai": "fixture-not-a-secret"}, ["openai"], transport)
        self.assertEqual(len(calls), 108)
        with contextlib.redirect_stdout(io.StringIO()):
            second = run_pilot(self.root, directory, {"openai": "fixture-not-a-secret"}, ["openai"], transport)
        self.assertEqual(len(calls), 108)
        self.assertEqual(first, second)
        self.assertFalse(second["is_complete"])
        self.assertEqual(second["evaluations_completed"], 72)
        self.assertNotIn("fixture-not-a-secret", (directory / "calls.jsonl").read_text())

    def test_budget_is_shared_across_providers_and_checked_before_network(self):
        directory, plan = self.new_plan()
        plan["pilot"]["budget_usd"] = "0.006"
        models = json.loads((ROOT / "config/experiment-plan.json").read_text())["large_model_candidates"]
        calls = []
        def transport(model, payload, key, timeout):
            calls.append(model["provider"])
            return fixture_response(model, input_tokens=1800, output_tokens=32), {}
        messages = [{"role": "user", "content": "Question"}]
        run_one_call(self.root, directory, plan, models[0], "first", messages, 32, "fixture", transport)
        with self.assertRaisesRegex(ValueError, "Orçamento insuficiente"):
            run_one_call(self.root, directory, plan, models[1], "second", messages, 32, "fixture", transport)
        self.assertEqual(calls, ["openai"])

    def test_unapproved_provider_is_rejected_before_network(self):
        directory, plan = self.new_plan()
        other = {"provider": "anthropic"}
        with self.assertRaisesRegex(ValueError, "não autorizado"):
            run_one_call(self.root, directory, plan, other, "denied", [], 32, "fixture")

    def test_timeout_reserves_unknown_cost_and_is_not_retried(self):
        directory, plan = self.new_plan()
        calls = []
        def transport(*args):
            calls.append(1)
            raise ProviderError({"kind": "timeout"})
        params = (self.root, directory, plan, plan["models"][0], "uncertain", [{"role": "user", "content": "Question"}], 32, "fixture", transport)
        with self.assertRaises(RuntimeError):
            run_one_call(*params)
        with self.assertRaisesRegex(ValueError, "indeterminado"):
            run_one_call(*params)
        self.assertEqual(len(calls), 1)
        _, _, known, unknown = ledger_state(directory / "calls.jsonl")
        self.assertEqual(known, 0)
        self.assertGreater(unknown, 0)

    def test_wrong_model_is_rejected_on_first_response_and_resume(self):
        directory, plan = self.new_plan()
        def transport(model, payload, key, timeout):
            return {**fixture_response(model), "model": "unexpected-model"}, {}
        params = (self.root, directory, plan, plan["models"][0], "wrong", [{"role": "user", "content": "Question"}], 32, "fixture", transport)
        for _ in range(2):
            with self.assertRaisesRegex(ValueError, "outro modelo"):
                run_one_call(*params)

    def test_unexecuted_report_keeps_metrics_unavailable(self):
        directory, _ = self.new_plan()
        report = report_pilot(self.root, directory)
        self.assertEqual(report["calls_started"], 0)
        self.assertFalse(report["is_complete"])
        self.assertTrue(all(group["accuracy"] is None for group in report["groups"].values()))


if __name__ == "__main__":
    unittest.main()
