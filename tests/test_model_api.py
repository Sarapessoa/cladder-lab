import json
import unittest
from pathlib import Path

from cladder_lab.model_api import build_payload, normalize_response
from tests.test_experiment import fixture_response

ROOT = Path(__file__).resolve().parents[1]


class ZaiProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models = {m["provider"]: m for m in json.loads((ROOT / "config/models.json").read_text())["large_models"]}
        cls.prices = json.loads((ROOT / "config/evaluation.json").read_text())["pricing_usd_per_million"]
        cls.glm = cls.models["zai"]

    def test_payload_uses_lowest_reasoning_effort_without_sampling(self):
        payload = build_payload(self.glm, [{"role": "user", "content": "Question"}], 32)
        self.assertEqual(payload, {"model": "glm-5.3", "messages": [{"role": "user", "content": "Question"}],
                                   "temperature": 0, "do_sample": False, "thinking": {"type": "enabled"},
                                   "reasoning_effort": "low", "max_tokens": 32, "stream": False})
        for change in ({"thinking": {"type": "disabled"}}, {"reasoning_effort": "max"}):
            with self.assertRaisesRegex(ValueError, "low"):
                build_payload({**self.glm, **change}, [{"role": "user", "content": "Q"}], 32)
        with self.assertRaisesRegex(ValueError, "amostragem"):
            build_payload({**self.glm, "do_sample": True}, [{"role": "user", "content": "Q"}], 32)

    def test_deepseek_is_delegated_unchanged(self):
        payload = build_payload(self.models["deepseek"], [{"role": "user", "content": "Q"}], 32)
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertEqual(payload["reasoning_effort"], "none")

    def test_cached_tokens_are_priced_separately(self):
        raw = fixture_response(self.glm, input_tokens=1000, output_tokens=100)
        raw["usage"]["prompt_tokens_details"]["cached_tokens"] = 400
        output = normalize_response("zai", raw, self.prices["zai"])
        # 600 * 1.40 + 400 * 0.26 + 100 * 4.40 = 1384 micro-USD
        self.assertEqual(output["estimated_cost_micro_usd"], 1384)
        self.assertTrue(output["complete"])
        self.assertEqual(output["model_returned"], "glm-5.3")

    def test_hidden_reasoning_is_kept_apart_from_answer(self):
        raw = fixture_response(self.glm, text="Yes")
        raw["choices"][0]["message"]["reasoning_content"] = "internal thinking"
        output = normalize_response("zai", raw, self.prices["zai"])
        self.assertEqual(output["text"], "Yes")
        self.assertEqual(output["hidden_reasoning"], "internal thinking")
        # Limite atingido ainda no raciocínio: sem resposta visível, não é completa.
        raw = fixture_response(self.glm, text="", complete=False)
        raw["choices"][0]["message"]["reasoning_content"] = "cut"
        self.assertFalse(normalize_response("zai", raw, self.prices["zai"])["complete"])

    def test_leaked_template_tokens_are_removed_from_visible_text(self):
        output = normalize_response("zai", fixture_response(self.glm, text="No<|assistant|>"), self.prices["zai"])
        self.assertEqual(output["text"], "No")
        self.assertEqual(output["removed_special_tokens"], 1)
        self.assertTrue(output["complete"])

    def test_sensitive_stop_is_refusal(self):
        raw = fixture_response(self.glm)
        raw["choices"][0]["finish_reason"] = "sensitive"
        output = normalize_response("zai", raw, self.prices["zai"])
        self.assertTrue(output["refusal"])
        self.assertFalse(output["complete"])
        self.assertFalse(normalize_response("zai", fixture_response(self.glm, complete=False), self.prices["zai"])["complete"])

    def test_missing_usage_is_not_free(self):
        with self.assertRaisesRegex(ValueError, "sem usage"):
            normalize_response("zai", {}, self.prices["zai"])


if __name__ == "__main__":
    unittest.main()
