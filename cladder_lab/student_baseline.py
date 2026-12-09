"""Aluno (Gemma 3 4B Instruct), sem ajuste ou com adaptador QLoRA, nas 900 questões de teste, com os prompts da etapa 2.

Mesmo protocolo dos modelos grandes: pergunta direta (32 tokens); CausalCoT original (4.096 tokens)
seguido, se o raciocínio terminar, da segunda mensagem pedindo só "Yes"/"No" (32 tokens).
Decodificação gulosa. Resposta que bate no limite conta como incompleta (erro), como na etapa 2.
A correção usa graph_reread.score_v4 (v3 + releitura v4 dos grafos ilegíveis) e metrics.summarize_scores.

    python -m cladder_lab.student_baseline run --output runs/student-base-4b
    python -m cladder_lab.student_baseline report --output runs/student-base-4b

Aluno treinado: --adapter aponta para o adapter/ de um treino completo (train_student). O adaptador
é aplicado sobre os pesos BF16 do modelo base, na mesma precisão da linha de base sem treino. O treino
usou o modelo base em NF4; essa diferença fica registrada no plano.

    python -m cladder_lab.student_baseline run --adapter runs/original-full/adapter --output runs/student-original-4b
    python -m cladder_lab.student_baseline report --output runs/student-original-4b

Backends: "hf" (padrão; transformers.generate em lotes fixos, merge PEFT do adaptador) e "vllm"
(lote contínuo; requer vLLM instalado à parte). Ambos usam o mesmo template de chat, decodificação
gulosa, limites de tokens e tokens de parada do generation_config do modelo base. Nos dois, o
adaptador é incorporado aos pesos BF16 (PEFT merge_and_unload); no vLLM, o modelo incorporado é salvo
em <output>/merged-model e carregado como um modelo comum, sem o suporte a LoRA do vLLM.

    python -m cladder_lab.student_baseline run --backend vllm --output runs/student-base-4b
"""

import argparse
import json
import os
import platform
import time
from pathlib import Path

from .dataset import digest, read_jsonl, require, write_json, write_jsonl
from .graph_reread import score_v4
from .experiment import ROOT, CONDITIONS, PROMPT_FILES, append_event, initial_messages, load_templates, now
from .metrics import summarize_scores

PROVIDER = "student_base"
LIMITS = {"direct": 32, "reasoning": 4096, "final": 32}


def base_snapshot(config):
    from huggingface_hub import snapshot_download
    return Path(snapshot_download(config["model"], revision=config["revision"], cache_dir=str(ROOT / ".cache/huggingface"),
                                  local_files_only=True))


def merged_model(config, adapter, destination):
    """Salva o modelo base BF16 com o adaptador incorporado; reaproveita uma cópia completa já salva."""
    import shutil
    done = destination / "merge.json"
    if done.is_file():
        return json.loads(done.read_text(encoding="utf-8"))
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM
    snapshot = base_snapshot(config)
    model = AutoModelForCausalLM.from_pretrained(str(snapshot), dtype=torch.bfloat16, use_safetensors=True)
    model = PeftModel.from_pretrained(model, str(adapter)).merge_and_unload()
    destination.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(destination), safe_serialization=True)
    for item in snapshot.iterdir():  # tokenizer, processador e template do modelo base, sem sobrescrever
        if item.is_file() and not item.name.endswith(".safetensors") and not (destination / item.name).exists():
            shutil.copyfile(item, destination / item.name)
    info = {"merged_model_path": str(destination), "merged_at_utc": now(),
            "merged_weights_sha256": {f.name: digest(f.read_bytes()) for f in sorted(destination.glob("*.safetensors"))}}
    write_json(done, info)
    return info


def adapter_info(adapter, backend="hf"):
    """Identifica o adaptador: provider, variante e hashes dos arquivos que definem os pesos."""
    require((adapter / "adapter_config.json").is_file() and (adapter / "adapter_model.safetensors").is_file(),
            "Adaptador incompleto: esperados adapter_config.json e adapter_model.safetensors")
    run_dir = adapter.parent
    variant = None
    if (run_dir / "plan.json").is_file():
        plan = json.loads((run_dir / "plan.json").read_text(encoding="utf-8"))
        require(plan.get("mode") == "full", "Avaliar somente adaptadores de treino completo, não do teste curto")
        variant = plan.get("variant")
        report = run_dir / "report.json"
        require(report.is_file() and json.loads(report.read_text(encoding="utf-8")).get("status") == "completed",
                "Treino do adaptador não concluído")
    require(variant, "plan.json do treino ausente; não é possível identificar a variante")
    return {"provider": f"student_{variant}", "variant": variant, "path": str(adapter),
            "adapter_config_sha256": digest((adapter / "adapter_config.json").read_bytes()),
            "adapter_model_sha256": digest((adapter / "adapter_model.safetensors").read_bytes()),
            "training_plan_sha256": digest((run_dir / "plan.json").read_bytes()),
            "inference": "PEFT merge_and_unload into BF16 base weights (training used NF4 base)"
                         + ("; merged model served by vLLM" if backend == "vllm" else "")}


def load_model(config, device, adapter=None):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    cache = str(ROOT / ".cache/huggingface")
    common = dict(revision=config["revision"], cache_dir=cache, local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(config["model"], **common)
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(config["model"], **common, use_safetensors=True,
                                                 dtype=torch.bfloat16, device_map={"": device}, attn_implementation="sdpa")
    if adapter is not None:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, str(adapter)).merge_and_unload()
    model.eval()
    return tokenizer, model


def generate(tokenizer, model, conversations, max_new_tokens, device):
    import torch
    batch = tokenizer.apply_chat_template(conversations, add_generation_prompt=True, return_tensors="pt",
                                          return_dict=True, padding=True).to(device)
    stops = set(model.generation_config.eos_token_id if isinstance(model.generation_config.eos_token_id, list)
                else [model.generation_config.eos_token_id])
    with torch.no_grad():
        out = model.generate(**batch, max_new_tokens=max_new_tokens, do_sample=False, top_p=None, top_k=None,
                             pad_token_id=tokenizer.pad_token_id)
    results = []
    for row in out[:, batch["input_ids"].shape[1]:].tolist():
        ended = next((i for i, token in enumerate(row) if token in stops), None)
        tokens = row if ended is None else row[:ended]
        results.append({"text": tokenizer.decode(tokens, skip_special_tokens=True), "complete": ended is not None,
                        "output_tokens": len(tokens), "finish": "stop" if ended is not None else "length"})
    return results


def vllm_options():
    """Opções extras do vLLM via CLADDER_VLLM_OPTIONS (JSON), ex.: {"enable_prefix_caching": false}.

    Diagnóstico de 08/12/2026: com o cache de prefixo padrão, o Gemma 3 no vLLM 0.11 muda o estilo das respostas
    conforme o lote, e o início das gerações deixa de bater com o transformers. Registradas no plan.json."""
    raw = os.environ.get("CLADDER_VLLM_OPTIONS")
    return json.loads(raw) if raw else {}


def vllm_generator(config, model_path):
    """Gerador com a mesma interface e saída de generate(), usando vLLM com lote contínuo."""
    from transformers import AutoTokenizer, GenerationConfig
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt
    snapshot = base_snapshot(config)  # tokenizer e paradas sempre do modelo base
    tokenizer = AutoTokenizer.from_pretrained(str(snapshot))
    eos = GenerationConfig.from_pretrained(str(snapshot)).eos_token_id
    stops = set(eos if isinstance(eos, list) else [eos])
    llm = LLM(model=str(model_path), tokenizer=str(snapshot), dtype="bfloat16", seed=config["seed"], max_model_len=8192,
              gpu_memory_utilization=0.88, limit_mm_per_prompt={"image": 0}, **vllm_options())

    def generate_batch(conversations, max_new_tokens):
        prompts = [TokensPrompt(prompt_token_ids=tokenizer.apply_chat_template(c, add_generation_prompt=True, tokenize=True))
                   for c in conversations]
        params = SamplingParams(temperature=0.0, max_tokens=max_new_tokens, stop_token_ids=sorted(stops),
                                skip_special_tokens=True, detokenize=False)
        results = []
        for out in llm.generate(prompts, params, use_tqdm=False):
            row = list(out.outputs[0].token_ids)
            ended = next((i for i, token in enumerate(row) if token in stops), None)
            tokens = row if ended is None else row[:ended]
            results.append({"text": tokenizer.decode(tokens, skip_special_tokens=True), "complete": ended is not None,
                            "output_tokens": len(tokens), "finish": "stop" if ended is not None else "length"})
        return results
    return generate_batch


def run(output, batch_size, device, limit, conditions=CONDITIONS, adapter=None, backend="hf", questions=None):
    """questions: JSONL alternativo com os campos do teste (ex.: perturbações da etapa 4); padrão, as 900 de teste."""
    import torch, transformers
    config = json.loads((ROOT / "config/student-local.json").read_text(encoding="utf-8"))
    templates = load_templates(ROOT)
    records = read_jsonl(Path(questions) if questions else ROOT / "data/processed/test.jsonl")
    require(questions or len(records) == 900, "Esperadas 900 questões de teste")
    inputs = {r["question_id"]: r for r in records}
    output.mkdir(parents=True, exist_ok=True)
    require(backend in {"hf", "vllm"}, "Backend inválido")
    info = adapter_info(adapter, backend) if adapter is not None else None
    model_path = None
    if backend == "vllm":
        model_path = base_snapshot(config)
        if info:
            info.update(merged_model(config, adapter, output / "merged-model"))
            model_path = output / "merged-model"
    provider = info["provider"] if info else PROVIDER
    vllm_version = None
    if backend == "vllm":
        import vllm
        vllm_version = vllm.__version__
        batch_size = 300  # bloco salvo em disco; o vLLM agenda os lotes internamente
    plan = {"phase": "student_adapter_test" if info else "student_base_test", "provider": provider, "adapter": info,
            "backend": backend, "vllm": vllm_version, "model": config["model"], "revision": config["revision"],
            "parameters": config["parameters"], "dtype": "bfloat16", "device": device, "decoding": "greedy",
            "max_new_tokens": LIMITS, "batch_size": batch_size, "padding_side": "left",
            "machine": platform.platform(), "python": platform.python_version(),
            "torch": torch.__version__, "transformers": transformers.__version__,
            "prompts_sha256": {n: digest((ROOT / "prompts" / f).read_bytes()) for n, f in PROMPT_FILES.items()},
            "test_ids_sha256": digest((ROOT / "data/processed/ids/test.json").read_bytes()),
            "code_sha256": digest(Path(__file__).read_bytes())}
    if backend == "vllm" and vllm_options():
        plan["vllm_options"] = vllm_options()
    if questions:
        plan["questions_sha256"] = digest(Path(questions).read_bytes())
    path = output / "plan.json"
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        require({k: v for k, v in previous.items() if k != "started_at_utc"} == plan, "Protocolo mudou desde o início da execução")
        plan = previous
    else:
        plan["started_at_utc"] = now()
        write_json(path, plan)
    done = {r["job_id"] for r in read_jsonl(output / "results.jsonl")} if (output / "results.jsonl").exists() else set()
    jobs = [{"job_id": f"{provider}/{c}/{qid}", "provider": provider, "condition": c, "question_id": qid}
            for c in CONDITIONS for qid in sorted(inputs)]
    pending = [j for j in jobs if j["job_id"] not in done and j["condition"] in conditions][:limit]
    if backend == "vllm":
        gen = vllm_generator(config, model_path)
    else:
        tokenizer, model = load_model(config, device, adapter)

        def gen(conversations, max_new_tokens):
            return generate(tokenizer, model, conversations, max_new_tokens, device)
    # Lotes de uma só condição, com enunciados de tamanho parecido (menos padding).
    pending.sort(key=lambda j: (j["condition"], len(initial_messages(inputs[j["question_id"]], j["condition"], templates)[0]["content"])))
    chunks = [[j for j in pending if j["condition"] == c] for c in conditions]
    chunks = [group[i:i + batch_size] for group in chunks for i in range(0, len(group), batch_size)]
    started, total, finished = time.time(), len(pending), 0
    for chunk in chunks:
        condition = chunk[0]["condition"]
        messages = [initial_messages(inputs[j["question_id"]], condition, templates) for j in chunk]
        t = time.time()
        first = gen(messages, LIMITS["direct" if condition == "direct" else "reasoning"])
        finals = [None] * len(chunk)
        if condition != "direct":
            ready = [i for i, f in enumerate(first) if f["complete"]]
            if ready:
                follow = [messages[i] + [{"role": "assistant", "content": first[i]["text"]},
                                         {"role": "user", "content": templates["final"].strip()}] for i in ready]
                for i, f in zip(ready, gen(follow, LIMITS["final"])):
                    finals[i] = f
        seconds = (time.time() - t) / len(chunk)
        for job, f1, f2 in zip(chunk, first, finals):
            result = {**job, "model": config["model"], "revision": config["revision"], "at_utc": now(),
                      "seconds_amortized": round(seconds, 3)}
            result.update(final=f1, reasoning=None) if condition == "direct" else result.update(final=f2, reasoning=f1)
            append_event(output / "results.jsonl", result)
        finished += len(chunk)
        rate = (time.time() - started) / finished
        print(f"{finished}/{total} {condition}; {rate:.1f} s/questão; restante ~{rate * (total - finished) / 60:.0f} min", flush=True)


def report(output):
    results = read_jsonl(output / "results.jsonl")
    providers = {r["provider"] for r in results}
    require(len(providers) == 1, "results.jsonl deve conter um único provider")
    provider = providers.pop()
    references = {r["question_id"]: r for r in read_jsonl(ROOT / "data/processed/test.jsonl")}
    aliases = json.loads((ROOT / "config/node-aliases-v3.json").read_text(encoding="utf-8"))
    scores = [score_v4(r, references[r["question_id"]], aliases) for r in results]
    groups = {}
    for condition in CONDITIONS:
        selected = [s for s in scores if s["condition"] == condition]
        summary = summarize_scores(selected, 900, condition != "direct")
        if condition != "direct":
            graphs = [s["graph"] for s in selected if s["graph"]["status"] == "scored"]
            summary["graph_correct_count"] = sum(g["correct"] for g in graphs)
            summary["finish_length"] = sum(not (r["reasoning"] or {}).get("complete") for r in results if r["condition"] == condition)
        groups[f"{provider}/{condition}"] = summary
    answers = [r["answer"] for r in references.values()]
    baselines = {"always_yes": answers.count("yes") / len(answers), "always_no": answers.count("no") / len(answers),
                 "random_expected": 0.5}
    write_jsonl(output / "scores.jsonl", scores)
    out = {"evaluations_completed": len(results), "evaluations_planned": 1800, "groups": groups, "no_model_baselines": baselines,
           "gpu_seconds_amortized": round(sum(r["seconds_amortized"] for r in results), 1)}
    write_json(output / "report.json", out)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["run", "report"])
    parser.add_argument("--output", type=Path, default=ROOT / "runs/student-base-4b")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--condition", choices=CONDITIONS, action="append")
    parser.add_argument("--adapter", type=Path, help="adapter/ de um treino completo; omitir para o aluno sem treino")
    parser.add_argument("--backend", choices=["hf", "vllm"], default="hf")
    args = parser.parse_args()
    if args.command == "run":
        run(args.output, args.batch_size, args.device, args.limit, tuple(args.condition or CONDITIONS), args.adapter,
            args.backend)
    else:
        print(json.dumps({k: v for k, v in report(args.output).items()}, indent=1)[:3000])


if __name__ == "__main__":
    main()
