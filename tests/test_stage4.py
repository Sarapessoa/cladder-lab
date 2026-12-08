import re
import unittest

from cladder_lab.stage4 import (arithmetic_flags, classify, clean_math, cmh_test, defective_verbalization, final_value,
                                fisher_exact)


def reference(query_type="ate", question="Will X increase Y?"):
    return {"query_type": query_type, "question": question, "answer": "yes"}


def scored(correct_graph=True, query="ate", status="scored"):
    return {"graph": {"status": status, "correct": correct_graph}, "query_prediction": query, "correct": False}


def result(text, complete=True):
    return {"reasoning": {"text": text, "complete": complete}}


class Stage4Tests(unittest.TestCase):
    def test_clean_math_and_final_value(self):
        self.assertEqual(clean_math(r"\[ \frac{0.2}{0.4} \cdot 2 \]").strip(), "((0.2)/(0.4)) * 2")
        steps = {5: "ATE = 0.68 - 0.76 = -0.08", 6: "The effect is -0.08, so it decreases."}
        self.assertEqual(final_value(steps), -0.08)
        self.assertEqual(final_value({6: r"\[ = 0.135 + 0.6205 = 0.7555 \] Since 0.7555 > 0"}), 0.7555)
        self.assertEqual(final_value({6: "= 39%"}), 0.39)
        self.assertIsNone(final_value({6: "no numbers"}))

    def test_arithmetic_flags_are_conservative(self):
        self.assertEqual(arithmetic_flags({6: "0.73 * (0.85 - 0.50) = 0.26"}), [])  # 0.2555 arredonda para 0.26
        flags = arithmetic_flags({6: "0.40*0.58 - 0.60*0.16 = 0.28"})
        self.assertEqual(len(flags), 1)
        self.assertAlmostEqual(flags[0]["computed"], 0.136)
        self.assertEqual(arithmetic_flags({6: "1 - 0.3441 = 65.59%"}), [])
        self.assertEqual(arithmetic_flags({6: "0.94*0.58 = 0."}), [])  # número interrompido
        self.assertEqual(arithmetic_flags({5: "P(Y=1|X=1) = 0.5"}), [])  # sem conta

    def test_classify_first_error_step(self):
        values = {"causal": 0.30, "associational": -0.10}
        ref = reference()
        self.assertEqual(classify(scored(), result("", complete=False), ref, values)[0], "cut")
        self.assertEqual(classify(scored(status="missing_step_1"), result("x"), ref, values)[0], "format")
        self.assertEqual(classify(scored(correct_graph=False), result("x"), ref, values)[0], "graph")
        self.assertEqual(classify(scored(query="correlation"), result("x"), ref, values)[0], "query")
        text = "Step 5) estimand\nStep 6) 0.5 - 0.2 = {}"
        self.assertEqual(classify(scored(), result(text.format("0.30")), ref, values)[0], "decision")
        self.assertEqual(classify(scored(), result(text.format("-0.30")), ref, values)[0], "sign")
        self.assertEqual(classify(scored(), result("Step 5) e\nStep 6) 0.4 - 0.5 = -0.10"), ref, values)[0], "associational")
        self.assertEqual(classify(scored(), result(text.format("0.90")), ref, values)[0], "arithmetic")
        self.assertEqual(classify(scored(), result("Step 5) e\nStep 6) = 0.90"), ref, values)[0], "estimand")
        self.assertEqual(classify(scored(query="backadj"), result("x"), reference("backadj"),
                                  {"causal": None, "associational": 0.1})[0], "non_numeric")

    def test_statistics(self):
        self.assertAlmostEqual(fisher_exact(3, 1, 1, 3), 0.4857142857, places=6)
        self.assertEqual(fisher_exact(5, 0, 5, 0), 1.0)
        same = cmh_test([(10, 10, 10, 10), (5, 5, 5, 5)])
        self.assertAlmostEqual(same["odds_ratio_mh"], 1.0)
        self.assertGreater(same["p"], 0.5)
        worse = cmh_test([(40, 10, 10, 40), (30, 10, 10, 30)])
        self.assertLess(worse["p"], 0.001)
        self.assertGreater(worse["odds_ratio_mh"], 1)

    def test_defective_ett_verbalization(self):
        bad = reference("ett", "For managers who sign termination letters, would it be more likely to see employee "
                               "being fired if the manager had signed the termination letter?")
        good = reference("ett", "For smokers, would it be more likely to see cancer if the student had been a nonsmoker?")
        self.assertTrue(defective_verbalization(bad))
        self.assertFalse(defective_verbalization(good))
        self.assertFalse(defective_verbalization(reference("ate", bad["question"])))


class AnnotationMergeTests(unittest.TestCase):
    def test_merge_keeps_first_review_and_records_conflicts(self):
        import json
        import tempfile
        from pathlib import Path
        from cladder_lab.dataset import read_jsonl, write_jsonl
        from cladder_lab.stage4 import merge_annotations
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_jsonl(out / "annotation-sample.jsonl", [
                {"case_id": "teacher/1", "model": "teacher", "review_status": "pending", "hypothesis_tags": []},
                {"case_id": "unfiltered/2", "model": "unfiltered", "review_status": "pending", "hypothesis_tags": []}])
            ana = {"case_id": "teacher/1", "first_error_step": "query_type", "hypothesis_tags": ["H1"], "notes": "x",
                   "reviewer": "Ana", "review_status": "reviewed", "reviewed_at": "2026-12-08"}
            bia = dict(ana, first_error_step="estimand", reviewer="Bia")
            draft = {"case_id": "unfiltered/2", "first_error_step": None, "hypothesis_tags": [], "review_status": "draft"}
            for name, rows in (("a.jsonl", [ana]), ("b.jsonl", [bia, draft])):
                (out / name).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            summary = merge_annotations(out, [out / "a.jsonl", out / "b.jsonl"])
            cases = {c["case_id"]: c for c in read_jsonl(out / "annotation-sample.jsonl")}
        self.assertEqual(summary["merged"], 1)
        self.assertEqual(len(summary["conflicts"]), 1)
        self.assertEqual(cases["teacher/1"]["first_error_step"], "query_type")
        self.assertEqual(cases["teacher/1"]["second_annotations"][0]["reviewer"], "Bia")
        self.assertEqual(cases["unfiltered/2"]["review_status"], "pending")
        self.assertEqual(summary["by_model_step"]["teacher"], {"query_type": 1})
        self.assertEqual(summary["agreement"], {"pairs": 1, "first_error_step": 0, "hypothesis_tags": 1})

    def test_apply_is_idempotent_and_keeps_latest_vote_per_reviewer(self):
        import tempfile
        from pathlib import Path
        from cladder_lab.dataset import read_jsonl, write_jsonl
        from cladder_lab.stage4 import apply_annotations
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_jsonl(out / "annotation-sample.jsonl", [
                {"case_id": "teacher/1", "model": "teacher", "review_status": "pending", "hypothesis_tags": []}])
            old = {"case_id": "teacher/1", "first_error_step": "graph", "hypothesis_tags": [], "reviewer": "Ana",
                   "review_status": "reviewed", "reviewed_at": "2026-12-08T10:00"}
            new = dict(old, first_error_step="data", hypothesis_tags=["H3"], reviewed_at="2026-12-08T11:00")
            for _ in range(2):
                summary = apply_annotations(out, [new, old])
            case = read_jsonl(out / "annotation-sample.jsonl")[0]
        self.assertEqual((case["first_error_step"], case["hypothesis_tags"]), ("data", ["H3"]))
        self.assertNotIn("second_annotations", case)
        self.assertEqual((summary["merged"], summary["conflicts"]), (1, []))


class PerturbationTests(unittest.TestCase):
    def test_twins_and_permutations_preserve_problem(self):
        import json
        import tempfile
        from pathlib import Path
        from cladder_lab.dataset import read_jsonl
        from cladder_lab.stage4 import build_perturbations
        root = Path(__file__).resolve().parents[1]
        if not (root / "data/raw/cladder-v1.zip").is_file() or not (root / "data/processed/test.jsonl").is_file():
            self.skipTest("Requer bootstrap concluído")
        test = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
        with tempfile.TemporaryDirectory() as tmp:
            summary = build_perturbations(root, Path(tmp))
            records = read_jsonl(Path(tmp) / "perturbations.jsonl")
            reused = json.loads((Path(tmp) / "perturbations-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["story_swap_directions"], {"commonsense->anticommonsense": 300, "anticommonsense->commonsense": 300})
        self.assertEqual(summary["kinds"]["story_swap"] + len(reused["story_swap_twins_already_in_test"]), 600)
        self.assertEqual(len({r["question_id"] for r in records}), len(records))
        self.assertFalse({r["input_sha256"] for r in records} & {r["input_sha256"] for r in test.values()})
        for r in records:
            source = test[r["perturbation"]["source_question_id"]]
            self.assertEqual((r["answer"], r["query_type"], r["rung"]), (source["answer"], source["query_type"], source["rung"]))
            self.assertEqual(r["gold_graph"], source["gold_graph"])
            if r["perturbation"]["kind"] == "order_permutation":
                def sentences(text):
                    return sorted(re.split(r"(?<=\.)\s+", text.strip()))
                self.assertEqual(sentences(r["given_info"]), sentences(source["given_info"]))
                self.assertNotEqual(r["given_info"], source["given_info"])
            else:
                self.assertNotEqual(r["story_type"], source["story_type"])
                self.assertEqual(r["meta"]["given_info"], source["meta"]["given_info"])


if __name__ == "__main__":
    unittest.main()
