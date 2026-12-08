"""Piloto curto do GLM-5.3 na validação, antes do teste.

Usa as mesmas 36 questões do piloto original (GPT-5.4 + DeepSeek), as duas condições
de prompt e o mesmo controle de custo da avaliação. Não usa itens do teste.
"""

import argparse
import json
import os
from collections import Counter
from pathlib import Path

from .dataset import digest, json_bytes, model_input, read_jsonl, require, write_json
from .evaluation import output_limits, score_v3
from .execution import CallLedger
from .experiment import CONDITIONS, ROOT, append_event, initial_messages, ledger_state, load_templates, now, read_key
from .metrics import summarize_scores
from .model_api import normalize_response
from .providers import money_micro, usd

PROVIDER = "zai"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def plan_glm_pilot(root, run_dir):
    if (run_dir / "plan.json").exists():
        return load_plan(root, run_dir)
    require(not run_dir.exists() or not any(run_dir.iterdir()), "Diretório do piloto GLM não está vazio")
    settings = read_json(root / "config/evaluation.json")
    model = next(m for m in read_json(root / settings["models_config"])["large_models"] if m["provider"] == PROVIDER)
    question_ids = read_json(root / "runs/pilot/plan.json")["question_ids"]
    validation = {r["question_id"]: r for r in read_jsonl(root / "data/processed/validation.jsonl")}
    require(set(question_ids) <= set(validation), "Piloto GLM deve usar somente validação")
    jobs = [{"job_id": f"{PROVIDER}/{c}/{q}", "provider": PROVIDER, "condition": c, "question_id": q}
            for q in question_ids for c in CONDITIONS]
    plan = {"schema_version": 1, "phase": "glm_validation_pilot",
            "settings": {**settings, "providers": [PROVIDER]}, "models": [model],
            "question_ids": question_ids, "jobs": jobs, "max_api_calls": len(question_ids) * 3,
            "inputs_sha256": digest(json_bytes([model_input(validation[q]) for q in question_ids])),
            "model_api_sha256": digest((root / "cladder_lab/model_api.py").read_bytes())}
    plan["plan_sha256"] = digest(json_bytes(plan))
    write_json(run_dir / "plan.json", plan)
    return plan


def load_plan(root, run_dir, check_adapter=True):
    plan = read_json(run_dir / "plan.json")
    require(plan["phase"] == "glm_validation_pilot", "Plano de outra fase")
    require(digest(json_bytes({k: v for k, v in plan.items() if k != "plan_sha256"})) == plan["plan_sha256"], "Plano alterado")
    if check_adapter:
        require(plan["model_api_sha256"] == digest((root / "cladder_lab/model_api.py").read_bytes()), "Adaptador mudou desde o plano")
    return plan


def authorize(run_dir, plan, budget_usd, note):
    path = run_dir / "authorization.json"
    requested = {"plan_sha256": plan["plan_sha256"], "budget_usd": usd(money_micro(budget_usd)), "user_instruction": note.strip()}
    require(bool(requested["user_instruction"]), "Registrar a instrução do usuário")
    if path.exists():
        previous = read_json(path)
        require(all(previous[k] == v for k, v in requested.items()), "Já existe outra autorização; não alterar o teto silenciosamente")
        return previous
    require(not (run_dir / "calls.jsonl").exists(), "Não criar autorização retroativa")
    write_json(path, {**requested, "recorded_at_utc": now()})
    return read_json(path)


def run(root, run_dir, key, transport=None):
    plan = load_plan(root, run_dir)
    budget = read_json(run_dir / "authorization.json")
    require(budget["plan_sha256"] == plan["plan_sha256"], "Autorização pertence a outro plano")
    require(key.strip(), "ZAI_API_KEY ausente")
    validation = {r["question_id"]: r for r in read_jsonl(root / "data/processed/validation.jsonl")}
    lock = run_dir / "run.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()))
        ledger = CallLedger(run_dir, plan, budget, **({"transport": transport} if transport else {}))
        path = run_dir / "results.jsonl"
        done = {r["job_id"] for r in read_jsonl(path)} if path.exists() else set()
        model, templates = plan["models"][0], load_templates(root)
        limits = output_limits(plan["settings"], PROVIDER)
        for job in plan["jobs"]:
            if job["job_id"] in done:
                continue
            messages = initial_messages(model_input(validation[job["question_id"]]), job["condition"], templates)
            stage = "direct" if job["condition"] == "direct" else "reasoning"
            first = ledger.call(model, job["job_id"] + "/" + stage, messages, limits[stage], key)
            result = {**job, "plan_sha256": plan["plan_sha256"], "at_utc": now(), "model": model["model"]}
            if job["condition"] == "direct":
                result.update(final=first, reasoning=None)
            elif not first["complete"]:
                result.update(final=None, reasoning=first)
            else:
                messages += [{"role": "assistant", "content": first["text"]}, {"role": "user", "content": templates["final"].strip()}]
                result.update(reasoning=first, final=ledger.call(model, job["job_id"] + "/final", messages, limits["final"], key))
            append_event(path, result)
            done.add(job["job_id"])
            print(f"{len(done)}/{len(plan['jobs'])} concluídas; custo estimado US$ {usd(ledger.known)}", flush=True)
        return {"completed": len(done), "planned": len(plan["jobs"]), "estimated_cost_usd": usd(ledger.known)}
    finally:
        lock.unlink(missing_ok=True)


def report(root, run_dir):
    # O relatório renormaliza as respostas brutas com o adaptador atual; nenhuma chamada é refeita.
    plan = load_plan(root, run_dir, check_adapter=False)
    starts, finishes, known, unknown = ledger_state(run_dir / "calls.jsonl")
    prices = plan["settings"]["pricing_usd_per_million"][PROVIDER]
    for event in finishes.values():
        if event.get("normalized") is not None:
            event["normalized"] = normalize_response(PROVIDER, event["raw_response"], prices)
    results = read_jsonl(run_dir / "results.jsonl") if (run_dir / "results.jsonl").exists() else []
    for result in results:
        for field, stage in (("reasoning", "reasoning"), ("final", "direct" if result["condition"] == "direct" else "final")):
            if result.get(field) is not None:
                result[field] = finishes[result["job_id"] + "/" + stage]["normalized"]
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/validation.jsonl")}
    aliases = read_json(root / "config/node-aliases-v3.json")
    scores = [score_v3(r, references[r["question_id"]], aliases) for r in results]
    by_stage = {}
    for call_id, event in finishes.items():
        normalized = event.get("normalized") or {}
        stage = call_id.rsplit("/", 1)[1]
        entry = by_stage.setdefault(stage, {"calls": 0, "output_tokens": [], "hidden_reasoning_chars": [], "finish_reasons": Counter()})
        entry["calls"] += 1
        entry["output_tokens"].append(normalized.get("output_tokens", 0))
        entry["hidden_reasoning_chars"].append(len(normalized.get("hidden_reasoning") or ""))
        entry["finish_reasons"][str(normalized.get("stop_reason"))] += 1
    usage = {stage: {"calls": e["calls"], "mean_output_tokens": sum(e["output_tokens"]) / e["calls"],
                     "max_output_tokens": max(e["output_tokens"]),
                     "mean_hidden_reasoning_chars": sum(e["hidden_reasoning_chars"]) / e["calls"],
                     "finish_reasons": dict(e["finish_reasons"])} for stage, e in by_stage.items()}
    groups = {}
    for condition in CONDITIONS:
        selected = [s for s in scores if s["condition"] == condition]
        summary = summarize_scores(selected, len(plan["question_ids"]), condition != "direct")
        if condition != "direct":
            graphs = [s["graph"] for s in selected if s.get("graph")]
            summary["graph_status"] = dict(Counter(g["status"] for g in graphs))
            summary["graph_correct_count"] = sum(bool(g.get("correct")) for g in graphs if g["status"] == "scored")
        groups[condition] = summary
    returned = Counter(str((f.get("normalized") or {}).get("model_returned")) for f in finishes.values())
    output = {"phase": plan["phase"], "evaluations_completed": len(results), "evaluations_planned": len(plan["jobs"]),
              "calls_started": len(starts), "calls_finished": len(finishes), "estimated_cost_usd": usd(known),
              "unknown_cost_reserve_usd": usd(unknown), "model_returned": dict(returned),
              "usage_by_stage": usage, "groups": groups,
              "note": "Validation pilot for the GLM-5.3 setup only; not a test result."}
    write_json(run_dir / "report.json", output)
    return output


def main():
    parser = argparse.ArgumentParser(description="Piloto curto do GLM-5.3 na validação")
    parser.add_argument("command", choices=("plan", "authorize", "run", "report"))
    parser.add_argument("--run-dir", type=Path, default=ROOT / "runs/glm-pilot")
    parser.add_argument("--budget-usd")
    parser.add_argument("--authorization-note")
    parser.add_argument("--zai-key-file", type=Path)
    args = parser.parse_args()
    plan = plan_glm_pilot(ROOT, args.run_dir)
    if args.command == "plan":
        output = {"plan_sha256": plan["plan_sha256"], "evaluations": len(plan["jobs"]), "max_api_calls": plan["max_api_calls"]}
    elif args.command == "authorize":
        require(args.budget_usd and args.authorization_note, "Informar teto e instrução do usuário")
        output = authorize(args.run_dir, plan, args.budget_usd, args.authorization_note)
    elif args.command == "run":
        output = run(ROOT, args.run_dir, read_key(args.zai_key_file, "ZAI_API_KEY"))
    else:
        output = report(ROOT, args.run_dir)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
