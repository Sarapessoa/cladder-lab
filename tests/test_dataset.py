import csv
import io
import json
import random
import tempfile
import unittest
from pathlib import Path

from cladder_lab.dataset import (
    STRATA, deduplicate, fetch_source, load_records, model_input, prepare,
    proportional_sample, read_jsonl, reasoning_available, validate_config,
    validate_graph, validate_splits, verify_outputs,
)


ROOT = Path(__file__).resolve().parents[1]


class UnitTests(unittest.TestCase):
    def test_nan_lines_are_absent_and_zero_is_not_missing(self):
        for value in (None, "", "nan\nnan\nnan", {}, {"step1": "nan"}):
            self.assertFalse(reasoning_available(value))
        self.assertTrue(reasoning_available("0"))
        self.assertTrue(reasoning_available({"step1": "X->Y"}))

    def test_graph_requires_dag_and_known_nodes(self):
        mapping = {"X": "treatment", "Y": "outcome"}
        self.assertEqual(validate_graph("X -> Y", mapping), "X->Y")
        for graph in ("X->Y,Y->X", "X->V1", "X->Y,X->Y", "X=>Y"):
            with self.assertRaises(ValueError):
                validate_graph(graph, mapping)

    def test_graph_preserves_unobserved_nodes_and_official_labels(self):
        mapping = {"X": "treatment", "Y": "outcome", "V1": "unobserved factor", "V3": "mediator"}
        self.assertEqual(validate_graph("V1->X,X->V3,V1->Y,V3->Y", mapping),
                         "V1->X,V1->Y,V3->Y,X->V3")

    def test_input_allowlist_excludes_answers_and_metadata(self):
        row = dict(question_id=1, background="world", given_info="P(X)=0.5", question="why?",
                   answer="yes", gold_graph="X->Y", meta={"rung": 2}, reasoning={"end": "yes"},
                   mapping_details="X=treatment; Y=outcome")
        self.assertEqual(set(model_input(row)), {"question_id", "background", "given_info", "question"})
        self.assertEqual(set(model_input(row, True)) - set(model_input(row)), {"mapping_details"})

    def test_proportional_sampling_keeps_rare_queries_without_replacement(self):
        rows = [{"query_type": "common", "question_id": i} for i in range(99)]
        rows.append({"query_type": "rare", "question_id": 99})
        result = proportional_sample(rows, 20, random.Random(42))
        self.assertEqual(len({row["question_id"] for row in result}), 20)
        self.assertIn("rare", {row["query_type"] for row in result})

    def test_duplicate_conflicting_answers_are_rejected(self):
        row = dict(question_id=1, input_sha256="same", answer="yes", rung=1, story_type="commonsense",
                   query_type="marginal", group_id="group", gold_graph="X->Y",
                   canonical_mapping={"X": "x", "Y": "y"}, question_property="easy")
        other = {**row, "question_id": 2, "answer": "no"}
        with self.assertRaisesRegex(ValueError, "answer divergente"):
            deduplicate([row, other])
        other.update(answer="yes", question_property="hard")
        rows, aliases = deduplicate([other, row])
        self.assertEqual(rows[0]["question_id"], 1)
        self.assertEqual(aliases[0]["source_question_ids"], [1, 2])
        self.assertEqual(aliases[0]["source_question_properties"], ["easy", "hard"])

    def test_cached_source_hash_mismatch_fails_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.csv"
            path.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "SHA-256 divergente"):
                fetch_source({"filename": path.name, "sha256": "wrong"}, Path(directory), offline=True)
            self.assertEqual(path.read_bytes(), b"modified")

    def test_invalid_split_configuration_fails(self):
        config = json.loads((ROOT / "config/dataset.json").read_text())
        config["validation_group_fraction"] = 0.9
        with self.assertRaises(ValueError):
            validate_config(config)


@unittest.skipUnless((ROOT / "data/raw/cladder-v1.zip").exists(), "Execute prepare para obter as fontes")
class IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temp.name)
        cls.config_path = ROOT / "config/dataset.json"
        cls.config = json.loads(cls.config_path.read_text())
        cls.output = cls.directory / "first"
        cls.result = prepare(cls.config_path, ROOT / "data/raw", cls.output, cls.directory / "reports1", True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_frozen_dataset_counts_and_full_coverage(self):
        self.assertTrue(self.result["passed"])
        self.assertEqual(self.result["test_items"], 900)
        self.assertEqual(self.result["validation_items"], 180)
        records = read_jsonl(self.output / "all.jsonl")
        self.assertEqual(len(records), 8917)
        self.assertEqual(sum(len(row["source_question_ids"]) for row in records), 10112)
        source_ids = [qid for row in records for qid in row["source_question_ids"]]
        self.assertEqual(len(set(source_ids)), 10112)
        for name in ("test", "validation", "train"):
            rows = read_jsonl(self.output / f"{name}.jsonl")
            self.assertEqual(len({row["query_type"] for row in rows}), 10)
            self.assertEqual(len({row["graph_id"] for row in rows}), 10)
            self.assertEqual({(row["rung"], row["story_type"]) for row in rows}, set(STRATA))

    def test_second_execution_is_byte_identical_including_reports(self):
        second = self.directory / "second"
        prepare(self.config_path, ROOT / "data/raw", second, self.directory / "reports2", True)
        for first in self.output.rglob("*"):
            if first.is_file():
                self.assertEqual(first.read_bytes(), (second / first.relative_to(self.output)).read_bytes(), first.name)
        for first in (self.directory / "reports1").iterdir():
            self.assertEqual(first.read_bytes(), (self.directory / "reports2" / first.name).read_bytes())

    def test_join_rejects_same_id_with_different_prompt(self):
        raw = (ROOT / "data/raw/full_v1.5_default.csv").read_text(encoding="utf-8-sig")
        reader = csv.DictReader(io.StringIO(raw))
        rows = list(reader)
        rows[0]["prompt"] = "unrelated question"
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerows(rows)
        with self.assertRaisesRegex(ValueError, "Enunciado divergente"):
            load_records(stream.getvalue().encode(), (ROOT / "data/raw/cladder-v1.zip").read_bytes(), self.config["sources"]["archive"])

    def test_group_leakage_is_rejected_even_with_distinct_question_ids(self):
        splits = {name: read_jsonl(self.output / f"{name}.jsonl") for name in ("train", "validation", "test")}
        splits["test"][0]["group_id"] = splits["train"][0]["group_id"]
        assignment = json.loads((self.output / "group_assignments.json").read_text())
        with self.assertRaisesRegex(ValueError, "Vazamento.*group_id"):
            validate_splits(splits, read_jsonl(self.output / "reserved.jsonl"),
                            read_jsonl(self.output / "all.jsonl"), self.config, assignment)

    def test_verifier_detects_modified_export(self):
        path = self.output / "inputs/test.jsonl"
        original = path.read_bytes()
        try:
            path.write_bytes(original + b"{}\n")
            with self.assertRaisesRegex(ValueError, "Artefato alterado"):
                verify_outputs(self.output, self.config_path)
        finally:
            path.write_bytes(original)

    @unittest.skipUnless((ROOT / "data/raw/provided/cladder_data_set.xlsx").exists(), "Anexos locais ausentes")
    def test_provided_workbook_matches_source_and_exposes_missing_reasoning(self):
        from cladder_lab.audit import audit_provided
        result = audit_provided(self.config_path, ROOT / "data/raw", self.directory / "provided-report")
        self.assertTrue(result["xlsx"]["exact_match_with_official_csv"])
        self.assertEqual(result["xlsx"]["reasoning_missing"], 1580)
        self.assertEqual(result["xlsx"]["unique_prompts"], 8917)
        self.assertEqual(result["previous_900"]["same_prompt_among_overlapping_ids"], 0)


if __name__ == "__main__":
    unittest.main()
