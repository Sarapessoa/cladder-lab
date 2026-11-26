"""Aluno sem ajuste (Gemma 3 4B Instruct) nas 900 questões de teste, com os prompts da etapa 2.

Mesmo protocolo dos modelos grandes: pergunta direta (32 tokens); CausalCoT original (4.096 tokens)
seguido, se o raciocínio terminar, da segunda mensagem pedindo só "Yes"/"No" (32 tokens).
Decodificação gulosa. Resposta que bate no limite conta como incompleta (erro), como na etapa 2.
A correção usa evaluation.score_v3 e metrics.summarize_scores sem alterações.

    python -m cladder_lab.student_baseline run --output runs/student-base-4b
    python -m cladder_lab.student_baseline report --output runs/student-base-4b
"""

import argparse
import json
import platform
import time
from pathlib import Path

from .dataset import digest, read_jsonl, require, write_json, write_jsonl
from .evaluation import score_v3
from .experiment import ROOT, CONDITIONS, PROMPT_FILES, append_event, initial_messages, load_templates, now
from .metrics import summarize_scores

PROVIDER = "student_base"
LIMITS = {"direct": 32, "reasoning": 4096, "final": 32}


def load_model(config, device):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    cache = str(ROOT / ".cache/huggingface")
    common = dict(revision=config["revision"], cache_dir=cache, local_files_only=True, trust_remote_code=False)
    tokenizer = AutoTokenizer.from_pretrained(config["model"], **common)
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(config["model"], **common, use_safetensors=True,
                                                 dtype=torch.bfloat16, device_map={"": device}, attn_implementation="sdpa")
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


def run(output, batch_size, device, limit, conditions=CONDITIONS):
    import torch, transformers
    config = json.loads((ROOT / "config/student-local.json").read_text(encoding="utf-8"))
    templates = load_templates(ROOT)
    records = read_jsonl(ROOT / "data/processed/test.jsonl")
    require(len(records) == 900, "Esperadas 900 questões de teste")
    inputs = {r["question_id"]: r for r in records}
    output.mkdir(parents=True, exist_ok=True)
    plan = {"phase": "student_base_test", "model": config["model"], "revision": config["revision"],
            "parameters": config["parameters"], "dtype": "bfloat16", "device": device, "decoding": "greedy",
            "max_new_tokens": LIMITS, "batch_size": batch_size, "padding_side": "left",
            "machine": platform.platform(), "python": platform.python_version(),
            "torch": torch.__version__, "transformers": transformers.__version__,
            "prompts_sha256": {n: digest((ROOT / "prompts" / f).read_bytes()) for n, f in PROMPT_FILES.items()},
            "test_ids_sha256": digest((ROOT / "data/processed/ids/test.json").read_bytes()),
            "code_sha256": digest(Path(__file__).read_bytes())}
    path = output / "plan.json"
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        require({k: v for k, v in previous.items() if k != "started_at_utc"} == plan, "Protocolo mudou desde o início da execução")
        plan = previous
    else:
        plan["started_at_utc"] = now()
        write_json(path, plan)
    done = {r["job_id"] for r in read_jsonl(output / "results.jsonl")} if (output / "results.jsonl").exists() else set()
    jobs = [{"job_id": f"{PROVIDER}/{c}/{qid}", "provider": PROVIDER, "condition": c, "question_id": qid}
            for c in CONDITIONS for qid in sorted(inputs)]
    pending = [j for j in jobs if j["job_id"] not in done and j["condition"] in conditions][:limit]
    tokenizer, model = load_model(config, device)
    # Lotes de uma só condição, com enunciados de tamanho parecido (menos padding).
    pending.sort(key=lambda j: (j["condition"], len(initial_messages(inputs[j["question_id"]], j["condition"], templates)[0]["content"])))
    chunks = [[j for j in pending if j["condition"] == c] for c in conditions]
    chunks = [group[i:i + batch_size] for group in chunks for i in range(0, len(group), batch_size)]
    started, total, finished = time.time(), len(pending), 0
    for chunk in chunks:
        condition = chunk[0]["condition"]
        messages = [initial_messages(inputs[j["question_id"]], condition, templates) for j in chunk]
        t = time.time()
        first = generate(tokenizer, model, messages, LIMITS["direct" if condition == "direct" else "reasoning"], device)
        finals = [None] * len(chunk)
        if condition != "direct":
            ready = [i for i, f in enumerate(first) if f["complete"]]
            if ready:
                follow = [messages[i] + [{"role": "assistant", "content": first[i]["text"]},
                                         {"role": "user", "content": templates["final"].strip()}] for i in ready]
                for i, f in zip(ready, generate(tokenizer, model, follow, LIMITS["final"], device)):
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
    references = {r["question_id"]: r for r in read_jsonl(ROOT / "data/processed/test.jsonl")}
    aliases = json.loads((ROOT / "config/node-aliases-v3.json").read_text(encoding="utf-8"))
    scores = [score_v3(r, references[r["question_id"]], aliases) for r in results]
    groups = {}
    for condition in CONDITIONS:
        selected = [s for s in scores if s["condition"] == condition]
        summary = summarize_scores(selected, 900, condition != "direct")
        if condition != "direct":
            graphs = [s["graph"] for s in selected if s["graph"]["status"] == "scored"]
            summary["graph_correct_count"] = sum(g["correct"] for g in graphs)
            summary["finish_length"] = sum(not (r["reasoning"] or {}).get("complete") for r in results if r["condition"] == condition)
        groups[f"{PROVIDER}/{condition}"] = summary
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
    args = parser.parse_args()
    if args.command == "run":
        run(args.output, args.batch_size, args.device, args.limit, tuple(args.condition or CONDITIONS))
    else:
        print(json.dumps({k: v for k, v in report(args.output).items()}, indent=1)[:3000])


if __name__ == "__main__":
    main()
