import json
import shutil
import time
import tempfile
import unittest
from pathlib import Path

from cladder_lab.dataset import digest, read_jsonl, write_json, write_jsonl
from cladder_lab.evaluation import (authorize, load_plan, output_limits, plan_evaluation, report_evaluation,
                                    run_evaluation, score_v3, write_annotation_template)
from cladder_lab.execution import CallLedger
from cladder_lab.experiment import initial_messages, ledger_state, load_templates
from cladder_lab.providers import ProviderError
from tests.test_experiment import fixture_response

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless((ROOT / "data/processed/test.jsonl").exists() and (ROOT / "runs/pilot/calls.jsonl").exists(),
                     "Dados preparados e piloto concluído necessários")
class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        for directory in ("config", "prompts", "cladder_lab", "data/processed"):
            shutil.copytree(ROOT / directory, cls.root / directory)
        (cls.root / "docs").mkdir()
        shutil.copy2(ROOT / "docs/avaliacao-etapa2.md", cls.root / "docs/avaliacao-etapa2.md")
        shutil.copytree(ROOT / "runs/pilot", cls.root / "runs/pilot")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.directory = self.root / self._testMethodName
        self.plan = plan_evaluation(self.root, self.directory)
        self.keys = {p: "fixture-not-a-secret" for p in ("zai", "deepseek")}
        self.calls = []

    def transport(self, model, payload, key, timeout):
        self.calls.append(payload)
        messages = payload.get("input", payload.get("messages"))
        text = "Step 1) Unknown -> Unknown\nStep 2) marginal probability" if "Guidance:" in messages[-1]["content"] else "Yes"
        return fixture_response(model, text), {}

    def approve_fixture(self, amount="20"):
        return authorize(self.root, self.directory, amount, "UNIT TEST ONLY; simulated transport, no paid authorization")

    def test_plan_freezes_all_test_items_without_authorizing_spend(self):
        self.assertEqual(len(self.plan["question_ids"]), 900)
        self.assertEqual(len(self.plan["jobs"]), 3600)
        self.assertEqual(self.plan["max_api_calls"], 5400)
        self.assertEqual({s["count"] for s in self.plan["strata"]}, {100})
        self.assertEqual(self.plan["cost_projection"]["estimated_total_usd"], "12.866325")
        self.assertEqual(len(set(self.plan["process_annotation_question_ids"])), 100)
        self.assertFalse((self.directory / "authorization.json").exists())
        self.assertEqual(plan_evaluation(self.root, self.directory), self.plan)
        pilot_ids = set(json.loads((self.root / "runs/pilot/plan.json").read_text())["question_ids"])
        self.assertFalse(pilot_ids & set(self.plan["question_ids"]))
        _, inputs = load_plan(self.root, self.directory)
        self.assertTrue(all(set(r) == {"question_id", "background", "given_info", "question"} for r in inputs.values()))

    def test_no_budget_rejects_before_network_or_ledger_creation(self):
        with self.assertRaisesRegex(ValueError, "não autorizado"):
            run_evaluation(self.root, self.directory, self.keys, transport=self.transport)
        self.assertFalse(self.calls)
        self.assertFalse((self.directory / "calls.jsonl").exists())

    def test_resume_does_not_repeat_completed_calls_and_uses_one_budget(self):
        self.approve_fixture()
        first = run_evaluation(self.root, self.directory, self.keys, max_jobs=4, transport=self.transport)
        self.assertEqual(first["evaluations_completed"], 4)
        self.assertEqual(len(self.calls), 6)
        second = run_evaluation(self.root, self.directory, self.keys, max_jobs=2, transport=self.transport)
        self.assertEqual(second["evaluations_completed"], 6)
        self.assertEqual(len(self.calls), 8)
        self.assertFalse(second["is_complete"])
        report = report_evaluation(self.root, self.directory)
        self.assertEqual(report["evaluations_completed"], 6)
        self.assertEqual(report["calls_started"], 8)
        self.assertEqual(report["estimated_cost_usd_from_usage"], second["estimated_cost_usd"])
        self.assertNotIn("fixture-not-a-secret", (self.directory / "calls.jsonl").read_text())
        self.assertEqual(read_jsonl(self.directory / "annotation-template.jsonl"), [])
        self.assertFalse((self.directory / "run.lock").exists())

    def slow_transport(self, model, payload, key, timeout):
        time.sleep(0.005)
        return self.transport(model, payload, key, timeout)

    def test_parallel_workers_complete_same_jobs_without_duplicate_calls(self):
        self.approve_fixture()
        output = run_evaluation(self.root, self.directory, self.keys, max_jobs=40, transport=self.slow_transport, workers=4)
        self.assertEqual(output["evaluations_completed"], 40)
        starts, finishes, known, unknown = ledger_state(self.directory / "calls.jsonl")
        self.assertEqual(len(starts), len(self.calls))
        self.assertEqual(len(starts), len(finishes))
        self.assertEqual(unknown, 0)
        results = read_jsonl(self.directory / "results.jsonl")
        self.assertEqual({r["job_id"] for r in results}, {j["job_id"] for j in self.plan["jobs"][:40]})
        report = report_evaluation(self.root, self.directory)
        self.assertEqual(report["evaluations_completed"], 40)
        again = run_evaluation(self.root, self.directory, self.keys, max_jobs=40, transport=self.slow_transport, workers=4)
        self.assertEqual(again["evaluations_completed"], 80)

    def test_parallel_workers_never_exceed_ceiling(self):
        self.approve_fixture("0.3")
        with self.assertRaisesRegex(ValueError, "Orçamento insuficiente"):
            run_evaluation(self.root, self.directory, self.keys, transport=self.slow_transport, workers=8)
        starts, finishes, known, unknown = ledger_state(self.directory / "calls.jsonl")
        self.assertEqual(len(starts), len(finishes))
        self.assertLessEqual(known + unknown, 300_000)
        # Reconstituir, pela ordem do histórico, gasto + reservas em andamento: nunca acima do teto.
        exposure, peak, reserved = 0, 0, {}
        for event in read_jsonl(self.directory / "calls.jsonl"):
            if event["event"] == "started":
                reserved[event["call_id"]] = event["reserved_micro_usd"]
                exposure += event["reserved_micro_usd"]
            else:
                exposure += (event["cost_micro_usd"] or reserved[event["call_id"]]) - reserved[event["call_id"]]
            peak = max(peak, exposure)
        self.assertLessEqual(peak, 300_000)

    def test_parallel_failure_stops_new_work_and_keeps_reservation(self):
        self.approve_fixture()
        seen = []
        def flaky(model, payload, key, timeout):
            seen.append(1)
            if len(seen) == 10:
                raise ProviderError({"kind": "timeout"})
            return self.slow_transport(model, payload, key, timeout)
        with self.assertRaises(RuntimeError):
            run_evaluation(self.root, self.directory, self.keys, transport=flaky, workers=4)
        starts, finishes, known, unknown = ledger_state(self.directory / "calls.jsonl")
        self.assertEqual(len(starts), len(finishes))
        self.assertGreater(unknown, 0)
        self.assertLess(len(seen), 60)
        with self.assertRaisesRegex(ValueError, "indeterminado"):
            run_evaluation(self.root, self.directory, self.keys, transport=flaky, workers=4)

    def test_glm_hidden_reasoning_beyond_max_tokens_fits_reservation(self):
        self.approve_fixture()
        def long_output(model, payload, key, timeout):
            self.calls.append(payload)
            return fixture_response(model, "Yes", output_tokens=payload["max_tokens"] + 5000), {}
        output = run_evaluation(self.root, self.directory, self.keys, providers=["zai"], max_jobs=1, transport=long_output)
        self.assertEqual(output["evaluations_completed"], 1)

    def test_shared_ceiling_rejects_second_provider_before_network(self):
        # A reserva do GLM inclui folga para raciocínio oculto; a do DeepSeek não.
        budget = self.approve_fixture("0.01")
        ledger = CallLedger(self.directory, self.plan, budget,
            lambda m, p, k, t: (self.calls.append(m["provider"]) or fixture_response(m, input_tokens=1800, output_tokens=32), {}))
        messages = [{"role": "user", "content": "Question"}]
        ledger.call(self.plan["models"][1], self.plan["jobs"][1]["job_id"] + "/direct", messages, 32, "fixture")
        with self.assertRaisesRegex(ValueError, "Orçamento insuficiente"):
            ledger.call(self.plan["models"][0], self.plan["jobs"][0]["job_id"] + "/direct", messages, 32, "fixture")
        self.assertEqual(self.calls, ["deepseek"])

    def test_timeout_preserves_reservation_and_blocks_all_new_calls(self):
        budget = self.approve_fixture()
        def timeout(*args):
            self.calls.append(1)
            raise ProviderError({"kind": "timeout"})
        ledger = CallLedger(self.directory, self.plan, budget, timeout)
        model, job = self.plan["models"][0], self.plan["jobs"][0]
        with self.assertRaises(RuntimeError):
            ledger.call(model, job["job_id"] + "/direct", [{"role": "user", "content": "Q"}], 32, "fixture")
        self.assertGreater(ledger.unknown, 0)
        with self.assertRaisesRegex(ValueError, "indeterminado"):
            ledger.call(model, "other", [{"role": "user", "content": "Q"}], 32, "fixture")
        with self.assertRaisesRegex(ValueError, "indeterminado"):
            CallLedger(self.directory, self.plan, budget, timeout)
        self.assertEqual(len(self.calls), 1)

    def test_crash_after_reasoning_reuses_response_for_final(self):
        budget = self.approve_fixture()
        job = self.plan["jobs"][2]  # GLM CausalCoT for the first question.
        _, inputs = load_plan(self.root, self.directory)
        ledger = CallLedger(self.directory, self.plan, budget, self.transport)
        messages = initial_messages(inputs[job["question_id"]], job["condition"], load_templates(self.root))
        limit = output_limits(self.plan["settings"], job["provider"])["reasoning"]
        ledger.call(self.plan["models"][0], job["job_id"] + "/reasoning", messages, limit, "fixture")
        self.assertEqual(len(self.calls), 1)
        run_evaluation(self.root, self.directory, self.keys, providers=["zai"], max_jobs=2, transport=self.transport)
        self.assertEqual(len(self.calls), 3)  # Direct + final only; no repeated rationale.
        self.assertEqual(len(read_jsonl(self.directory / "results.jsonl")), 2)

    def test_frozen_aliases_and_request_preview_reject_modification(self):
        alias = self.root / "config/node-aliases-v3.json"
        original = alias.read_bytes()
        try:
            alias.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "mudaram"):
                load_plan(self.root, self.directory)
        finally:
            alias.write_bytes(original)
        preview = self.directory / "request-preview.jsonl"
        rows = read_jsonl(preview)
        rows[0]["messages"][0]["content"] += " leaked hint"
        write_jsonl(preview, rows)
        with self.assertRaisesRegex(ValueError, "Prévia alterada"):
            load_plan(self.root, self.directory)

    def test_changed_authorization_or_active_lock_prevents_execution(self):
        self.approve_fixture()
        with self.assertRaisesRegex(ValueError, "outra autorização"):
            self.approve_fixture("21")
        lock = self.directory / "run.lock"
        lock.write_text("another-process")
        with self.assertRaises(FileExistsError):
            run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=self.transport)
        self.assertEqual(lock.read_text(), "another-process")
        self.assertFalse(self.calls)
        lock.unlink()
        run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=self.transport)
        budget_path = self.directory / "authorization.json"
        budget = json.loads(budget_path.read_text())
        budget["budget_usd"] = "21.000000"
        write_json(budget_path, budget)
        with self.assertRaisesRegex(ValueError, "Autorização de custo alterada"):
            run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=self.transport)
        self.assertEqual(len(self.calls), 1)

    def test_empty_report_has_no_fabricated_results(self):
        before = digest((self.directory / "plan.json").read_bytes())
        report = report_evaluation(self.root, self.directory)
        self.assertFalse(report["is_complete"])
        self.assertIsNone(report["budget_usd"])
        self.assertEqual(report["calls_started"], 0)
        self.assertTrue(all(g["accuracy"] is None and g["pending"] == 900 for g in report["groups"].values()))
        self.assertEqual(before, digest((self.directory / "plan.json").read_bytes()))

    def test_truncated_reasoning_skips_final_and_remains_incorrect(self):
        self.approve_fixture()
        def truncated(model, payload, key, timeout):
            self.calls.append(payload)
            return fixture_response(model, "Yes", complete=False), {}
        run_evaluation(self.root, self.directory, self.keys, max_jobs=4, transport=truncated)
        self.assertEqual(len(self.calls), 4)
        report = report_evaluation(self.root, self.directory)
        self.assertTrue(all(g["invalid_answers"] == 1 and g["correct"] == 0 for g in report["groups"].values()))
        self.assertEqual(report["groups"]["zai/causal_cot_original_six_steps"]["graph_status"], {"incomplete_reasoning": 1})

    def test_unexpected_returned_model_stops_and_cannot_resume(self):
        self.approve_fixture()
        def wrong_model(model, payload, key, timeout):
            self.calls.append(payload)
            response = fixture_response(model)
            response["model"] = "other-model"
            return response, {}
        with self.assertRaisesRegex(ValueError, "outro modelo"):
            run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=wrong_model)
        with self.assertRaisesRegex(ValueError, "outro modelo"):
            run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=wrong_model)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse((self.directory / "results.jsonl").exists())

    def test_altered_result_is_not_accepted_for_scoring_or_resume(self):
        self.approve_fixture()
        run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=self.transport)
        rows = read_jsonl(self.directory / "results.jsonl")
        rows[0]["final"]["text"] = "No"
        write_jsonl(self.directory / "results.jsonl", rows)
        with self.assertRaisesRegex(ValueError, "diverge da resposta"):
            report_evaluation(self.root, self.directory)
        with self.assertRaisesRegex(ValueError, "diverge da resposta"):
            run_evaluation(self.root, self.directory, self.keys, max_jobs=1, transport=self.transport)
        self.assertEqual(len(self.calls), 1)

    def test_frozen_scorer_reproduces_all_pilot_v3_metrics(self):
        references = {r["question_id"]: r for r in read_jsonl(self.root / "data/processed/validation.jsonl")}
        aliases = json.loads((self.root / "config/node-aliases-v3.json").read_text())
        previous = {(r["provider"], r["condition"], r["question_id"]): r for r in read_jsonl(self.root / "runs/pilot/review-v3/scores.jsonl")}
        for result in read_jsonl(self.root / "runs/pilot/results.jsonl"):
            scored = score_v3(result, references[result["question_id"]], aliases)
            old = previous[result["provider"], result["condition"], result["question_id"]]
            for field in ("correct", "answer", "query_prediction", "graph"):
                self.assertEqual(scored[field], old[field])

    def test_annotation_templates_are_outcome_independent_or_explicit_errors(self):
        references = {r["question_id"]: r for r in read_jsonl(self.root / "data/processed/test.jsonl")}
        results, scores = [], []
        for job in self.plan["jobs"]:
            if job["condition"] == "direct":
                continue
            results.append({**job, "reasoning": {"text": "fixture"}, "final": {"text": "No"}})
            scores.append({**job, "correct": False, "answer": "no"})
        reviewed = self.directory / "annotations-reviewed.jsonl"
        reviewed.write_text("human-owned-file")
        write_annotation_template(self.directory, self.plan, results, scores, references, True)
        errors = read_jsonl(self.directory / "annotation-template.jsonl")
        process = read_jsonl(self.directory / "process-annotation-template.jsonl")
        self.assertEqual(len(errors), 100)
        self.assertEqual(len(process), 200)
        self.assertEqual({r["question_id"] for r in process}, set(self.plan["process_annotation_question_ids"]))
        self.assertTrue(all(r["reviewer"] is None and r["first_error_step"] is None for r in errors + process))
        before = digest((self.directory / "annotation-template.jsonl").read_bytes())
        write_annotation_template(self.directory, self.plan, results[::-1], scores[::-1], references, True)
        self.assertEqual(before, digest((self.directory / "annotation-template.jsonl").read_bytes()))
        self.assertEqual(reviewed.read_text(), "human-owned-file")


if __name__ == "__main__":
    unittest.main()
