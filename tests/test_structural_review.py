import json
import shutil
import tempfile
import unittest
from pathlib import Path

from cladder_lab.dataset import digest, read_jsonl
from cladder_lab.review_structural import review, score_parsed_graph

ROOT = Path(__file__).resolve().parents[1]


class ApplicabilityTests(unittest.TestCase):
    def test_cycle_is_not_reported_as_zero_sid(self):
        reference = {"canonical_mapping": {"X": "cause", "Y": "effect"}, "gold_graph": "X->Y"}
        score = score_parsed_graph({"status": "parsed", "edges": [["X", "Y"], ["Y", "X"]]}, reference)
        self.assertEqual(score["sid_status"], "not_a_dag")
        self.assertIsNone(score["sid"])
        self.assertFalse(score["correct"])

    def test_missing_node_does_not_get_silently_padded_for_sid(self):
        reference = {"canonical_mapping": {"X": "cause", "Y": "effect", "V1": "confounder"}, "gold_graph": "V1->X,V1->Y,X->Y"}
        score = score_parsed_graph({"status": "parsed", "edges": [["X", "Y"]]}, reference)
        self.assertEqual(score["sid_status"], "different_node_sets")
        self.assertIsNone(score["sid"])
        self.assertEqual(score["ged_fixed_labels_unit_cost"], 3)


@unittest.skipUnless((ROOT / "runs/pilot/review-v2/scores.jsonl").exists() and
                    (ROOT / "data/processed/validation.jsonl").exists(), "Executar bootstrap; dados/piloto não disponíveis")
class StructuralReviewIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.run_dir = Path(cls.temp.name)
        files = ["plan.json", "inputs.jsonl", "calls.jsonl", "results.jsonl", "report.json", "review-v2/report.json",
                 "review-v2/scores.jsonl", "review-v2/graph_unresolved.jsonl"]
        for relative in files:
            path = cls.run_dir / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / "runs/pilot" / relative, path)
        cls.before = {relative: digest((cls.run_dir / relative).read_bytes()) for relative in files}
        cls.report = review(ROOT, cls.run_dir)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_all_18_cases_resolved_and_all_72_graphs_scored(self):
        self.assertEqual(self.report["reviewed_cases"], 18)
        self.assertEqual(self.report["remaining_unresolved_count"], 0)
        for provider in ("openai", "deepseek"):
            row = self.report["groups"][provider + "/causal_cot_original_six_steps"]
            self.assertEqual(row["graph_scored"], 36)
            self.assertEqual(row["sid_computed_count"], 36)

    def test_actual_spurious_edge_is_preserved_even_with_zero_sid(self):
        rows = read_jsonl(self.run_dir / "review-v3/scores.jsonl")
        row = next(row for row in rows if row["provider"] == "deepseek" and row["question_id"] == 2746 and row["condition"] != "direct")
        self.assertFalse(row["graph"]["correct"])
        self.assertTrue(row["correct"])
        self.assertEqual(row["graph"]["extra_edges"], [["X", "Y"]])
        self.assertEqual(row["graph"]["sid"], 0)
        self.assertEqual(row["graph"]["shd_reversal_cost_1"], 1)

    def test_old_artifacts_answers_and_costs_are_preserved(self):
        self.assertEqual(self.report["pilot_estimated_cost_usd"], "0.552779")
        self.assertEqual(self.report["new_api_calls"], 0)
        for relative, sha in self.before.items():
            self.assertEqual(digest((self.run_dir / relative).read_bytes()), sha)
        original = json.loads((self.run_dir / "report.json").read_text(encoding="utf-8"))
        for key, row in original["groups"].items():
            self.assertEqual(self.report["groups"][key]["accuracy"], row["accuracy"])

    def test_reanalysis_is_byte_reproducible(self):
        hashes = {p.name: digest(p.read_bytes()) for p in (self.run_dir / "review-v3").iterdir()}
        review(ROOT, self.run_dir)
        self.assertEqual(hashes, {p.name: digest(p.read_bytes()) for p in (self.run_dir / "review-v3").iterdir()})
