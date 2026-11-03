import json
import shutil
import tempfile
import unittest
from pathlib import Path

from cladder_lab.bootstrap import contained_path, restore
from cladder_lab.dataset import digest
from cladder_lab.experiment import load_plan


ROOT = Path(__file__).resolve().parents[1]


class PathTests(unittest.TestCase):
    def test_manifest_cannot_escape_destination(self):
        with tempfile.TemporaryDirectory() as temporary:
            with self.assertRaisesRegex(ValueError, "fora do diretório"):
                contained_path(Path(temporary), "../outside.json")


@unittest.skipUnless((ROOT / "data/raw/cladder-v1.zip").exists(), "Fontes locais necessárias para integração offline")
class BootstrapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="cladder-bootstrap-test-")
        cls.root = Path(cls.temp.name)
        for folder in ("cladder_lab", "config", "prompts", "runs/pilot"):
            shutil.copytree(ROOT / folder, cls.root / folder)
        for name in ("data/processed/manifest.json", "data/raw/cladder-v1.zip", "data/raw/full_v1.5_default.csv"):
            destination = cls.root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)
        cls.manifest_bytes = (cls.root / "data/processed/manifest.json").read_bytes()
        cls.result = restore(cls.root, offline=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_clone_restores_exact_bytes_without_changing_historical_manifest(self):
        self.assertEqual(self.result["status"], "restored")
        self.assertEqual((self.root / "data/processed/manifest.json").read_bytes(), self.manifest_bytes)
        self.assertTrue(self.result["validation"]["passed"])
        plan, _ = load_plan(self.root, self.root / "runs/pilot")
        self.assertEqual(len(plan["question_ids"]), 36)
        self.assertFalse((self.root / "data/processed/.bootstrap.lock").exists())

    def test_second_run_is_idempotent_and_does_not_download(self):
        before = digest((self.root / "data/processed/train.jsonl").read_bytes())
        self.assertEqual(restore(self.root, offline=True)["status"], "already_ready")
        self.assertEqual(before, digest((self.root / "data/processed/train.jsonl").read_bytes()))

    def test_divergent_local_file_is_not_overwritten(self):
        path = self.root / "data/processed/inputs/test.jsonl"
        original = path.read_bytes()
        try:
            path.write_bytes(b"changed locally\n")
            with self.assertRaisesRegex(ValueError, "não será sobrescrito"):
                restore(self.root, offline=True)
            self.assertEqual(path.read_bytes(), b"changed locally\n")
        finally:
            path.write_bytes(original)
