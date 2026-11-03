"""Testar o conteúdo publicável da árvore de trabalho em uma cópia limpa.

Usa arquivos rastreados e novos não ignorados, sem copiar .git, fontes locais,
ambientes, pesos ou execuções não consolidadas. Não publica nada no GitHub.
"""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-sources", action="store_true", help="Copiar somente as duas fontes oficiais já verificadas, sem rede")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/repository-review/result.json")
    args = parser.parse_args()
    listed = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
                            cwd=ROOT, check=True, capture_output=True).stdout.decode("utf-8")
    names = sorted({name for name in listed.split("\0") if name})
    results = []
    with tempfile.TemporaryDirectory(prefix="cladder-clean-clone-") as temporary:
        clone = Path(temporary)
        for name in names:
            destination = (clone / name).resolve()
            if not destination.is_relative_to(clone.resolve()):
                raise ValueError("Caminho fora da cópia limpa")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, destination)
        before = {name: sha(clone / name) for name in names}
        if args.offline_sources:
            sources = json.loads((ROOT / "config/dataset.json").read_text(encoding="utf-8"))["sources"]
            for spec in sources.values():
                source = ROOT / "data/raw" / spec["filename"]
                if sha(source) != spec["sha256"]:
                    raise ValueError("Fonte offline divergente")
                destination = clone / "data/raw" / spec["filename"]
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
        commands = [
            ["-m", "cladder_lab.bootstrap"] + (["--offline"] if args.offline_sources else []),
            ["-m", "cladder_lab", "verify"],
            ["-m", "cladder_lab.experiment", "report"],
            ["-m", "cladder_lab.review_graphs"],
            ["-m", "cladder_lab.review_structural"],
            ["-m", "cladder_lab.evaluation", "plan"],
            ["-m", "cladder_lab.evaluation", "report"],
            ["-m", "cladder_lab.distillation", "prepare"],
            ["-m", "cladder_lab.distillation", "verify"],
            ["-m", "unittest", "discover", "-v"],
        ]
        for command in commands:
            print("Checking: python " + " ".join(command), flush=True)
            start = time.monotonic()
            completed = subprocess.run([sys.executable, "-X", "utf8", *command], cwd=clone,
                                       capture_output=True, text=True, encoding="utf-8", timeout=600)
            results.append({"command": "python " + " ".join(command), "exit_code": completed.returncode,
                            "seconds": round(time.monotonic() - start, 3),
                            "output_tail": (completed.stdout + completed.stderr)[-1400:]})
            if completed.returncode:
                print(results[-1]["output_tail"], flush=True)
                break
        changed = [name for name in names if sha(clone / name) != before[name]]
        test_report = json.loads((clone / "runs/test/report.json").read_text(encoding="utf-8")) if (clone / "runs/test/report.json").exists() else {}
        summary = {"checked_on": time.strftime("%Y-%m-%d"), "python": platform.python_version(),
                   "platform": platform.system(), "method": "Clean export of git-tracked and unignored working-tree files; not a checkout of unpublished GitHub content",
                   "files_exported": len(names), "offline_sources": args.offline_sources,
                   "passed": len(results) == len(commands) and all(r["exit_code"] == 0 for r in results) and not changed,
                   "changed_versioned_or_publishable_files": changed, "commands": results,
                   "test_api_calls": test_report.get("calls_started"),
                   "test_budget_authorization_created": (clone / "runs/test/authorization.json").exists(),
                   "gpu_training_started": False,
                   "expected_skip": "Private XLSX attachment absent in a normal clone"}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: summary[key] for key in ("passed", "python", "files_exported", "changed_versioned_or_publishable_files", "test_api_calls")}, indent=2))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
