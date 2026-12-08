import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from collections import Counter

from cladder_lab.train_student import (drop_overlength, encode_example, nested_question_order, run, smoke_indices,
                                        subsample_questions, validate_resume)


class FakeTokenizer:
    def apply_chat_template(self, messages, tokenize, add_generation_prompt):
        output = []
        for message in messages:
            output += [1 if message["role"] == "user" else 2]
            output += [ord(c) for c in message["content"]] + [3]
        if add_generation_prompt:
            output += [2]
        return output


class StudentMaskTests(unittest.TestCase):
    def test_only_completion_is_supervised_and_eos_is_retained(self):
        row = {"question_id": 1, "stage": "reasoning", "prompt": [{"role": "user", "content": "Q"}],
               "completion": [{"role": "assistant", "content": "Yes"}]}
        encoded = encode_example(row, FakeTokenizer(), 100)
        self.assertEqual(encoded["labels"], [-100] * 4 + [ord(c) for c in "Yes"] + [3])
        self.assertEqual(encoded["attention_mask"], [1] * len(encoded["input_ids"]))

    def test_previous_rationale_in_final_prompt_is_not_supervised_twice(self):
        row = {"question_id": 1, "stage": "final", "prompt": [
                {"role": "user", "content": "Question"}, {"role": "assistant", "content": "Rationale"},
                {"role": "user", "content": "Yes or No?"}], "completion": [{"role": "assistant", "content": "No"}]}
        encoded = encode_example(row, FakeTokenizer(), 100)
        self.assertEqual([v for v in encoded["labels"] if v != -100], [ord("N"), ord("o"), 3])

    def test_overlength_or_changed_chat_prefix_is_rejected_without_truncation(self):
        row = {"question_id": 1, "stage": "reasoning", "prompt": [{"role": "user", "content": "Long question"}],
               "completion": [{"role": "assistant", "content": "Long rationale"}]}
        with self.assertRaisesRegex(ValueError, "excede max_length"):
            encode_example(row, FakeTokenizer(), 10)
        self.assertIsNone(encode_example(row, FakeTokenizer(), 10, allow_overlength=True))
        class BadTokenizer(FakeTokenizer):
            def apply_chat_template(self, messages, tokenize, add_generation_prompt):
                values = super().apply_chat_template(messages, tokenize, add_generation_prompt)
                return values + [999] if add_generation_prompt else values
        with self.assertRaisesRegex(ValueError, "prefixo"):
            encode_example(row, BadTokenizer(), 100)

    def test_overlength_teacher_question_is_dropped_with_both_stages(self):
        rows = [{"question_id": 1, "stage": "reasoning"}, {"question_id": 1, "stage": "final"},
                {"question_id": 2, "stage": "reasoning"}, {"question_id": 2, "stage": "final"}]
        encoded = [None, {"input_ids": [1]}, {"input_ids": [2]}, {"input_ids": [3]}]
        kept, kept_encoded, excluded = drop_overlength(rows, encoded)
        self.assertEqual(excluded, [1])
        self.assertEqual([(r["question_id"], r["stage"]) for r in kept], [(2, "reasoning"), (2, "final")])
        self.assertEqual(kept_encoded, [{"input_ids": [2]}, {"input_ids": [3]}])

    def test_nested_order_is_deterministic_nested_and_stratified(self):
        records = [{"question_id": i, "rung": 1 + i % 3, "story_type": ("commonsense", "nonsense", "anticommonsense")[i % 9 // 3]}
                   for i in range(900)]
        order = nested_question_order(records, 42)
        self.assertEqual(order, nested_question_order(list(reversed(records)), 42))
        self.assertNotEqual(order, nested_question_order(records, 7))
        self.assertEqual(sorted(order), list(range(900)))
        strata = {r["question_id"]: (r["rung"], r["story_type"]) for r in records}
        for n in (90, 450):
            counts = Counter(strata[q] for q in order[:n])
            self.assertEqual(set(counts.values()), {n // 9})

    def test_subsample_keeps_both_stages_of_first_eligible_questions(self):
        rows = [{"question_id": q, "stage": st} for q in (1, 2, 3, 4) for st in ("reasoning", "final")]
        encoded = [{"input_ids": [i]} for i in range(len(rows))]
        kept, kept_encoded, chosen = subsample_questions(rows, encoded, [9, 3, 1, 4, 2], 2)
        self.assertEqual(chosen, [1, 3])
        self.assertEqual([(r["question_id"], r["stage"]) for r in kept],
                         [(1, "reasoning"), (1, "final"), (3, "reasoning"), (3, "final")])
        self.assertEqual(kept_encoded, [{"input_ids": [0]}, {"input_ids": [1]}, {"input_ids": [4]}, {"input_ids": [5]}])
        with self.assertRaisesRegex(ValueError, "elegíveis"):
            subsample_questions(rows, encoded, [1, 2, 3, 4], 5)
        with self.assertRaisesRegex(ValueError, "fora da ordem"):
            subsample_questions(rows, encoded, [1, 2, 3], 2)

    def test_smoke_tests_longest_examples_of_both_stages(self):
        rows = [{"question_id": 1, "stage": "reasoning"}, {"question_id": 1, "stage": "final"},
                {"question_id": 2, "stage": "reasoning"}, {"question_id": 2, "stage": "final"}]
        encoded = [{"input_ids": list(range(length))} for length in (20, 30, 10, 40)]
        self.assertEqual(smoke_indices(rows, encoded, 1), [0, 3])

    def test_resume_rejects_different_protocol_or_external_checkpoint(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "run"
            checkpoint = directory / "checkpoints/checkpoint-50"
            checkpoint.mkdir(parents=True)
            (checkpoint / "trainer_state.json").write_text("{}")
            keys = ("mode", "variant", "student", "training_data_manifest_sha256", "training_file_sha256",
                    "code_sha256", "tokenizer_chat_template_sha256", "selected_examples")
            plan = {key: key for key in keys}
            validate_resume(checkpoint, directory, plan, plan)
            with self.assertRaisesRegex(ValueError, "Retomada incompatível"):
                validate_resume(checkpoint, directory, plan, {**plan, "code_sha256": "changed"})
            with self.assertRaisesRegex(ValueError, "pertencer"):
                validate_resume(checkpoint, directory / "other-run", plan, plan)

    def test_training_lock_prevents_second_writer_and_is_released(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary) / "run"
            lock = directory.with_name("run.run.lock")
            lock.write_text("other-process")
            with patch("cladder_lab.train_student.train_once", return_value={"fixture": True}) as train:
                with self.assertRaises(FileExistsError):
                    run(Path(temporary), Path(temporary), "original", directory, "full")
                train.assert_not_called()
                self.assertEqual(lock.read_text(), "other-process")
                lock.unlink()
                self.assertEqual(run(Path(temporary), Path(temporary), "original", directory, "full"), {"fixture": True})
                self.assertFalse(lock.exists())


if __name__ == "__main__":
    unittest.main()
