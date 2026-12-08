import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cladder_lab.dataset import graph_edges, read_jsonl, write_json, write_jsonl
from cladder_lab.distillation import load_teacher_bundle
from cladder_lab.experiment import load_templates
from cladder_lab.stage3 import COT, TEACHER, distill, evaluate, mcnemar_exact, parse_runs, report, run_teacher
from tests.test_experiment import fixture_response

ROOT = Path(__file__).resolve().parents[1]


def gold_graph_step(record):
    m = record["canonical_mapping"]
    edges = ", ".join(f"{m[a]} -> {m[b]}" for a, b in graph_edges(record["gold_graph"]))
    return f"Step 1) {edges}\nStep 2) marginal probability"


class Stage3UnitTests(unittest.TestCase):
    def test_mcnemar_exact_known_values_and_story_filter(self):
        a = [{"question_id": i, "correct": False, "story_type": "anticommonsense" if i < 10 else "commonsense"}
             for i in range(20)]
        b = [{"question_id": i, "correct": i < 10, "story_type": "anticommonsense" if i < 10 else "commonsense"}
             for i in range(20)]
        res = mcnemar_exact(a, b)
        self.assertEqual(res["n"], 20)
        self.assertEqual(res["b_only_correct"], 10)
        self.assertEqual(res["a_only_correct"], 0)
        self.assertEqual(res["delta_pp"], 50.0)
        self.assertAlmostEqual(res["p_value"], 2 / 1024, places=6)
        self.assertTrue(res["significant_p05"])
        self.assertEqual(mcnemar_exact(a, a)["p_value"], 1.0)
        anti = mcnemar_exact(a, b, "anticommonsense")
        self.assertEqual(anti["n"], 10)
        self.assertEqual(anti["delta_pp"], 100.0)

    def test_parse_runs_handles_windows_drive_and_provider_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = parse_runs(Path(tmp), [
                r"base=C:\runs\student-base-4b",
                r"teacher=C:\runs\test-v2:deepseek",
                "orig=runs/student-original-4b",
            ])
            self.assertEqual(runs["base"], (Path(r"C:\runs\student-base-4b"), None))
            self.assertEqual(runs["teacher"], (Path(r"C:\runs\test-v2"), "deepseek"))
            self.assertEqual(runs["orig"], (Path("runs/student-original-4b"), None))

    def test_distill_skips_completed_and_eval_routes_adapters(self):
        with tempfile.TemporaryDirectory() as tmp:
            wdir = Path(tmp) / "stage3"
            (wdir / "teacher").mkdir(parents=True)
            write_json(wdir / "teacher/manifest.json", {"phase": "teacher_train"})
            write_json(wdir / "train-original/report.json", {"status": "completed", "gpu_training_hours": 0.8})
            with patch("cladder_lab.stage3.distillation.prepare") as prep, \
                 patch("cladder_lab.stage3.train_student.run", return_value={"status": "completed"}) as trn:
                out = distill(ROOT, wdir, variants=("original", "unfiltered"))
                prep.assert_called_once()
                trn.assert_called_once_with(ROOT, wdir / "data", "unfiltered", wdir / "train-unfiltered", "full",
                                            max_questions=None)
                self.assertEqual(set(out), {"original", "unfiltered"})
            calls = []
            with patch("cladder_lab.stage3.student_baseline.run",
                       side_effect=lambda out_d, *a: calls.append((out_d.name, a[4]))) as srun, \
                 patch("cladder_lab.stage3.report", return_value={"ok": True}):
                res = evaluate(ROOT, wdir, variants=("base", "original", "unfiltered"),
                               adapters={"original": str(wdir / "custom-orig/adapter")})
                self.assertEqual(res, {"ok": True})
                self.assertEqual(srun.call_count, 3)
                self.assertEqual(calls[0], ("eval-base", None))
                self.assertEqual(calls[1], ("eval-original", wdir / "custom-orig/adapter"))
                self.assertEqual(calls[2], ("eval-unfiltered", wdir / "train-unfiltered/adapter"))

    def test_train_size_routes_to_separate_train_and_eval_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            wdir = Path(tmp) / "stage3"
            (wdir / "teacher").mkdir(parents=True)
            write_json(wdir / "teacher/manifest.json", {"phase": "teacher_train"})
            write_json(wdir / "train-unfiltered/report.json", {"status": "completed"})
            with patch("cladder_lab.stage3.distillation.prepare"),                  patch("cladder_lab.stage3.train_student.run", return_value={"status": "completed"}) as trn:
                distill(ROOT, wdir, variants=("unfiltered",), train_size=500)
                trn.assert_called_once_with(ROOT, wdir / "data", "unfiltered", wdir / "train-unfiltered-n500", "full",
                                            max_questions=500)
            calls = []
            with patch("cladder_lab.stage3.student_baseline.run",
                       side_effect=lambda out_d, *a: calls.append((out_d.name, a[4]))),                  patch("cladder_lab.stage3.report", return_value={}):
                evaluate(ROOT, wdir, variants=("base", "unfiltered"), train_size=500)
            self.assertEqual(calls, [("eval-base", None), ("eval-unfiltered-n500", wdir / "train-unfiltered-n500/adapter")])


@unittest.skipUnless((ROOT / "data/processed/train.jsonl").exists() and (ROOT / "runs/pilot/calls.jsonl").exists(),
                     "Dataset processado e piloto necessários")
class Stage3IntegrationTests(unittest.TestCase):
    def test_plan_only_freezes_all_4779_training_questions_without_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp) / "teacher"
            summary = run_teacher(ROOT, tdir, plan_only=True)
            self.assertEqual(summary["items"], 4779)
            self.assertEqual(summary["max_api_calls"], 9558)
            self.assertIsNotNone(summary["estimated_cost_usd_from_pilot"])
            self.assertFalse((tdir / "authorization.json").exists())
            self.assertFalse((tdir / "calls.jsonl").exists())

    def test_teacher_partial_guard_resume_and_bundle_import(self):
        train = read_jsonl(ROOT / "data/processed/train.jsonl")[:3]
        qids = [r["question_id"] for r in train]
        by_qtext = {" ".join(r[f] for f in ("background", "given_info", "question")): r for r in train}
        calls = []

        def transport(model, payload, key, timeout):
            calls.append(payload)
            msgs = payload["messages"]
            first_user = msgs[0]["content"]
            rec = next(r for qt, r in by_qtext.items() if qt in first_user)
            idx = qids.index(rec["question_id"])
            if len(msgs) == 1:
                text = gold_graph_step(rec) if idx == 0 else "Step 1) unknown_a -> unknown_b\nStep 2) marginal probability"
            else:
                text = rec["answer"].title() if idx in (0, 1) else ("No" if rec["answer"] == "yes" else "Yes")
            return fixture_response(model, text), {}

        with tempfile.TemporaryDirectory() as tmp:
            wdir = Path(tmp) / "stage3"
            tdir = wdir / "teacher"
            with self.assertRaisesRegex(ValueError, "não autorizado"):
                run_teacher(ROOT, tdir, key="sim-key", transport=transport, question_ids=qids)
            self.assertEqual(len(calls), 0)

            part = run_teacher(ROOT, tdir, key="sim-key", budget_usd="1.00", note="unit test",
                               max_jobs=2, transport=transport, question_ids=qids)
            self.assertFalse(part["is_complete"])
            self.assertEqual(part["completed"], 2)
            self.assertFalse((tdir / "manifest.json").exists())
            with self.assertRaisesRegex(ValueError, "Bundle completo"):
                distill(ROOT, wdir, variants=("unfiltered",))

            done = run_teacher(ROOT, tdir, key="sim-key", workers=2, transport=transport, question_ids=qids)
            self.assertTrue(done["is_complete"])
            self.assertEqual(done["completed"], 3)
            self.assertEqual(len(calls), 6)  # 3 questões x 2 etapas, sem repetição das 2 primeiras
            self.assertTrue((tdir / "manifest.json").is_file())

            variants, audit, prov = load_teacher_bundle(
                tdir, ROOT, {r["question_id"]: r for r in train}, load_templates(ROOT)
            )
            self.assertEqual(prov["provided_question_count"], 3)
            self.assertEqual({r["question_id"] for r in variants["unfiltered"]}, set(qids))
            self.assertEqual({r["question_id"] for r in variants["answer_correct"]}, {qids[0], qids[1]})
            self.assertEqual({r["question_id"] for r in variants["answer_and_graph_correct"]}, {qids[0]})
            self.assertEqual(len(audit), 3)

    def test_report_computes_stage2_metrics_transfer_gaps_and_mcnemar(self):
        test_rows = read_jsonl(ROOT / "data/processed/test.jsonl")
        # Seleciona 6 itens cobrindo commonsense, anticommonsense e nonsense
        picked = []
        for st in ("commonsense", "anticommonsense", "nonsense"):
            picked.extend([r for r in test_rows if r["story_type"] == st][:2])

        def make_run(path, provider, right_ids, valid_graph_ids):
            rows = []
            for r in picked:
                qid = r["question_id"]
                ans = r["answer"].title() if qid in right_ids else ("No" if r["answer"] == "yes" else "Yes")
                step = gold_graph_step(r) if qid in valid_graph_ids else "Step 1) bad_x -> bad_y\nStep 2) marginal probability"
                rows.append({"job_id": f"{provider}/direct/{qid}", "provider": provider, "condition": "direct",
                             "question_id": qid, "seconds_amortized": 0.5,
                             "final": {"complete": True, "text": ans}, "reasoning": None})
                rows.append({"job_id": f"{provider}/{COT}/{qid}", "provider": provider, "condition": COT,
                             "question_id": qid, "seconds_amortized": 1.5,
                             "reasoning": {"complete": True, "text": step},
                             "final": {"complete": True, "text": ans}})
            write_jsonl(path / "results.jsonl", rows)

        with tempfile.TemporaryDirectory() as tmp:
            wdir = Path(tmp) / "stage3"
            all_ids = {r["question_id"] for r in picked}
            cs_ids = {r["question_id"] for r in picked if r["story_type"] == "commonsense"}
            make_run(wdir / "eval-base", "student_base", set(), set())
            make_run(wdir / "eval-original", "student_original", cs_ids, cs_ids)
            make_run(wdir / "eval-answer_and_graph_correct", "student_answer_and_graph_correct", all_ids, all_ids)
            make_run(wdir / "eval-answer_and_graph_correct-n500", "student_answer_and_graph_correct", cs_ids, set())
            write_json(wdir / "train-answer_and_graph_correct-n500/report.json", {"status": "completed", "gpu_training_hours": 0.1})
            write_json(wdir / "train-answer_and_graph_correct-n500/plan.json",
                       {"selected_examples": [{"question_id": i, "stage": s} for i in range(500) for s in ("reasoning", "final")]})
            # Multi-provider teacher dir filtrado via :deepseek
            t_rows = []
            for p in ("zai", TEACHER):
                for r in picked:
                    qid = r["question_id"]
                    t_rows.append({"job_id": f"{p}/{COT}/{qid}", "provider": p, "condition": COT, "question_id": qid,
                                   "reasoning": {"complete": True, "text": gold_graph_step(r)},
                                   "final": {"complete": True, "text": r["answer"].title()}})
            write_jsonl(Path(tmp) / "test-v2/results.jsonl", t_rows)
            write_json(wdir / "train-original/report.json", {"status": "completed", "gpu_training_hours": 0.75})
            write_json(wdir / "teacher/manifest.json", {"estimated_cost_usd": "4.321000"})

            rep = report(ROOT, wdir, [f"teacher={Path(tmp) / 'test-v2'}:deepseek"])
            self.assertTrue((wdir / "stage3_report.json").is_file())
            self.assertTrue((wdir / "stage3_report.md").is_file())
            self.assertTrue((wdir / "eval-base/scores.jsonl").is_file())
            self.assertFalse((Path(tmp) / "test-v2/scores.jsonl").exists())

            orig_cot = rep["groups"][f"original/{COT}"]
            best_cot = rep["groups"][f"answer_and_graph_correct/{COT}"]
            self.assertIsNotNone(best_cot["mean_sid"])
            self.assertEqual(best_cot["mean_sid"], 0.0)
            self.assertTrue(best_cot["by_graph_type"])
            self.assertEqual(orig_cot["transfer_diagnostics"]["commonsense_minus_anticommonsense"], 1.0)
            self.assertEqual(best_cot["transfer_diagnostics"]["commonsense_minus_anticommonsense"], 0.0)
            self.assertEqual(best_cot["transfer_diagnostics"]["shortcut_rate"], 0.0)

            mc = rep["mcnemar_causal_cot"]["base_vs_answer_and_graph_correct"]["overall"]
            self.assertEqual(mc["b_only_correct"], 6)
            self.assertEqual(mc["delta_pp"], 100.0)
            self.assertEqual(rep["resources"]["teacher_api_cost_usd"], "4.321000")
            self.assertEqual(rep["resources"]["train_gpu_hours"]["original"], 0.75)
            self.assertEqual(rep["resources"]["eval_gpu_seconds"]["base"], 12.0)

            small = rep["mcnemar_causal_cot"]["answer_and_graph_correct-n500_vs_answer_and_graph_correct"]["overall"]
            self.assertEqual(small["b_only_correct"], 4)
            self.assertIn("base_vs_answer_and_graph_correct-n500", rep["mcnemar_causal_cot"])
            curve = rep["train_size_curve"]
            self.assertEqual([r["train_questions"] for r in curve["base"]], [0])
            self.assertEqual([(r["label"], r["train_questions"]) for r in curve["answer_and_graph_correct"]],
                             [("answer_and_graph_correct-n500", 500), ("answer_and_graph_correct", None)])
            self.assertNotIn("original", curve)
            self.assertEqual(rep["resources"]["train_gpu_hours"]["answer_and_graph_correct-n500"], 0.1)
            md = (wdir / "stage3_report.md").read_text(encoding="utf-8")
            self.assertIn("Curva de Tamanho do Treino", md)
            self.assertIn("Aluno (prof. resp.+grafo), n=500", md)


if __name__ == "__main__":
    unittest.main()
