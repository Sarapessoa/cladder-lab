"""Planejamento, execução com orçamento e relatório do piloto de validação."""

import argparse
import json
import os
import random
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .dataset import (STRATA, digest, json_bytes, model_input, read_jsonl, require,
                      stratified_sample, verify_outputs, write_json, write_jsonl)
from .metrics import score_item, summarize_scores
from .providers import (ProviderError, build_payload, http_call, money_micro,
                        normalize_response, reserve_cost, usd)


ROOT = Path(__file__).resolve().parents[1]
CONDITIONS = ("direct", "causal_cot_original_six_steps")
PROMPT_FILES = {"direct": "direct.txt", "reasoning": "causal_cot_original.txt", "final": "causal_cot_final.txt"}
CODE_FILES = ("experiment.py", "providers.py", "metrics.py", "dataset.py")


def now():
    return datetime.now(timezone.utc).isoformat()


def experiment_hashes(root):
    files = [root / "prompts" / name for name in PROMPT_FILES.values()]
    files += [root / "cladder_lab" / name for name in CODE_FILES]
    files += [root / "config/pilot.json", root / "config/experiment-plan.json", root / "data/processed/manifest.json"]
    return {path.relative_to(root).as_posix(): digest(path.read_bytes()) for path in files}


def initial_messages(record, condition, templates):
    require(condition in CONDITIONS, "Condição de prompt desconhecida")
    inputs = model_input(record)
    question_text = " ".join(inputs[field] for field in ("background", "given_info", "question"))
    template = templates["direct" if condition == "direct" else "reasoning"]
    # Somente o marcador do enunciado é substituído; conteúdo não é interpretado como template.
    return [{"role": "user", "content": template.replace("{question_text}", question_text).strip()}]


def load_templates(root):
    return {key: (root / "prompts" / filename).read_text(encoding="utf-8") for key, filename in PROMPT_FILES.items()}


def plan_pilot(root, run_dir):
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    pilot = json.loads((root / "config/pilot.json").read_text(encoding="utf-8"))
    experiment = json.loads((root / "config/experiment-plan.json").read_text(encoding="utf-8"))
    require(pilot["split"] == "validation", "Este piloto usa somente validação")
    require(tuple(pilot["conditions"]) == CONDITIONS, "Não presumir as condições ausentes da especificação")
    require(type(pilot["items_per_stratum"]) is int and 4 <= pilot["items_per_stratum"] <= 20, "Cota inválida para o piloto")
    money_micro(pilot["budget_usd"])
    allowed = set(pilot["providers"])
    require(allowed and allowed <= {"openai", "deepseek"}, "Provedores inválidos")
    models = [model for model in experiment["large_model_candidates"] if model["provider"] in allowed]
    require({model["provider"] for model in models} == allowed and len(models) == len(allowed), "Configuração de provedores inconsistente")
    records = read_jsonl(root / "data/processed/validation.jsonl")
    rng = random.Random(pilot["seed"])
    expected_queries = {row["query_type"] for row in records}
    expected_graphs = {row["graph_id"] for row in records}
    selected = None
    for attempt in range(1, 1001):
        selected = stratified_sample(records, pilot["items_per_stratum"], rng)
        if selected and {row["query_type"] for row in selected} == expected_queries and {row["graph_id"] for row in selected} == expected_graphs:
            break
    else:
        raise ValueError("Piloto inviável com a cobertura solicitada")
    templates = load_templates(root)
    for model in models:
        build_payload(model, initial_messages(selected[0], "direct", templates), pilot["max_output_tokens"]["direct"])
    jobs = [{"job_id": f"{model['provider']}/{condition}/{row['question_id']}", "provider": model["provider"],
             "condition": condition, "question_id": row["question_id"]}
            for row in selected for condition in CONDITIONS for model in models]
    plan = {"schema_version": 1, "phase": "validation_pilot", "pilot": pilot, "models": models,
            "selection_attempt": attempt, "question_ids": [row["question_id"] for row in selected],
            "jobs": jobs, "max_api_calls": len(selected) * len(models) * 3,
            "strata": [{"rung": rung, "story_type": story, "count": sum(row["rung"] == rung and row["story_type"] == story for row in selected)} for rung, story in STRATA],
            "query_counts": dict(sorted(Counter(row["query_type"] for row in selected).items())),
            "graph_counts": dict(sorted(Counter(row["graph_id"] for row in selected).items())),
            "hashes": experiment_hashes(root)}
    plan["plan_sha256"] = digest(json_bytes(plan))
    path = run_dir / "plan.json"
    if path.exists():
        require(json.loads(path.read_text(encoding="utf-8")) == plan,
                "Já existe outro plano nesse diretório; não sobrescrever execução ou alterar protocolo congelado")
        return plan
    require(not run_dir.exists() or not any(run_dir.iterdir()), "Diretório de execução não está vazio")
    write_json(path, plan)
    write_jsonl(run_dir / "inputs.jsonl", [model_input(row) for row in selected])
    write_jsonl(run_dir / "request-preview.jsonl", [{"question_id": row["question_id"], "condition": condition,
                                                   "messages": initial_messages(row, condition, templates)}
                                                  for row in selected for condition in CONDITIONS])
    report = ["# Piloto preparado — validação", "",
              f"- Questões: {len(selected)}; {pilot['items_per_stratum']} em cada um dos nove estratos.",
              f"- Avaliações: {len(jobs)}; máximo de {plan['max_api_calls']} chamadas sem retentativas.",
              f"- Teto autorizado conjunto: US$ {pilot['budget_usd']}.",
              "- Pergunta direta: uma chamada. CausalCoT original: seis passos e segunda chamada para Yes/No.",
              "- Dez consultas e dez grafos presentes. Não são usadas questões do teste.",
              "- Preços padrão fixados em config/pilot.json. O gasto estimado usa tokens informados pelas APIs.",
              "- Antes de cada chamada, reserva-se custo conservador de entrada e saída máxima. O processo para se não houver saldo.",
              "- Interrupção sem resposta mantém a reserva; não há reenvio automático de chamadas com resultado desconhecido.",
              "- Este arquivo documenta o plano, não resultados de modelos.", "", "## IDs selecionados", "",
              ", ".join(map(str, plan["question_ids"])), ""]
    (root / "reports").mkdir(parents=True, exist_ok=True)
    (root / "reports/pilot_plan.md").write_text("\n".join(report), encoding="utf-8", newline="\n")
    return plan


def load_plan(root, run_dir):
    plan = json.loads((run_dir / "plan.json").read_text(encoding="utf-8"))
    require(digest(json_bytes({key: value for key, value in plan.items() if key != "plan_sha256"})) == plan["plan_sha256"], "Plano alterado")
    require(plan["hashes"] == experiment_hashes(root), "Código, prompts, configuração ou dados mudaram desde o plano")
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    index = {row["question_id"]: row for row in read_jsonl(root / "data/processed/validation.jsonl")}
    require(set(plan["question_ids"]) <= set(index), "Piloto contém item fora da validação")
    require(read_jsonl(run_dir / "inputs.jsonl") == [model_input(index[qid]) for qid in plan["question_ids"]], "Entradas do piloto alteradas")
    return plan, index


def append_event(path, event):
    with path.open("a", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def ledger_state(path):
    starts, finishes = {}, {}
    for event in read_jsonl(path) if path.exists() else []:
        call_id = event["call_id"]
        if event["event"] == "started":
            require(call_id not in starts, f"Chamada duplicada no histórico: {call_id}")
            starts[call_id] = event
        else:
            require(event["event"] == "finished" and call_id in starts and call_id not in finishes, "Histórico de chamadas inconsistente")
            finishes[call_id] = event
    known = unknown = 0
    for call_id, event in starts.items():
        cost = finishes.get(call_id, {}).get("cost_micro_usd")
        if cost is None:
            unknown += event["reserved_micro_usd"]
        else:
            known += cost
    return starts, finishes, known, unknown


def run_one_call(root, run_dir, plan, model, call_id, messages, max_tokens, key, transport=http_call):
    require(model["provider"] in plan["pilot"]["providers"], "Provedor não autorizado neste plano")
    ledger = run_dir / "calls.jsonl"
    starts, finishes, known, unknown = ledger_state(ledger)
    payload = build_payload(model, messages, max_tokens)
    fingerprint = digest(json_bytes(payload))
    if call_id in starts:
        require(starts[call_id]["request_sha256"] == fingerprint, "Retomada com solicitação diferente")
        require(call_id in finishes and finishes[call_id].get("normalized") is not None,
                f"Resultado/custo indeterminado para {call_id}; não reenviado automaticamente")
        previous = finishes[call_id]["normalized"]
        require(previous["model_returned"] in model.get("response_model_ids", [model["model"]]), "Provedor retornou outro modelo; não reutilizar resultado")
        require(previous["estimated_cost_micro_usd"] <= starts[call_id]["reserved_micro_usd"], "Resposta anterior excedeu a reserva; revisar antes de retomar")
        return previous
    prices = plan["pilot"]["pricing_usd_per_million"][model["provider"]]
    reserved = reserve_cost(messages, max_tokens, prices)
    require(known + unknown + reserved <= money_micro(plan["pilot"]["budget_usd"]),
            "Orçamento insuficiente para reservar a próxima chamada; execução interrompida")
    append_event(ledger, {"event": "started", "call_id": call_id, "at_utc": now(),
                          "plan_sha256": plan["plan_sha256"], "provider": model["provider"],
                          "model_requested": model["model"], "api_version": model.get("api_version"),
                          "request_sha256": fingerprint, "request": payload, "reserved_micro_usd": reserved})
    start = time.monotonic()
    raw = None
    try:
        raw, response_headers = transport(model, payload, key, plan["pilot"]["http_timeout_seconds"])
        normalized = normalize_response(model["provider"], raw, prices)
    except Exception as error:
        details = error.details if isinstance(error, ProviderError) else {"kind": type(error).__name__, "message": "Falha ao validar a resposta; conferir saída bruta"}
        append_event(ledger, {"event": "finished", "call_id": call_id, "at_utc": now(),
                              "duration_seconds": round(time.monotonic() - start, 3), "raw_response": raw,
                              "error": details, "cost_micro_usd": None})
        raise RuntimeError(f"Chamada {call_id} falhou; reserva mantida, sem retry automático") from None
    append_event(ledger, {"event": "finished", "call_id": call_id, "at_utc": now(),
                          "duration_seconds": round(time.monotonic() - start, 3), "raw_response": raw,
                          "response_headers": response_headers, "normalized": normalized,
                          "cost_micro_usd": normalized["estimated_cost_micro_usd"]})
    require(normalized["estimated_cost_micro_usd"] <= reserved, "Custo informado excedeu a reserva; interromper e revisar preços/contagem")
    require(normalized["model_returned"] in model.get("response_model_ids", [model["model"]]), "Provedor retornou outro modelo; não misturar resultados")
    return normalized


def run_pilot(root, run_dir, keys, providers=None, transport=http_call):
    plan, index = load_plan(root, run_dir)
    selected_providers = set(providers or plan["pilot"]["providers"])
    require(selected_providers <= set(plan["pilot"]["providers"]) and selected_providers, "Provedor não autorizado neste plano")
    require(all(keys.get(provider, "").strip() for provider in selected_providers), "Credenciais necessárias não fornecidas")
    lock = run_dir / "run.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()))
        models = {model["provider"]: model for model in plan["models"]}
        templates = load_templates(root)
        results_file = run_dir / "results.jsonl"
        results = read_jsonl(results_file) if results_file.exists() else []
        completed = {row["job_id"] for row in results}
        require(len(completed) == len(results), "Resultados duplicados")
        for job in plan["jobs"]:
            provider, condition = job["provider"], job["condition"]
            if provider not in selected_providers or job["job_id"] in completed:
                continue
            row = index[job["question_id"]]
            messages = initial_messages(row, condition, templates)
            stage = "direct" if condition == "direct" else "reasoning"
            first = run_one_call(root, run_dir, plan, models[provider], job["job_id"] + "/" + stage,
                                 messages, plan["pilot"]["max_output_tokens"][stage], keys[provider], transport)
            result = {**job, "plan_sha256": plan["plan_sha256"], "at_utc": now(), "model": models[provider]["model"]}
            if condition == "direct":
                result.update(final=first, reasoning=None)
            elif not first["complete"]:
                result.update(final=None, reasoning=first)
            else:
                messages += [{"role": "assistant", "content": first["text"]},
                             {"role": "user", "content": templates["final"].strip()}]
                final = run_one_call(root, run_dir, plan, models[provider], job["job_id"] + "/final",
                                     messages, plan["pilot"]["max_output_tokens"]["final"], keys[provider], transport)
                result.update(final=final, reasoning=first)
            append_event(results_file, result)
            completed.add(job["job_id"])
            print(f"Concluídas {len(completed)}/{len(plan['jobs'])} avaliações", flush=True)
    finally:
        lock.unlink(missing_ok=True)
    return report_pilot(root, run_dir)


def report_pilot(root, run_dir):
    plan, index = load_plan(root, run_dir)
    path = run_dir / "results.jsonl"
    results = read_jsonl(path) if path.exists() else []
    jobs = {row["job_id"]: row for row in plan["jobs"]}
    require(len({row["job_id"] for row in results}) == len(results), "Resultados duplicados")
    for row in results:
        require(row["plan_sha256"] == plan["plan_sha256"], "Resultado pertence a outro plano")
        require(row["job_id"] in jobs and all(row[field] == jobs[row["job_id"]][field] for field in ("provider", "condition", "question_id")), "Resultado incompatível com plano")
    scores = [score_item(row, index[row["question_id"]]) for row in results]
    groups = {}
    for model in plan["models"]:
        for condition in CONDITIONS:
            selected = [row for row in scores if row["provider"] == model["provider"] and row["condition"] == condition]
            groups[f"{model['provider']}/{condition}"] = summarize_scores(selected, len(plan["question_ids"]), condition != "direct")
    starts, finishes, known, unknown = ledger_state(run_dir / "calls.jsonl")
    report = {"phase": "validation_pilot", "is_complete": len(results) == len(plan["jobs"]),
              "plan_sha256": plan["plan_sha256"], "evaluations_planned": len(plan["jobs"]),
              "evaluations_completed": len(results), "calls_started": len(starts), "calls_finished": len(finishes),
              "estimated_cost_usd_from_usage": usd(known), "unknown_cost_reserve_usd": usd(unknown),
              "budget_accounted_usd": usd(known + unknown), "budget_usd": plan["pilot"]["budget_usd"],
              "groups": groups,
              "limitations": ["Resultados são da validação, não do teste.",
                              "Saídas inválidas/truncadas contam como incorretas entre avaliações concluídas; pendentes são reportadas separadamente.",
                              "SHD e F1 de grafo são condicionados ao alinhamento explícito dos nós; falhas de parsing têm categoria própria.",
                              "SID e a normalização específica de graph edit distance do artigo ainda não estão implementados.",
                              "Custos são estimativas pelos tokens e preços fixados, não a fatura final. DeepSeek usa conservadoramente tarifas de pico."]}
    write_jsonl(run_dir / "scores.jsonl", scores)
    write_json(run_dir / "report.json", report)
    lines = ["# Piloto de validação", "",
             f"Estado: {'concluído' if report['is_complete'] else 'parcial / não executado'}. Avaliações concluídas: {len(results)}/{len(plan['jobs'])}.",
             f"Custo estimado com usage: US$ {usd(known)}. Reserva de custo desconhecido: US$ {usd(unknown)}. Teto: US$ {plan['pilot']['budget_usd']}.", "",
             "| Modelo / condição | Concluídas | Corretas | Acurácia | Respostas inválidas |",
             "|---|---:|---:|---:|---:|"]
    for key, value in groups.items():
        accuracy = f"{value['accuracy']:.1%}" if value["accuracy"] is not None else "não disponível"
        lines.append(f"| {key} | {value['evaluated']} | {value['correct']} | {accuracy} | {value['invalid_answers']} |")
    lines += ["", "## Limitações", ""] + ["- " + text for text in report["limitations"]] + [""]
    (run_dir / "report.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return report


def read_key(path, env_name):
    key = path.read_text(encoding="utf-8").strip() if path else os.environ.get(env_name, "").strip()
    require("\n" not in key and "\r" not in key, "Credencial inválida")
    return key


def main():
    parser = argparse.ArgumentParser(description="Piloto CLadder: plan, run ou report")
    parser.add_argument("command", choices=["plan", "run", "report"])
    parser.add_argument("--run-dir", type=Path, default=Path("runs/pilot"))
    parser.add_argument("--provider", choices=["openai", "deepseek", "planned"], default="planned")
    parser.add_argument("--openai-key-file", type=Path)
    parser.add_argument("--deepseek-key-file", type=Path)
    args = parser.parse_args()
    run_dir = args.run_dir.resolve()
    if args.command == "plan":
        result = plan_pilot(ROOT, run_dir)
        print(f"Plano preparado: {len(result['question_ids'])} questões, {len(result['jobs'])} avaliações, até {result['max_api_calls']} chamadas")
    elif args.command == "report":
        result = report_pilot(ROOT, run_dir)
        print(f"Avaliações concluídas: {result['evaluations_completed']}/{result['evaluations_planned']}; custo US$ {result['estimated_cost_usd_from_usage']}")
    else:
        keys = {"openai": read_key(args.openai_key_file, "OPENAI_API_KEY"),
                "deepseek": read_key(args.deepseek_key_file, "DEEPSEEK_API_KEY")}
        providers = None if args.provider == "planned" else [args.provider]
        try:
            run_pilot(ROOT, run_dir, keys, providers)
        finally:
            # Gera também relatório parcial, preservando todas as respostas já recebidas.
            report_pilot(ROOT, run_dir)


if __name__ == "__main__":
    main()
