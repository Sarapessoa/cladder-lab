"""QLoRA local com supervisão somente na conclusão e teste curto separado do treino."""

import argparse
import importlib.metadata
import json
import math
import os
import random
import time
from pathlib import Path

from .dataset import digest, read_jsonl, require, write_json
from .distillation import verify
from .experiment import ROOT, append_event, now


def encode_example(row, tokenizer, max_length, allow_overlength=False):
    prefix = tokenizer.apply_chat_template(row["prompt"], tokenize=True, add_generation_prompt=True)
    full = tokenizer.apply_chat_template(row["prompt"] + row["completion"], tokenize=True, add_generation_prompt=False)
    require(full[:len(prefix)] == prefix, "Template/tokenização não preservou o prefixo do prompt")
    require(len(full) > len(prefix), "Exemplo sem tokens supervisionados")
    if len(full) > max_length:
        require(allow_overlength, f"Exemplo {row['question_id']}/{row['stage']} excede max_length; não truncar silenciosamente")
        return None
    return {"input_ids": full, "attention_mask": [1] * len(full),
            "labels": [-100] * len(prefix) + full[len(prefix):]}


def drop_overlength(rows, encoded):
    """Remove a questão inteira (raciocínio e resposta final) quando qualquer etapa excede max_length."""
    excluded = sorted({row["question_id"] for row, e in zip(rows, encoded) if e is None})
    keep = [i for i, row in enumerate(rows) if row["question_id"] not in excluded]
    return [rows[i] for i in keep], [encoded[i] for i in keep], excluded


def nested_question_order(records, seed):
    """Ordem fixa das questões de treino: os n primeiros, para qualquer n, ficam proporcionais a degrau × tipo de história.

    Subconjuntos tirados como prefixos dessa ordem são aninhados (500 ⊂ 1.500 ⊂ 2.500) e, entre variantes,
    compartilham o máximo de questões possível."""
    strata = {}
    for record in sorted(records, key=lambda r: r["question_id"]):
        strata.setdefault((str(record["rung"]), record["story_type"]), []).append(record["question_id"])
    for key, ids in strata.items():
        random.Random(f"{seed}:{key[0]}:{key[1]}").shuffle(ids)
    taken, order = dict.fromkeys(strata, 0), []
    for _ in range(sum(map(len, strata.values()))):
        key = min((k for k in strata if taken[k] < len(strata[k])), key=lambda k: ((taken[k] + 1) / len(strata[k]), k))
        order.append(strata[key][taken[key]])
        taken[key] += 1
    return order


def subsample_questions(rows, encoded, order, max_questions):
    """Mantém as duas etapas das primeiras `max_questions` questões elegíveis na ordem aninhada."""
    available = {row["question_id"] for row in rows}
    require(available <= set(order), "Questão de treino fora da ordem de amostragem")
    chosen = [qid for qid in order if qid in available][:max_questions]
    require(len(chosen) == max_questions, f"Variante tem {len(available)} questões elegíveis; pedido: {max_questions}")
    keep = set(chosen)
    indices = [i for i, row in enumerate(rows) if row["question_id"] in keep]
    return [rows[i] for i in indices], [encoded[i] for i in indices], sorted(chosen)


def smoke_indices(rows, encoded, count_per_stage):
    indices = []
    for stage in ("reasoning", "final"):
        candidates = [i for i, row in enumerate(rows) if row["stage"] == stage]
        candidates.sort(key=lambda i: (-len(encoded[i]["input_ids"]), rows[i]["question_id"]))
        require(len(candidates) >= count_per_stage, "Dados insuficientes para testar ambas as etapas")
        indices.extend(candidates[:count_per_stage])
    return indices


def validate_resume(checkpoint, output_dir, previous, current):
    require(checkpoint.resolve().is_relative_to(output_dir.resolve()) and
            (checkpoint / "trainer_state.json").is_file(), "Checkpoint deve pertencer ao diretório desta execução")
    for key in ("mode", "variant", "student", "training_data_manifest_sha256", "training_file_sha256",
                "code_sha256", "tokenizer_chat_template_sha256", "selected_examples"):
        require(previous[key] == current[key], f"Retomada incompatível: {key}")


def run(root, data_dir, variant, output_dir, mode, resume=None, max_questions=None):
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    lock = output_dir.with_name(output_dir.name + ".run.lock")
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()))
        return train_once(root, data_dir, variant, output_dir, mode, resume, max_questions)
    finally:
        lock.unlink(missing_ok=True)


def train_once(root, data_dir, variant, output_dir, mode, resume=None, max_questions=None):
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    config = json.loads((root / "config/student-local.json").read_text(encoding="utf-8"))
    require(mode in {"smoke", "full"}, "Modo inválido")
    require(max_questions is None or (mode == "full" and max_questions > 0), "Subamostra exige treino completo e tamanho positivo")
    for name, expected in config["libraries"].items():
        require(importlib.metadata.version(name) == expected, f"Versão inesperada de {name}; usar o ambiente fixado")
    manifest = verify(root, data_dir)
    relative = "original/train.jsonl" if variant == "original" else f"teacher/{variant}/train.jsonl"
    require(relative in manifest["outputs"], "Variante ainda não preparada; não usar dados fictícios")
    rows = read_jsonl(data_dir / relative)
    require(rows, "Variante sem exemplos elegíveis")
    if resume is None:
        require(not output_dir.exists() or not any(output_dir.iterdir()), "Diretório de treino não está vazio; preservar execução anterior")
    else:
        require(mode == "full" and (output_dir / "plan.json").is_file(), "Retomada exige treino completo planejado")

    import torch
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig,
                              DataCollatorForSeq2Seq, Trainer, TrainerCallback, TrainingArguments, set_seed)

    require(torch.cuda.is_available(), "CUDA indisponível; não iniciar treino na CPU por engano")
    require(config["precision"] == "bfloat16" and torch.cuda.is_bf16_supported(), "O protocolo local exige BF16 suportado pela GPU")
    set_seed(config["seed"])
    started_at = now()
    cache = str(root / ".cache/huggingface")
    tokenizer = AutoTokenizer.from_pretrained(config["model"], revision=config["revision"], cache_dir=cache,
                                               trust_remote_code=False)
    tokenizer.padding_side = "right"
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    print(f"Tokenizando {len(rows)} exemplos sem truncamento...", flush=True)
    # Racionais do professor não têm limite de tamanho garantido; os do CLadder original continuam estritos.
    encoded = [encode_example(row, tokenizer, config["max_length"], variant != "original") for row in rows]
    rows, encoded, excluded = drop_overlength(rows, encoded)
    require(rows, "Variante sem exemplos dentro de max_length")
    if excluded:
        print(f"Excluídas por exceder {config['max_length']} tokens: questões {excluded}", flush=True)
    subsample = None
    if max_questions is not None:
        order = nested_question_order(read_jsonl(root / "data/processed/train.jsonl"), config["seed"])
        available_questions = len({row["question_id"] for row in rows})
        rows, encoded, chosen = subsample_questions(rows, encoded, order, max_questions)
        subsample = {"strategy": "nested_prefix_stratified_by_rung_and_story_type", "seed": config["seed"],
                     "eligible_questions": available_questions, "questions": len(chosen),
                     "question_ids_sha256": digest(json.dumps(chosen).encode())}
        print(f"Subamostra aninhada: {len(chosen)} de {available_questions} questões elegíveis.", flush=True)
    indices = smoke_indices(rows, encoded, config["smoke_examples_per_stage"]) if mode == "smoke" else list(range(len(rows)))
    selected = [encoded[i] for i in indices]
    total_tokens = sum(len(row["input_ids"]) for row in encoded)
    plan = {"mode": mode, "is_scientific_result": False, "variant": variant, "started_at_utc": started_at,
            "student": config, "training_data_manifest_sha256": digest((data_dir / "manifest.json").read_bytes()),
            "training_file_sha256": manifest["outputs"][relative], "code_sha256": digest(Path(__file__).read_bytes()),
            "tokenizer_chat_template_sha256": digest(tokenizer.chat_template.encode()),
            "available_rows": len(rows), "selected_rows": len(selected),
            "excluded_over_max_length_question_ids": excluded, "max_questions": max_questions, "subsample": subsample,
            "selected_examples": [{"question_id": rows[i]["question_id"], "stage": rows[i]["stage"]} for i in indices],
            "max_observed_tokens": max(len(e["input_ids"]) for e in encoded), "total_training_tokens": total_tokens,
            "gpu": torch.cuda.get_device_name(0), "cuda_version": torch.version.cuda,
            "api_calls": 0, "loss_mask": "Prompt and padding labels are -100; only the assistant completion contributes"}
    if resume is None:
        write_json(output_dir / "plan.json", plan)
        (output_dir / "source.py").write_bytes(Path(__file__).read_bytes())
    else:
        previous = json.loads((output_dir / "plan.json").read_text(encoding="utf-8"))
        validate_resume(resume, output_dir, previous, plan)
        plan = previous
    append_event(output_dir / "sessions.jsonl", {"started_at_utc": started_at, "resume": str(resume) if resume else None})
    print(f"Maior sequência: {plan['max_observed_tokens']} tokens. Carregando modelo em NF4...", flush=True)
    quantization = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                      bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    try:
        model = AutoModelForCausalLM.from_pretrained(config["model"], revision=config["revision"], cache_dir=cache,
                    trust_remote_code=False, use_safetensors=True, quantization_config=quantization,
                    device_map={"": 0}, dtype=torch.bfloat16, attn_implementation="sdpa")
        model.config.use_cache = False
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True,
                                                gradient_checkpointing_kwargs={"use_reentrant": False})
        model = get_peft_model(model, LoraConfig(r=config["rank"], lora_alpha=config["alpha"],
                    lora_dropout=config["dropout"], target_modules=config["target_modules"], bias="none", task_type="CAUSAL_LM"))
        trainable = {name: param.detach().cpu().clone() for name, param in model.named_parameters() if param.requires_grad}
        require(trainable, "Nenhum parâmetro treinável")

        class FiniteLoss(TrainerCallback):
            def on_log(self, args, state, control, logs=None, **kwargs):
                for name in ("loss", "grad_norm", "train_loss"):
                    if name in (logs or {}):
                        require(math.isfinite(float(logs[name])), f"{name} não finito; interromper e revisar")

        arguments = TrainingArguments(output_dir=str(output_dir / "checkpoints"),
            per_device_train_batch_size=1,
            gradient_accumulation_steps=1 if mode == "smoke" else config["gradient_accumulation_steps"],
            learning_rate=config["learning_rate"], num_train_epochs=config["num_train_epochs"],
            max_steps=config["smoke_steps"] if mode == "smoke" else -1,
            gradient_checkpointing=True, gradient_checkpointing_kwargs={"use_reentrant": False},
            fp16=False, bf16=True, optim="adamw_torch", lr_scheduler_type="constant",
            logging_steps=1, logging_nan_inf_filter=False,
            save_strategy="no" if mode == "smoke" else "steps", save_steps=50, save_total_limit=2,
            report_to="none", push_to_hub=False, dataloader_num_workers=0, dataloader_pin_memory=False,
            seed=config["seed"], data_seed=config["seed"], remove_unused_columns=False,
            disable_tqdm=True, label_names=["labels"])
        trainer = Trainer(model=model, args=arguments, train_dataset=selected, processing_class=tokenizer,
            data_collator=DataCollatorForSeq2Seq(tokenizer=tokenizer, padding=True, label_pad_token_id=-100),
            callbacks=[FiniteLoss()])
        torch.cuda.reset_peak_memory_stats()
        begin = time.monotonic()
        print(f"Iniciando {mode}: {len(selected)} exemplos na GPU local.", flush=True)
        trained = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
        elapsed = time.monotonic() - begin
        changes = [float((param.detach().cpu() - trainable[name]).abs().max()) for name, param in model.named_parameters() if name in trainable]
        require(max(changes) > 0 and math.isfinite(float(trained.metrics["train_loss"])), "Treino sem atualização válida de pesos")
        trainer.save_model(str(output_dir / "adapter"))
        tokenizer.save_pretrained(output_dir / "adapter")
        report = {"status": "completed", "mode": mode, "is_scientific_result": False,
                  "note": "Smoke validates execution only; full training still requires held-out evaluation for scientific conclusions.",
                  "started_at_utc": started_at, "finished_at_utc": now(), "optimizer_steps": trainer.state.global_step,
                  "resumed_from": str(resume) if resume else None,
                  "gpu": plan["gpu"], "training_seconds": elapsed, "gpu_training_hours": elapsed / 3600,
                  "peak_allocated_mib": torch.cuda.max_memory_allocated() / 2**20,
                  "peak_reserved_mib": torch.cuda.max_memory_reserved() / 2**20,
                  "trainable_parameters": sum(p.numel() for p in trainable.values()),
                  "max_adapter_parameter_change": max(changes), "metrics": trained.metrics,
                  "max_observed_tokens": plan["max_observed_tokens"], "selected_rows": len(selected),
                  "api_calls": 0}
        if mode == "smoke":
            tokens_processed = sum(len(e["input_ids"]) for e in selected)
            report["rough_full_epoch_hours"] = elapsed * total_tokens / tokens_processed / 3600
            report["time_estimate_limit"] = "Rough token scaling from eight long examples; batch accumulation, thermal limits and optimizer overhead differ."
        write_json(output_dir / "report.json", report)
        write_json(output_dir / "training-log.json", trainer.state.log_history)
        return report
    except Exception as error:
        failure = {"at_utc": now(), "kind": type(error).__name__, "message": str(error),
                   "api_calls": 0, "is_scientific_result": False}
        write_json(output_dir / "failure.json", failure)
        append_event(output_dir / "failures.jsonl", failure)
        raise


def main():
    parser = argparse.ArgumentParser(description="Treino QLoRA local: smoke é teste técnico; full treina uma variante preparada")
    parser.add_argument("--mode", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "runs/student-data")
    parser.add_argument("--variant", choices=("original", "unfiltered", "answer_correct", "answer_and_graph_correct"), default="original")
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--resume", type=Path, help="Checkpoint desta execução completa, com protocolo inalterado")
    parser.add_argument("--max-questions", type=int, help="Treinar só as N primeiras questões da ordem aninhada e estratificada")
    args = parser.parse_args()
    destination = args.output_dir or ROOT / "runs" / ("student-" + args.mode)
    print(json.dumps(run(ROOT, args.data_dir, args.variant, destination, args.mode, args.resume, args.max_questions), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
