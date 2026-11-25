"""Avaliação do teste (GLM-5.3 e DeepSeek-V4-Pro): protocolo congelado, custo separado do piloto e métricas v3."""

import argparse
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

from .dataset import (STRATA, digest, json_bytes, model_input, read_jsonl, require,
                      verify_outputs, write_json, write_jsonl)
from .execution import CallLedger
from .experiment import (ROOT, CONDITIONS, PROMPT_FILES, append_event, initial_messages,
                         ledger_state, load_plan as load_pilot, load_templates, now, read_key)
from .graph_parser import extract_steps, parse_graph
from .metrics import parse_query, score_item, summarize_scores
from .model_api import build_payload, http_call
from .providers import micro_cost, money_micro, usd
from .review_structural import score_parsed_graph


PROVIDERS = ("zai", "deepseek")
CODE_FILES = ("evaluation.py", "execution.py", "experiment.py", "providers.py", "model_api.py", "metrics.py",
              "dataset.py", "graph_parser.py", "structural_metrics.py", "review_structural.py")
STEP_NAMES = ("causal_graph", "query_type", "formal_query", "available_data", "causal_estimand", "calculation_and_answer")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def protocol_hashes(root):
    names = ["cladder_lab/" + name for name in CODE_FILES]
    names += ["prompts/" + name for name in PROMPT_FILES.values()]
    names += ["config/evaluation.json", "config/models.json", "config/node-aliases-v3.json",
              "config/structural-sources.json", "config/dataset.json", "data/processed/manifest.json",
              "docs/avaliacao-etapa2.md"]
    return {name: digest((root / name).read_bytes()) for name in names}


def output_limits(settings, provider):
    return settings.get("max_output_tokens_by_provider", {}).get(provider, settings["max_output_tokens"])


def pilot_cost_projection(root, count, settings):
    directory = root / "runs/pilot"
    plan, _ = load_pilot(root, directory)
    results = read_jsonl(directory / "results.jsonl")
    require(len(results) == len(plan["jobs"]) and {r["job_id"] for r in results} == {j["job_id"] for j in plan["jobs"]},
            "Projeção exige piloto concluído")
    starts, finishes, known, unknown = ledger_state(directory / "calls.jsonl")
    require(len(starts) == plan["max_api_calls"] and len(finishes) == len(starts) and not unknown,
            "Projeção exige custos conhecidos do piloto completo")
    factor = Decimal(count) / len(plan["question_ids"])
    scale = lambda micro: int((micro * factor).to_integral_value(rounding=ROUND_CEILING))
    pilot_calls = {provider: [finishes[c] for c, start in starts.items() if start["provider"] == provider]
                   for provider in plan["pilot"]["providers"]}
    by_provider, basis = {}, {}
    for provider in settings["providers"]:
        if provider in pilot_calls:
            by_provider[provider] = scale(sum(f["cost_micro_usd"] for f in pilot_calls[provider]))
            basis[provider] = "pilot usage and cost of this provider, scaled linearly"
            continue
        proxy = settings["cost_proxy"][provider]
        prices = settings["pricing_usd_per_million"][provider]
        tokens_in = sum(f["normalized"]["input_tokens"] for f in pilot_calls[proxy])
        tokens_out = sum(f["normalized"]["output_tokens"] for f in pilot_calls[proxy])
        hidden = settings.get("assumed_hidden_reasoning_tokens_per_call", {}).get(provider, 0) * len(pilot_calls[proxy])
        # Sem piloto próprio: tokens do proxy mais raciocínio oculto presumido, sem cache, às tarifas deste provedor.
        by_provider[provider] = scale(micro_cost([(tokens_in, prices["input"]), (tokens_out + hidden, prices["output"])]))
        basis[provider] = (f"no pilot; {proxy} pilot token counts plus an assumed {hidden // len(pilot_calls[proxy])} hidden "
                           f"reasoning tokens per call, priced at {provider} rates without cache discount")
    return {"basis": "Linear scaling of the completed validation pilot; not a quote or budget authorization",
            "basis_by_provider": basis, "pilot_items": len(plan["question_ids"]), "test_items": count,
            "pilot_cost_usd": usd(known), "estimated_total_usd": usd(sum(by_provider.values())),
            "by_provider_usd": {p: usd(v) for p, v in by_provider.items()},
            "source_sha256": {name: digest((directory / name).read_bytes()) for name in ("plan.json", "calls.jsonl", "results.jsonl")}}


def plan_evaluation(root, run_dir):
    if (run_dir / "plan.json").exists():
        return load_plan(root, run_dir)[0]
    require(not run_dir.exists() or not any(run_dir.iterdir()), "Diretório de execução não está vazio")
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    settings = read_json(root / "config/evaluation.json")
    require(settings["split"] == "test" and settings["expected_items"] == 900 and
            settings["expected_items_per_stratum"] == 100, "Esperados os 900 itens congelados do teste")
    require(tuple(settings["conditions"]) == CONDITIONS, "Condições de prompt não especificadas")
    require(tuple(settings["providers"]) == PROVIDERS, "Esperados Z.ai (GLM) e DeepSeek")
    require(settings["models_config"] == "config/models.json", "Modelos do teste vêm de config/models.json")
    models = read_json(root / settings["models_config"])["large_models"]
    require([m["provider"] for m in models] == settings["providers"], "Modelos incompatíveis")
    records = read_jsonl(root / "data/processed/test.jsonl")
    require(len(records) == settings["expected_items"], "Quantidade de teste incorreta")
    strata = Counter((r["rung"], r["story_type"]) for r in records)
    require(strata == Counter({cell: 100 for cell in STRATA}), "Estratos de teste incorretos")
    templates = load_templates(root)
    for model in models:
        build_payload(model, initial_messages(records[0], "direct", templates), output_limits(settings, model["provider"])["direct"])
    pilot = read_json(root / "config/pilot.json")
    for field in ("conditions", "max_output_tokens"):
        require(settings[field] == pilot[field], f"Projeção do piloto incompatível com {field}")
    for provider in settings["providers"]:
        if provider in pilot["providers"]:
            require(settings["pricing_usd_per_million"][provider] == pilot["pricing_usd_per_million"][provider],
                    f"Tarifa de {provider} diverge do piloto")
        else:
            require(settings["cost_proxy"][provider] in pilot["providers"], f"{provider} precisa de proxy de custo do piloto")
    jobs = [{"job_id": f"{m['provider']}/{condition}/{r['question_id']}", "provider": m["provider"],
             "condition": condition, "question_id": r["question_id"]}
            for r in records for condition in CONDITIONS for m in models]
    inputs = [model_input(r) for r in records]
    preview = [{"question_id": r["question_id"], "condition": c, "messages": initial_messages(r, c, templates)}
               for r in inputs for c in CONDITIONS]
    plan = {"schema_version": 1, "phase": "held_out_test", "settings": settings, "models": models,
            "question_ids": [r["question_id"] for r in records], "jobs": jobs,
            "process_annotation_question_ids": sorted((r["question_id"] for r in records),
                key=lambda q: digest(f"{settings['annotation_seed']}/process/{q}".encode()))[:100],
            "max_api_calls": len(records) * len(models) * 3,
            "strata": [{"rung": r, "story_type": s, "count": strata[r, s]} for r, s in STRATA],
            "cost_projection": pilot_cost_projection(root, len(records), settings), "hashes": protocol_hashes(root),
            "inputs_sha256": digest(json_bytes(inputs)), "preview_sha256": digest(json_bytes(preview))}
    plan["plan_sha256"] = digest(json_bytes(plan))
    write_json(run_dir / "plan.json", plan)
    write_jsonl(run_dir / "inputs.jsonl", inputs)
    write_jsonl(run_dir / "request-preview.jsonl", preview)
    return plan


def load_plan(root, run_dir):
    plan = read_json(run_dir / "plan.json")
    require(plan["phase"] == "held_out_test", "Este executor aceita somente o teste")
    require(digest(json_bytes({k: v for k, v in plan.items() if k != "plan_sha256"})) == plan["plan_sha256"], "Plano alterado")
    require(plan["hashes"] == protocol_hashes(root), "Código, prompts, aliases ou protocolo mudaram desde o plano")
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    inputs = read_jsonl(run_dir / "inputs.jsonl")
    require(inputs == read_jsonl(root / "data/processed/inputs/test.jsonl") and
            digest(json_bytes(inputs)) == plan["inputs_sha256"], "Entradas do teste alteradas")
    require(digest(json_bytes(read_jsonl(run_dir / "request-preview.jsonl"))) == plan["preview_sha256"], "Prévia alterada")
    require([r["question_id"] for r in inputs] == plan["question_ids"], "IDs do teste alterados")
    # O executor recebe apenas a projeção permitida, sem gabarito, grafo ou explicação.
    return plan, {r["question_id"]: r for r in inputs}


def authorize(root, run_dir, budget_usd, note):
    plan, _ = load_plan(root, run_dir)
    require(money_micro(budget_usd) > 0, "Teto precisa ser ao menos um microdólar")
    require(bool(note.strip()), "Registrar a instrução do usuário que autorizou o teto")
    path = run_dir / "authorization.json"
    requested = {"plan_sha256": plan["plan_sha256"], "budget_usd": usd(money_micro(budget_usd)), "user_instruction": note.strip()}
    if path.exists():
        previous = read_json(path)
        require(all(previous[k] == v for k, v in requested.items()), "Já existe outra autorização; não alterar o teto silenciosamente")
        return previous
    require(not (run_dir / "calls.jsonl").exists(), "Não criar autorização retroativa")
    requested["recorded_at_utc"] = now()
    write_json(path, requested)
    return requested


def load_authorization(run_dir, plan):
    path = run_dir / "authorization.json"
    require(path.exists(), "Teto do teste ainda não autorizado; os US$ 10 eram exclusivos do piloto")
    budget = read_json(path)
    require(budget["plan_sha256"] == plan["plan_sha256"], "Autorização pertence a outro plano")
    money_micro(budget["budget_usd"])
    return budget


def checked_results(run_dir, plan, finishes):
    path = run_dir / "results.jsonl"
    results = read_jsonl(path) if path.exists() else []
    jobs = {j["job_id"]: j for j in plan["jobs"]}
    models = {m["provider"]: m for m in plan["models"]}
    require(len({r["job_id"] for r in results}) == len(results), "Resultados duplicados")
    for result in results:
        job_id = result["job_id"]
        require(result["plan_sha256"] == plan["plan_sha256"] and job_id in jobs, "Resultado de outro plano")
        require(all(result[k] == v for k, v in jobs[job_id].items()), "Resultado incompatível com plano")
        require(result["model"] == models[result["provider"]]["model"], "Modelo do resultado incompatível com plano")
        for field, stage in (("reasoning", "reasoning"), ("final", "direct" if result["condition"] == "direct" else "final")):
            if result.get(field) is not None:
                require(result[field] == finishes.get(job_id + "/" + stage, {}).get("normalized"), "Resultado diverge da resposta registrada")
        if result["condition"] == "direct":
            require(result.get("final") is not None and result.get("reasoning") is None, "Resposta direta incompleta no histórico")
        else:
            require(result.get("reasoning") is not None and
                    (result.get("final") is not None) == bool(result["reasoning"]["complete"]), "Etapas CausalCoT inconsistentes")
    return results


def run_evaluation(root, run_dir, keys, providers=None, max_jobs=None, transport=http_call, workers=1):
    plan, inputs = load_plan(root, run_dir)
    budget = load_authorization(run_dir, plan)
    selected = set(providers or plan["settings"]["providers"])
    require(selected and selected <= set(plan["settings"]["providers"]), "Provedor não autorizado")
    require(all(keys.get(p, "").strip() for p in selected), "Credenciais necessárias não fornecidas")
    require(max_jobs is None or type(max_jobs) is int and max_jobs > 0, "max_jobs deve ser positivo")
    require(type(workers) is int and 1 <= workers <= 16, "workers deve estar entre 1 e 16")
    lock = run_dir / "run.lock"
    descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(descriptor, "w") as stream:
            stream.write(str(os.getpid()))
        ledger = CallLedger(run_dir, plan, budget, transport)
        results = checked_results(run_dir, plan, ledger.finishes)
        completed = {r["job_id"] for r in results}
        models, templates = {m["provider"]: m for m in plan["models"]}, load_templates(root)
        pending = [j for j in plan["jobs"] if j["provider"] in selected and j["job_id"] not in completed]
        if max_jobs is not None:
            pending = pending[:max_jobs]
        stop, record_lock, state = threading.Event(), threading.Lock(), {"added": 0}

        def execute(job):
            # Depois de qualquer falha, nenhuma avaliação nova começa; as em andamento terminam e são gravadas.
            if stop.is_set():
                return None
            provider, condition, job_id = job["provider"], job["condition"], job["job_id"]
            messages = initial_messages(inputs[job["question_id"]], condition, templates)
            stage = "direct" if condition == "direct" else "reasoning"
            limits = output_limits(plan["settings"], provider)
            first = ledger.call(models[provider], job_id + "/" + stage, messages, limits[stage], keys[provider])
            result = {**job, "plan_sha256": plan["plan_sha256"], "at_utc": now(), "model": models[provider]["model"]}
            if condition == "direct":
                result.update(final=first, reasoning=None)
            elif not first["complete"]:
                result.update(final=None, reasoning=first)
            else:
                messages += [{"role": "assistant", "content": first["text"]}, {"role": "user", "content": templates["final"].strip()}]
                final = ledger.call(models[provider], job_id + "/final", messages, limits["final"], keys[provider])
                result.update(final=final, reasoning=first)
            return result

        def record(result):
            with record_lock:
                append_event(run_dir / "results.jsonl", result)
                completed.add(result["job_id"])
                state["added"] += 1
                if state["added"] % 20 == 0 or len(completed) == len(plan["jobs"]):
                    print(f"Concluídas {len(completed)}/{len(plan['jobs'])}; custo estimado US$ {usd(ledger.known)}", flush=True)

        if workers == 1:
            for job in pending:
                record(execute(job))
        else:
            errors = []
            pools = {provider: ThreadPoolExecutor(max_workers=workers) for provider in selected}
            try:
                futures = [pools[job["provider"]].submit(execute, job) for job in pending]
                for future in as_completed(futures):
                    try:
                        result = future.result()
                    except Exception as error:
                        stop.set()
                        errors.append(error)
                        continue
                    if result is not None:
                        record(result)
            finally:
                for pool in pools.values():
                    pool.shutdown(wait=True)
            if errors:
                raise errors[0]
        return {"evaluations_completed": len(completed), "evaluations_planned": len(plan["jobs"]),
                "is_complete": len(completed) == len(plan["jobs"]), "estimated_cost_usd": usd(ledger.known),
                "unknown_cost_reserve_usd": usd(ledger.unknown)}
    finally:
        lock.unlink(missing_ok=True)


def score_v3(result, reference, aliases):
    scored = score_item(result, reference)
    if result["condition"] != "direct" and (result.get("reasoning") or {}).get("complete"):
        steps = extract_steps(result["reasoning"]["text"])
        scored["steps_detected"] = sorted(steps)
        scored["query_prediction"] = parse_query(steps.get(2, ""))
        parsed = parse_graph(steps[1], reference["canonical_mapping"], aliases) if 1 in steps else {"status": "missing_step_1"}
        scored["graph"] = score_parsed_graph(parsed, reference)
    scored["job_id"] = result["job_id"]
    scored["graph_id"] = reference["graph_id"]
    return scored


def report_evaluation(root, run_dir):
    plan, _ = load_plan(root, run_dir)
    require(not (run_dir / "run.lock").exists(), "Não pontuar enquanto o executor estiver ativo")
    starts, finishes, known, unknown = ledger_state(run_dir / "calls.jsonl")
    require(all(s["plan_sha256"] == plan["plan_sha256"] for s in starts.values()), "Histórico de outro plano")
    results = checked_results(run_dir, plan, finishes)
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
    aliases = read_json(root / "config/node-aliases-v3.json")
    scores = [score_v3(r, references[r["question_id"]], aliases) for r in results]
    groups = {}
    for model in plan["models"]:
        for condition in CONDITIONS:
            selected = [s for s in scores if s["provider"] == model["provider"] and s["condition"] == condition]
            summary = summarize_scores(selected, len(plan["question_ids"]), condition != "direct")
            summary["by_graph_type"] = {}
            for graph_id in sorted({s["graph_id"] for s in selected}):
                subset = [s for s in selected if s["graph_id"] == graph_id]
                summary["by_graph_type"][graph_id] = {"n": len(subset), "correct": sum(s["correct"] for s in subset),
                                                     "accuracy": sum(s["correct"] for s in subset) / len(subset)}
            if condition != "direct":
                graphs = [s["graph"] for s in selected if s["graph"]["status"] == "scored"]
                summary["graph_correct_count"] = sum(g["correct"] for g in graphs)
                summary["sid_computed_count"] = sum(g["sid"] is not None for g in graphs)
                for field in ("sid", "ged_fixed_labels_unit_cost", "cladder_public_edge_edit_distance_canonical", "cladder_public_edge_f1_percent"):
                    values = [g[field] for g in graphs if g[field] is not None]
                    summary["mean_" + field] = sum(values) / len(values) if values else None
            groups[f"{model['provider']}/{condition}"] = summary
    complete = len(results) == len(plan["jobs"])
    report = {"phase": "held_out_test", "analysis_version": plan["settings"]["analysis_version"],
              "plan_sha256": plan["plan_sha256"], "is_complete": complete,
              "evaluations_planned": len(plan["jobs"]), "evaluations_completed": len(results),
              "calls_started": len(starts), "calls_finished": len(finishes),
              "estimated_cost_usd_from_usage": usd(known), "unknown_cost_reserve_usd": usd(unknown),
              "budget_usd": read_json(run_dir / "authorization.json")["budget_usd"] if (run_dir / "authorization.json").exists() else None,
              "groups": groups, "manual_metrics_status": "pending_independent_annotation",
              "limitations": ["Only two explicitly specified prompt conditions; full four-condition scope unresolved.",
                              "Graph metrics conditional on parsing coverage; SID requires equal node sets and DAGs.",
                              "Frozen aliases developed on validation; no corrections based on test answers.",
                              "Partial reports are descriptive only; no teacher selection until completion.",
                              "Generated annotations are blank templates, not completed human analysis."]}
    write_jsonl(run_dir / "scores.jsonl", scores)
    write_json(run_dir / "report.json", report)
    lines = ["# Avaliação do teste — duas condições explícitas", "",
             f"Estado: {'concluído' if complete else 'parcial / não executado'}. Avaliações: {len(results)}/{len(plan['jobs'])}.",
             f"Custo estimado: US$ {usd(known)}. Reserva desconhecida: US$ {usd(unknown)}.", "",
             "As métricas automáticas não substituem a análise manual dos seis passos. Ver o protocolo em docs/avaliacao-etapa2.md.", "",
             "| Modelo / condição | Concluídas | Corretas | Acurácia |", "|---|---:|---:|---:|"]
    for key, summary in groups.items():
        accuracy = "indisponível" if summary["accuracy"] is None else f"{summary['accuracy']:.2%}"
        lines.append(f"| {key} | {summary['evaluated']} | {summary['correct']} | {accuracy} |")
    (run_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    write_annotation_template(run_dir, plan, results, scores, references, complete)
    return report


def write_annotation_template(run_dir, plan, results, scores, references, complete):
    errors = [s for s in scores if s["condition"] != "direct" and not s["correct"]]
    seed = plan["settings"]["annotation_seed"]
    errors.sort(key=lambda s: digest(f"{seed}/{s['job_id']}".encode()))
    by_id = {r["job_id"]: r for r in results}
    write_jsonl(run_dir / "annotation-candidates.jsonl", errors)
    # Não selecionar amostra sobre resultados parciais; nunca sobrescrever anotações humanas.
    selected = errors[:plan["settings"]["annotation_min_errors"]] if complete else []
    def template(score):
        result, ref = by_id[score["job_id"]], references[score["question_id"]]
        return {"job_id": score["job_id"], "question_id": score["question_id"], "provider": score["provider"],
                     "rung": ref["rung"], "story_type": ref["story_type"], "query_type": ref["query_type"],
                     "input": model_input(ref), "gold_answer": ref["answer"], "prediction": score["answer"],
                     "gold_graph": ref["gold_graph"], "canonical_mapping": ref["canonical_mapping"],
                     "reference_reasoning": ref["reasoning"], "reference_reasoning_available": ref["reasoning_available"],
                     "reasoning_output": (result.get("reasoning") or {}).get("text"),
                     "final_output": (result.get("final") or {}).get("text"),
                     "step_assessments": {str(i): {"task": name, "status": None, "evidence": None}
                                          for i, name in enumerate(STEP_NAMES, 1)},
                     "first_error_step": None, "hypothesis_tags": [], "reviewer": None,
                     "review_status": "pending", "notes": None}
    rows = [template(score) for score in selected]
    process_ids = set(plan["process_annotation_question_ids"])
    process_rows = [template(s) for s in sorted(scores, key=lambda s: s["job_id"])
                    if complete and s["condition"] != "direct" and s["question_id"] in process_ids]
    write_jsonl(run_dir / "annotation-template.jsonl", rows)
    write_jsonl(run_dir / "process-annotation-template.jsonl", process_rows)
    write_json(run_dir / "annotation-status.json", {"execution_complete": complete, "eligible_cot_errors": len(errors),
               "selected_error_cases": len(rows), "required_minimum": plan["settings"]["annotation_min_errors"],
               "process_questions_planned": len(process_ids), "process_cases_prepared": len(process_rows),
               "automatically_completed_annotations": 0, "selection_method": "SHA256(seed/job_id) ordered error sample",
               "note": "Copy template to annotations-reviewed.jsonl before editing. Empty fields are not judgments. Each model/question is one error case."})


def main():
    parser = argparse.ArgumentParser(description="Teste CLadder: plan, authorize, run ou report")
    parser.add_argument("command", choices=("plan", "authorize", "run", "report"))
    parser.add_argument("--run-dir", type=Path, default=ROOT / "runs/test")
    parser.add_argument("--budget-usd")
    parser.add_argument("--authorization-note")
    parser.add_argument("--provider", choices=PROVIDERS, action="append")
    parser.add_argument("--max-jobs", type=int)
    parser.add_argument("--workers", type=int, default=1, help="Chamadas simultâneas por provedor (não altera requisições nem custo)")
    parser.add_argument("--zai-key-file", type=Path)
    parser.add_argument("--deepseek-key-file", type=Path)
    args = parser.parse_args()
    if args.command == "plan":
        plan = plan_evaluation(ROOT, args.run_dir)
        output = {"plan_sha256": plan["plan_sha256"], "items": len(plan["question_ids"]),
                  "evaluations": len(plan["jobs"]), "max_api_calls": plan["max_api_calls"], "cost_projection": plan["cost_projection"]}
    elif args.command == "authorize":
        require(args.budget_usd is not None and args.authorization_note is not None, "Informar teto e instrução explícita do usuário")
        output = authorize(ROOT, args.run_dir, args.budget_usd, args.authorization_note)
    elif args.command == "run":
        keys = {p: read_key(getattr(args, p + "_key_file"), p.upper() + "_API_KEY") for p in PROVIDERS}
        output = run_evaluation(ROOT, args.run_dir, keys, args.provider, args.max_jobs, workers=args.workers)
    else:
        output = report_evaluation(ROOT, args.run_dir)
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
