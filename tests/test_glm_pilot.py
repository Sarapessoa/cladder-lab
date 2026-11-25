import shutil
import tempfile
import unittest
from pathlib import Path

from cladder_lab.dataset import read_jsonl
from cladder_lab.glm_pilot import authorize, plan_glm_pilot, report, run
from tests.test_experiment import fixture_response

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless((ROOT / "data/processed/validation.jsonl").exists(), "Dados preparados necessários")
class GlmPilotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        for directory in ("config", "prompts", "cladder_lab", "data/processed"):
            shutil.copytree(ROOT / directory, self.root / directory)
        (self.root / "runs/pilot").mkdir(parents=True)
        shutil.copy2(ROOT / "runs/pilot/plan.json", self.root / "runs/pilot/plan.json")
        self.directory = self.root / "runs/glm-pilot"
        self.calls = []

    def tearDown(self):
        self.temp.cleanup()

    def transport(self, model, payload, key, timeout):
        self.calls.append(payload)
        guidance = "Guidance:" in payload["messages"][-1]["content"]
        response = fixture_response(model, "Step 1) unknown -> unknown\nStep 2) marginal probability" if guidance else "Yes")
        response["choices"][0]["message"]["reasoning_content"] = "hidden"
        return response, {}

    def test_validation_only_budgeted_and_resumable(self):
        plan = plan_glm_pilot(self.root, self.directory)
        self.assertEqual(len(plan["jobs"]), 72)
        self.assertEqual(plan["models"][0]["model"], "glm-5.3")
        with self.assertRaises(FileNotFoundError):
            run(self.root, self.directory, "fixture", self.transport)
        self.assertFalse(self.calls)
        authorize(self.directory, plan, "5", "UNIT TEST ONLY")
        first = run(self.root, self.directory, "fixture", self.transport)
        self.assertEqual(first["completed"], 72)
        self.assertEqual(len(self.calls), 108)
        self.assertEqual(self.calls[0]["reasoning_effort"], "low")
        run(self.root, self.directory, "fixture", self.transport)
        self.assertEqual(len(self.calls), 108)
        output = report(self.root, self.directory)
        self.assertEqual(output["evaluations_completed"], 72)
        self.assertEqual(output["usage_by_stage"]["direct"]["mean_hidden_reasoning_chars"], 6)
        self.assertNotIn("fixture", (self.directory / "calls.jsonl").read_text().replace("fixture-zai", ""))
        self.assertEqual(len(read_jsonl(self.directory / "results.jsonl")), 72)


if __name__ == "__main__":
    unittest.main()
