"""Preparação offline das linhas de base e variantes de destilação; sem treino/API."""

import argparse
import importlib.metadata
import json
import platform
import subprocess
import sys
from collections import Counter
from pathlib import Path

from .arithmetic_audit import audit_reasoning
from .dataset import digest, json_bytes, model_input, read_jsonl, require, verify_outputs, write_json, write_jsonl
from .evaluation import score_v3
from .experiment import ROOT, initial_messages, load_templates, now
from .metrics import QUERY_NAMES, parse_answer


VARIANTS = ("unfiltered", "answer_correct", "answer_and_graph_correct")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def source_hashes(root):
    paths = ["config/student-training.json", "config/node-aliases-v3.json", "config/experiment-plan.json",
             "data/processed/manifest.json", "prompts/causal_cot_original.txt", "prompts/causal_cot_final.txt"]
    paths += ["cladder_lab/" + name for name in ("distillation.py", "arithmetic_audit.py", "dataset.py", "experiment.py",
              "evaluation.py", "metrics.py", "graph_parser.py", "review_structural.py", "structural_metrics.py")]
    return {name: digest((root / name).read_bytes()) for name in paths}


def original_rationale(record):
    original = record["reasoning"]
    require(record["reasoning_available"] and isinstance(original, dict), "Explicação original ausente")
    require(set(original) == {"step0", "step1", "step2", "step3", "step4", "step5", "end"} and
            all(isinstance(v, str) for v in original.values()), "Formato de explicação original inesperado")
    # Preservar cada texto, inclusive campo vazio, sem reinterpretar fórmulas.
    return "\n".join([
        "Step 1) " + original["step0"] + "\n" + original["step1"],
        'Step 2) "' + QUERY_NAMES[record["query_type"]][0] + '"',
        "Step 3) " + original["step2"],
        "Step 4) " + original["step4"],
        "Step 5) " + original["step3"],
        "Step 6) " + original["step5"] + "\n" + original["end"],
    ])


def training_rows(record, rationale, final_text, source, templates):
    require(isinstance(rationale, str) and rationale.strip() and parse_answer(final_text) is not None,
            "Alvos de treino inválidos")
    initial = initial_messages(model_input(record), "causal_cot_original_six_steps", templates)
    metadata = {"question_id": record["question_id"], "group_id": record["group_id"],
                "input_sha256": record["input_sha256"], "source": source}
    return [
        {**metadata, "stage": "reasoning", "prompt": initial,
         "completion": [{"role": "assistant", "content": rationale}]},
        {**metadata, "stage": "final", "prompt": initial + [{"role": "assistant", "content": rationale},
                                                              {"role": "user", "content": templates["final"].strip()}],
         "completion": [{"role": "assistant", "content": final_text}]},
    ]


def teacher_variants(records, train_index, model, aliases, templates):
    variants = {name: [] for name in VARIANTS}
    audit, seen = [], set()
    for result in records:
        qid = result["question_id"]
        require(qid in train_index, "Saída do professor contém item fora do treino; piloto/validação/teste são proibidos")
        require(qid not in seen, "Questão duplicada nas saídas do professor")
        seen.add(qid)
        ref = train_index[qid]
        require(result["input_sha256"] == ref["input_sha256"], "Enunciado do professor difere do treino congelado")
        require(result["provider"] == model["provider"] and result["model"] == model["model"] and
                result["condition"] == "causal_cot_original_six_steps", "Professor ou condição incompatível")
        expected_job = f"{model['provider']}/causal_cot_original_six_steps/{qid}"
        require(result["job_id"] == expected_job, "Identificador da avaliação do professor incompatível")
        rationale, final = result.get("reasoning") or {}, result.get("final") or {}
        for output in (rationale, final):
            if output:
                require(output.get("model_returned") in model.get("response_model_ids", [model["model"]]),
                        "Modelo retornado incompatível com o professor")
        valid = bool(rationale.get("complete") and isinstance(rationale.get("text"), str) and rationale["text"].strip()
                     and final.get("complete") and parse_answer(final.get("text", "")) is not None)
        if not valid:
            audit.append({"question_id": qid, "eligible": False, "reason": "incomplete_or_invalid_output"})
            continue
        scored = score_v3(result, ref, aliases)
        rows = training_rows(ref, rationale["text"], final["text"], "teacher", templates)
        variants["unfiltered"] += rows
        if scored["correct"]:
            variants["answer_correct"] += rows
            if scored["graph"].get("correct") and scored["graph"].get("shd_reversal_cost_1") == 0:
                variants["answer_and_graph_correct"] += rows
        audit.append({"question_id": qid, "eligible": True, "answer_correct": scored["correct"],
                      "graph": scored["graph"], "teacher_answer": scored["answer"], "gold_answer": ref["answer"]})
    return variants, audit


def load_teacher_bundle(directory, root, train_index, templates):
    manifest = read_json(directory / "manifest.json")
    require(manifest["phase"] == "teacher_train", "Bundle deve ser de geração do professor no treino")
    require(manifest["dataset_manifest_sha256"] == digest((root / "data/processed/manifest.json").read_bytes()), "Outro dataset no bundle")
    for name in ("causal_cot_original.txt", "causal_cot_final.txt"):
        require(manifest["prompt_sha256"][name] == digest((root / "prompts" / name).read_bytes()), "Prompt do professor alterado")
    path = directory / "results.jsonl"
    require(manifest["results_sha256"] == digest(path.read_bytes()), "Saídas do professor alteradas")
    models = read_json(root / "config/experiment-plan.json")["large_model_candidates"]
    model = manifest["model"]
    require(model in models, "Professor não pertence aos candidatos do experimento")
    records = read_jsonl(path)
    require(records, "Bundle de professor vazio")
    variants, audit = teacher_variants(records, train_index, model,
                                     read_json(root / "config/node-aliases-v3.json"), templates)
    return variants, audit, {"manifest_sha256": digest((directory / "manifest.json").read_bytes()),
                             "results_sha256": manifest["results_sha256"], "model": model,
                             "provided_question_count": len(records), "selection_status": "Must be justified by completed stage 2; import does not select a teacher"}


def summarize_ids(ids, index):
    rows = [index[qid] for qid in ids]
    return {"questions": len(ids), "training_rows": 2 * len(ids),
            "groups": len({r["group_id"] for r in rows}),
            **{field: dict(sorted(Counter(str(r[field]) for r in rows).items()))
               for field in ("rung", "story_type", "query_type", "graph_id", "answer")}}


def prepare(root, output_dir, teacher_dir=None):
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    config = read_json(root / "config/student-training.json")
    require(tuple(config["teacher_variants"]) == VARIANTS, "Variantes incompatíveis")
    sources = source_hashes(root)
    teacher_hash = digest((teacher_dir / "manifest.json").read_bytes()) if teacher_dir else None
    if (output_dir / "manifest.json").exists():
        previous = verify(root, output_dir)
        require(previous["teacher_bundle_manifest_sha256"] == teacher_hash, "Usar diretório novo para incorporar outro bundle do professor")
        return previous
    require(not output_dir.exists() or not any(output_dir.iterdir()), "Diretório de preparação não está vazio")
    train = read_jsonl(root / "data/processed/train.jsonl")
    index, templates = {r["question_id"]: r for r in train}, load_templates(root)
    original, missing, audits = [], [], []
    for record in train:
        if not record["reasoning_available"]:
            missing.append(record["question_id"])
            continue
        original += training_rows(record, original_rationale(record), record["answer"].title(), "cladder_original", templates)
        audits.append({"question_id": record["question_id"], **audit_reasoning(record["reasoning"]),
                       "empty_reference_fields": [k for k, v in record["reasoning"].items() if not v.strip()]})
    variants, teacher_audit, provenance = {}, [], None
    if teacher_dir:
        variants, teacher_audit, provenance = load_teacher_bundle(teacher_dir, root, index, templates)
    # Todas as validações de entrada antecedem a criação de arquivos de treino.
    write_jsonl(output_dir / "original/train.jsonl", original)
    write_jsonl(output_dir / "original/arithmetic-audit.jsonl", audits)
    write_json(output_dir / "original/missing-explanation-ids.json", missing)
    write_jsonl(output_dir / "teacher-inputs.jsonl", [model_input(r) for r in train])
    ids = sorted({r["question_id"] for r in original})
    write_json(output_dir / "original/ids.json", ids)
    variant_summaries = {}
    for name, rows in variants.items():
        selected_ids = sorted({r["question_id"] for r in rows})
        write_jsonl(output_dir / f"teacher/{name}/train.jsonl", rows)
        write_json(output_dir / f"teacher/{name}/ids.json", selected_ids)
        variant_summaries[name] = summarize_ids(selected_ids, index)
    if teacher_dir:
        write_jsonl(output_dir / "teacher/filter-audit.jsonl", teacher_audit)
        common = sorted(set(ids) & {r["question_id"] for r in variants["answer_and_graph_correct"]})
        write_json(output_dir / "common-support-ids.json", common)
    outputs = {p.relative_to(output_dir).as_posix(): digest(p.read_bytes())
               for p in sorted(output_dir.rglob("*")) if p.is_file()}
    manifest = {"schema_version": 1, "phase": "student_data_preparation", "trained": False,
                "config": config, "source_sha256": sources, "outputs": outputs,
                "training_questions_available": len(train), "original": summarize_ids(ids, index),
                "missing_original_count": len(missing),
                "arithmetic_audit": {"literal_equalities_checked": sum(a["checked_literal_equalities"] for a in audits),
                                     "unsupported_equalities": sum(a["unsupported_equalities"] for a in audits),
                                     "questions_flagged": sum(bool(a["flags"]) for a in audits),
                                     "literal_mismatches": sum(len(a["flags"]) for a in audits),
                                     "questions_with_empty_fields": sum(bool(a["empty_reference_fields"]) for a in audits),
                                     "policy": "Candidates for review only; no target changed or excluded"},
                "teacher_status": "imported_not_trained" if teacher_dir else "pending_stage2_selection_and_training_rationales",
                "teacher_bundle_manifest_sha256": teacher_hash, "teacher_provenance": provenance,
                "teacher_variants": variant_summaries, "paid_api_calls": 0}
    write_json(output_dir / "manifest.json", manifest)
    return verify(root, output_dir)


def verify(root, output_dir):
    manifest = read_json(output_dir / "manifest.json")
    require(manifest["source_sha256"] == source_hashes(root), "Fontes da preparação foram alteradas")
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    for name, sha in manifest["outputs"].items():
        require(digest((output_dir / name).read_bytes()) == sha, f"Artefato de treino alterado: {name}")
    train = {r["question_id"]: r for r in read_jsonl(root / "data/processed/train.jsonl")}
    for path in output_dir.glob("**/train.jsonl"):
        rows = read_jsonl(path)
        seen = set()
        for row in rows:
            qid, stage = row["question_id"], row["stage"]
            require(qid in train and row["group_id"] == train[qid]["group_id"] and
                    row["input_sha256"] == train[qid]["input_sha256"], "Vazamento ou identidade incompatível no treino")
            require(stage in {"reasoning", "final"} and (qid, stage) not in seen, "Duplicação ou etapa inválida no treino")
            seen.add((qid, stage))
            require(len(row["completion"]) == 1 and row["completion"][0]["role"] == "assistant", "Alvo de treino inválido")
        require(len(seen) == 2 * len({qid for qid, _ in seen}), "Questão sem as duas etapas de supervisão")
    return manifest


def resources():
    packages = {}
    for name in ("torch", "transformers", "peft", "trl", "bitsandbytes", "datasets", "accelerate"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    try:
        output = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits"],
                                capture_output=True, text=True, timeout=15, check=True).stdout
        gpus = [{"name": parts[0].strip(), "memory_mib": int(parts[1]), "driver": parts[2].strip()}
                for line in output.splitlines() if len(parts := line.split(",")) == 3]
    except (OSError, subprocess.SubprocessError, ValueError):
        gpus = []
    return {"checked_at_utc": now(), "python": sys.version.split()[0], "platform": platform.system(),
            "gpus": gpus, "packages": packages, "training_executed": False,
            "limitations": ["Inventory only; package presence does not validate CUDA/quantization compatibility or memory fit.",
                            "No model weights downloaded; no CUDA workload or paid API call executed."]}


def main():
    parser = argparse.ArgumentParser(description="Preparar/validar dados do aluno ou inspecionar recursos, sem chamadas pagas")
    parser.add_argument("command", choices=("prepare", "verify", "resources"))
    parser.add_argument("--output-dir", type=Path, default=ROOT / "runs/student-data")
    parser.add_argument("--teacher-dir", type=Path)
    args = parser.parse_args()
    if args.command == "resources":
        result = resources()
        write_json(ROOT / "reports/student_resources.json", result)
    else:
        result = prepare(ROOT, args.output_dir, args.teacher_dir) if args.command == "prepare" else verify(ROOT, args.output_dir)
        write_json(ROOT / "reports/student_data_preparation.json", result)
        result = {k: v for k, v in result.items() if k not in {"outputs", "source_sha256", "config"}}
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
