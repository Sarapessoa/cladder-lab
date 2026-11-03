"""Restaurar os dados de um clone sem substituir o manifesto histórico congelado."""

import argparse
import json
import os
import platform
import shutil
import tempfile
from pathlib import Path

from .dataset import digest, prepare, require, verify_outputs, write_json


ROOT = Path(__file__).resolve().parents[1]


def contained_path(directory, relative):
    path = (directory / relative).resolve()
    require(path.is_relative_to(directory.resolve()), "Caminho fora do diretório de dados")
    return path


def restore(root, offline=False):
    processed = root / "data/processed"
    reference_path = processed / "manifest.json"
    require(reference_path.is_file(), "Manifesto de referência ausente; obter a versão versionada no repositório")
    reference_bytes = reference_path.read_bytes()
    reference = json.loads(reference_bytes)
    config_path = root / "config/dataset.json"
    require(digest(config_path.read_bytes()) == reference["config_sha256"], "Configuração difere do manifesto de referência")
    for name, sha in reference["implementation_sha256"].items():
        path = contained_path(root / "cladder_lab", name)
        require(digest(path.read_bytes()) == sha, f"Gerador congelado alterado: {name}; revisar antes de reproduzir")
    missing = []
    for name, sha in reference["outputs"].items():
        path = contained_path(processed, name)
        if path.exists():
            require(digest(path.read_bytes()) == sha, f"Artefato local divergente: {name}; não será sobrescrito")
        else:
            missing.append(name)
    lock = processed / ".bootstrap.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()))
        if missing:
            # O gerador legado registra Python e todos os módulos presentes. Seu
            # manifesto temporário não substitui o manifesto do experimento.
            with tempfile.TemporaryDirectory(prefix="cladder-bootstrap-") as temporary:
                staging = Path(temporary)
                prepare(config_path, root / "data/raw", staging / "processed", staging / "reports", offline)
                generated = json.loads((staging / "processed/manifest.json").read_text(encoding="utf-8"))
                require(generated["outputs"] == reference["outputs"], "A regeneração não reproduziu exatamente os artefatos congelados")
                for name in missing:
                    destination = contained_path(processed, name)
                    require(not destination.exists(), f"Arquivo apareceu durante preparação: {name}")
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(staging / "processed" / name, destination)
        require(reference_path.read_bytes() == reference_bytes, "Manifesto de referência foi alterado")
        validation = verify_outputs(processed, config_path)
        result = {"status": "restored" if missing else "already_ready", "python_used": platform.python_version(),
                  "reference_python_version": reference["python_version"], "reference_manifest_sha256": digest(reference_bytes),
                  "restored_files": missing, "validation": validation,
                  "paid_api_calls": 0, "training_started": False}
        write_json(root / "runs/setup/receipt.json", result)
        return result
    finally:
        lock.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Reproduzir dados de um clone mantendo o manifesto e o piloto congelados")
    parser.add_argument("--offline", action="store_true", help="Usar somente fontes já baixadas em data/raw")
    args = parser.parse_args()
    print(json.dumps(restore(ROOT, args.offline), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
