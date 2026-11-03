import copy
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from cladder_lab.arithmetic_audit import audit_reasoning, numeric_value
from cladder_lab.dataset import digest, read_jsonl, write_json, write_jsonl
from cladder_lab.distillation import (load_teacher_bundle, original_rationale, prepare, teacher_variants,
                                     training_rows, verify)
from cladder_lab.experiment import load_templates

ROOT = Path(__file__).resolve().parents[1]
MODEL = json.loads((ROOT / "config/experiment-plan.json").read_text())["large_model_candidates"][0]


def reference(qid=1):
    return {"question_id": qid, "input_sha256": f"fixture-{qid}", "group_id": "training-group",
            "background": "Cause and effect each affect outcome.", "given_info": "P(cause)=0.8", "question": "Is cause likely?",
            "canonical_mapping": {"X": "cause", "Y": "effect", "V1": "outcome"}, "gold_graph": "X->V1,Y->V1",
            "answer": "yes", "rung": 1, "story_type": "commonsense", "query_type": "marginal", "graph_id": "collider",
            "reasoning_available": True, "reasoning": {"step0": "Let X = cause; Y = effect; V1 = outcome.",
                "step1": "X->V1,Y->V1", "step2": "P(X)", "step3": "P(X)", "step4": "P(X)=0.8",
                "step5": "0.8 - 0.5 = 0.3", "end": "0.3 > 0"}}


def output(record, answer="Yes", graph="cause -> outcome, effect -> outcome", complete=True):
    return {"question_id": record["question_id"], "input_sha256": record["input_sha256"],
            "provider": MODEL["provider"], "model": MODEL["model"], "condition": "causal_cot_original_six_steps",
            "job_id": f"openai/causal_cot_original_six_steps/{record['question_id']}",
            "reasoning": {"complete": complete, "text": f"Step 1) {graph}\nStep 2) marginal probability",
                          "model_returned": MODEL["model"]},
            "final": {"complete": True, "text": answer, "model_returned": MODEL["model"]}}


class ArithmeticAuditTests(unittest.TestCase):
    def test_exact_arithmetic_and_rounding(self):
        result = audit_reasoning({"step5": "0.1 + 0.2 = 0.3\n1/3 = 0.33\n(2 - 1) * -0.5 = -0.5"})
        self.assertEqual(result["checked_literal_equalities"], 3)
        self.assertFalse(result["flags"])

    def test_inconsistent_numeric_equality_is_flagged_without_repair(self):
        reasoning = {"step5": "0.74 * (0.86 - 0.41) + 0.24 * (0.54 - 0.08) = 0.32"}
        before = copy.deepcopy(reasoning)
        audit = audit_reasoning(reasoning)
        self.assertEqual(len(audit["flags"]), 1)
        self.assertEqual(audit["flags"][0]["computed_exact"], "2217/5000")
        self.assertEqual(reasoning, before)

    def test_symbolic_statements_and_unsafe_expressions_are_not_evaluated(self):
        result = audit_reasoning({"step5": "P(Y|do(X)) = 0.3\n1 / 0 = 0\n2**999 = 1\n__import__('os').system('echo unsafe') = 1"})
        self.assertEqual(result["checked_literal_equalities"], 0)
        self.assertEqual(result["unsupported_equalities"], 4)
        self.assertFalse(result["flags"])
        with self.assertRaises(ValueError):
            numeric_value("__import__('os')")


class DistillationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = load_templates(ROOT)
        cls.aliases = json.loads((ROOT / "config/node-aliases-v3.json").read_text())

    def test_original_mapping_respects_six_steps_and_preserves_math(self):
        record = reference()
        record["reasoning"]["step5"] = "1 + 1 = 3"
        record["reasoning"]["step4"] = ""
        rationale = original_rationale(record)
        self.assertIn("Step 3) P(X)", rationale)
        self.assertIn("Step 4) \n", rationale)
        self.assertIn("Step 6) 1 + 1 = 3", rationale)
        self.assertIn('Step 2) "marginal probability"', rationale)
        self.assertIn(record["reasoning"]["step0"], rationale)

    def test_two_stage_supervision_matches_inference_and_no_reference_in_question(self):
        record = reference()
        record["reasoning"]["step5"] = "SECRET_REFERENCE"
        rows = training_rows(record, original_rationale(record), "Yes", "cladder_original", self.templates)
        self.assertEqual([r["stage"] for r in rows], ["reasoning", "final"])
        self.assertEqual([m["role"] for m in rows[1]["prompt"]], ["user", "assistant", "user"])
        self.assertNotIn("SECRET_REFERENCE", rows[0]["prompt"][0]["content"])
        self.assertEqual(rows[0]["completion"][0], rows[1]["prompt"][1])
        self.assertEqual(rows[1]["completion"][0]["content"], "Yes")

    def test_filters_preserve_wrong_answers_and_reject_wrong_graph_even_with_sid_zero(self):
        records = [reference(i) for i in range(1, 6)]
        results = [output(records[0]), output(records[1], answer="No"),
                   output(records[2], graph="cause -> outcome, effect -> outcome, cause -> effect"),
                   output(records[3], graph="unresolved -> names"), output(records[4], complete=False)]
        variants, audit = teacher_variants(results, {r["question_id"]: r for r in records}, MODEL, self.aliases, self.templates)
        self.assertEqual({r["question_id"] for r in variants["unfiltered"]}, {1, 2, 3, 4})
        self.assertEqual({r["question_id"] for r in variants["answer_correct"]}, {1, 3, 4})
        self.assertEqual({r["question_id"] for r in variants["answer_and_graph_correct"]}, {1})
        wrong = next(r for r in variants["unfiltered"] if r["question_id"] == 2 and r["stage"] == "final")
        self.assertEqual(wrong["completion"][0]["content"], "No")
        self.assertEqual(audit[2]["graph"]["sid"], 0)
        self.assertEqual(audit[2]["graph"]["shd_reversal_cost_1"], 1)
        self.assertFalse(audit[4]["eligible"])

    def test_validation_items_duplicates_and_changed_inputs_are_rejected(self):
        ref = reference()
        result = output(ref)
        with self.assertRaisesRegex(ValueError, "fora do treino"):
            teacher_variants([result], {}, MODEL, self.aliases, self.templates)
        with self.assertRaisesRegex(ValueError, "duplicada"):
            teacher_variants([result, result], {1: ref}, MODEL, self.aliases, self.templates)
        changed = {**result, "input_sha256": "changed"}
        with self.assertRaisesRegex(ValueError, "Enunciado"):
            teacher_variants([changed], {1: ref}, MODEL, self.aliases, self.templates)

    def test_different_teacher_models_and_invalid_final_answers_are_not_mixed(self):
        ref, result = reference(), output(reference())
        result["reasoning"]["model_returned"] = "other-model"
        with self.assertRaisesRegex(ValueError, "Modelo retornado"):
            teacher_variants([result], {1: ref}, MODEL, self.aliases, self.templates)
        variants, audit = teacher_variants([output(ref, "Maybe")], {1: ref}, MODEL, self.aliases, self.templates)
        self.assertFalse(any(variants.values()))
        self.assertFalse(audit[0]["eligible"])


@unittest.skipUnless((ROOT / "data/processed/train.jsonl").exists(), "Executar prepare para obter dados")
class PreparationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.directory = Path(cls.temp.name)
        cls.prepared = cls.directory / "original"
        cls.manifest = prepare(ROOT, cls.prepared)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_real_counts_no_fabricated_teacher_and_input_allowlist(self):
        self.assertEqual(self.manifest["training_questions_available"], 4779)
        self.assertEqual(self.manifest["original"]["questions"], 4568)
        self.assertEqual(self.manifest["original"]["training_rows"], 9136)
        self.assertEqual(self.manifest["missing_original_count"], 211)
        self.assertFalse(self.manifest["teacher_variants"])
        self.assertFalse((self.prepared / "teacher").exists())
        inputs = read_jsonl(self.prepared / "teacher-inputs.jsonl")
        self.assertTrue(all(set(r) == {"question_id", "background", "given_info", "question"} for r in inputs))
        heldout = {r["question_id"] for split in ("validation", "test", "reserved")
                   for r in read_jsonl(ROOT / f"data/processed/{split}.jsonl")}
        self.assertFalse(heldout & {r["question_id"] for r in inputs})

    def test_outputs_are_reproducible_and_mutation_is_rejected(self):
        self.assertEqual(prepare(ROOT, self.prepared), self.manifest)
        second = self.directory / "repeated"
        self.assertEqual(prepare(ROOT, second), self.manifest)
        path = second / "original/train.jsonl"
        with path.open("a", encoding="utf-8") as stream:
            stream.write("{}\n")
        with self.assertRaisesRegex(ValueError, "Artefato de treino alterado"):
            verify(ROOT, second)

    def test_bundle_import_checks_provenance_and_exports_real_variants(self):
        directory = self.directory / "teacher-bundle"
        records = read_jsonl(ROOT / "data/processed/train.jsonl")
        ref = records[0]
        # Simulated training example only; never written into the repository's actual runs.
        result = output(ref, ref["answer"].title(), graph="unresolved -> names")
        write_jsonl(directory / "results.jsonl", [result])
        manifest = {"phase": "teacher_train", "model": MODEL,
                    "dataset_manifest_sha256": digest((ROOT / "data/processed/manifest.json").read_bytes()),
                    "prompt_sha256": {name: digest((ROOT / "prompts" / name).read_bytes())
                                      for name in ("causal_cot_original.txt", "causal_cot_final.txt")},
                    "results_sha256": digest((directory / "results.jsonl").read_bytes())}
        write_json(directory / "manifest.json", manifest)
        prepared = prepare(ROOT, self.directory / "with-teacher", directory)
        self.assertEqual(prepared["teacher_variants"]["unfiltered"]["questions"], 1)
        self.assertEqual(prepared["teacher_variants"]["answer_correct"]["questions"], 1)
        self.assertEqual(prepared["teacher_variants"]["answer_and_graph_correct"]["questions"], 0)
        manifest["phase"] = "validation_pilot"
        write_json(directory / "manifest.json", manifest)
        with self.assertRaisesRegex(ValueError, "geração do professor no treino"):
            load_teacher_bundle(directory, ROOT, {ref["question_id"]: ref}, load_templates(ROOT))


if __name__ == "__main__":
    unittest.main()
