"""Etapa 3 comandos que precisam ser executados:

# 1. Conferir plano e custo projetado do professor 

python -m cladder_lab.stage3 teacher --work-dir runs/stage3 --plan-only

# 2. Gerar racionais do professor (DeepSeek-V4-Pro) nas 4.779 questões de treino

python -m cladder_lab.stage3 teacher --work-dir runs/stage3 \
  --budget-usd 20 --authorization-note "Etapa 3 professor treino" --workers 8

# 3. Preparar as 3 variantes do professor e treinar QLoRA (pula variantes já concluídas)

python -m cladder_lab.stage3 distill --work-dir runs/stage3 \
  --variant unfiltered --variant answer_correct --variant answer_and_graph_correct

# 4. Avaliar as 3 novas variantes nas 900 questões de teste (com vLLM)

python -m cladder_lab.stage3 eval --work-dir runs/stage3 \
  --variant unfiltered --variant answer_correct --variant answer_and_graph_correct \
  --backend vllm --device cuda

# 4b. Curva de tamanho do treino (orientação da professora, 02/12/2026): subconjuntos aninhados

python -m cladder_lab.stage3 distill --work-dir runs/stage3 --variant unfiltered --train-size 500
python -m cladder_lab.stage3 eval --work-dir runs/stage3 --variant unfiltered --train-size 500 --backend vllm

# 5. Consolidar o relatório final juntando base, original, 3 variantes e o professor

python -m cladder_lab.stage3 report --work-dir runs/stage3 \
  --run base=runs/student-base-4b \
  --run original=runs/student-original-4b \
  --run teacher=runs/test-v2:deepseek
  
  """

import argparse
import json
import math
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal, ROUND_CEILING
from pathlib import Path

from . import distillation, student_baseline, train_student
from .checkpoint2 import CONDITIONS as COND_LABELS, cell, pct
from .dataset import digest, json_bytes, model_input, read_jsonl, require, verify_outputs, write_json, write_jsonl
from .evaluation import checked_results, load_authorization, output_limits, read_json
from .graph_reread import score_v4
from .execution import CallLedger
from .experiment import CONDITIONS, ROOT, append_event, initial_messages, ledger_state, load_templates, now, read_key
from .glm_pilot import authorize as authorize_run
from .metrics import summarize_scores
from .model_api import http_call
from .providers import usd

TEACHER, COT = "deepseek", "causal_cot_original_six_steps"
TRAIN_VARIANTS = ("original",) + distillation.VARIANTS
ALL_VARIANTS = ("base",) + TRAIN_VARIANTS
STRUCTURAL_FIELDS = ("sid", "ged_fixed_labels_unit_cost", "cladder_public_edge_edit_distance_canonical",
                     "cladder_public_edge_f1_percent")
LABELS = {"base": "Aluno sem treino", "original": "Aluno (CLadder original)", "unfiltered": "Aluno (prof. sem filtro)",
          "answer_correct": "Aluno (prof. resp. certa)", "answer_and_graph_correct": "Aluno (prof. resp.+grafo)",
          "teacher": "Professor (DeepSeek-V4-Pro)"}
SIZED = re.compile(r"^(?P<variant>[a-z_]+)-n(?P<size>[1-9][0-9]*)$")


def run_name(variant, train_size=None):
    return variant if train_size is None or variant == "base" else f"{variant}-n{train_size}"


def sized(label):
    match = SIZED.match(label)
    return (match["variant"], int(match["size"])) if match and match["variant"] in TRAIN_VARIANTS else None


def label_text(label):
    parts = sized(label)
    return f"{LABELS[parts[0]]}, n={parts[1]}" if parts else LABELS.get(label, label)


def teacher_plan(root, run_dir, question_ids=None, records=None):
    """records: JSONL alternativo (ex.: perturbações da etapa 4); por padrão, as 4.779 questões de treino."""
    verify_outputs(root / "data/processed", root / "config/dataset.json")
    phase = "teacher_train" if records is None else "teacher_records"
    train_all = read_jsonl(root / "data/processed/train.jsonl" if records is None else Path(records))
    index = {r["question_id"]: r for r in train_all}
    if (run_dir / "plan.json").exists():
        plan = read_json(run_dir / "plan.json")
        require(plan["phase"] == phase and
                digest(json_bytes({k: v for k, v in plan.items() if k != "plan_sha256"})) == plan["plan_sha256"], "Plano inválido ou alterado")
        require(plan["dataset_manifest_sha256"] == digest((root / "data/processed/manifest.json").read_bytes()) and
                plan["models_sha256"] == digest((root / "config/models.json").read_bytes()) and
                all(sha == digest((root / "prompts" / f).read_bytes()) for f, sha in plan["prompt_sha256"].items()) and
                digest(json_bytes([model_input(index[q]) for q in plan["question_ids"]])) == plan["inputs_sha256"],
                "Dataset, modelo, prompt ou entradas divergem do plano")
        return plan, index
    require(not run_dir.exists() or not any(run_dir.iterdir()), "Diretório do professor não está vazio")
    eval_cfg = read_json(root / "config/evaluation.json")
    model = next(m for m in read_json(root / "config/models.json")["large_models"] if m["provider"] == TEACHER)
    if question_ids is not None:
        require(question_ids and set(question_ids) <= set(index), "IDs solicitados fora do treino")
        train = [index[q] for q in question_ids]
    elif records is not None:
        train = train_all
    else:
        require(len(train_all) == 4779, "Esperadas as 4.779 questões congeladas de treino")
        train = train_all
    settings = {"providers": [TEACHER], "http_timeout_seconds": eval_cfg["http_timeout_seconds"],
                "pricing_usd_per_million": {TEACHER: eval_cfg["pricing_usd_per_million"][TEACHER]},
                "max_output_tokens": output_limits(eval_cfg, TEACHER)}
    projection = None
    if (root / "runs/pilot/calls.jsonl").is_file() and (root / "runs/pilot/plan.json").is_file():
        pilot_n = len(read_json(root / "runs/pilot/plan.json")["question_ids"])
        starts, finishes, _, _ = ledger_state(root / "runs/pilot/calls.jsonl")
        micro = sum(finishes[c]["cost_micro_usd"] for c, s in starts.items()
                    if s["provider"] == TEACHER and f"/{COT}/" in c and c in finishes)
        projection = usd(int((Decimal(micro) * len(train) / pilot_n).to_integral_value(rounding=ROUND_CEILING)))
    plan = {"schema_version": 1, "phase": phase, "settings": settings, "models": [model],
            "question_ids": [r["question_id"] for r in train], "max_api_calls": len(train) * 2,
            "jobs": [{"job_id": f"{TEACHER}/{COT}/{r['question_id']}", "provider": TEACHER,
                      "condition": COT, "question_id": r["question_id"]} for r in train],
            "estimated_cost_usd_from_pilot": projection,
            "dataset_manifest_sha256": digest((root / "data/processed/manifest.json").read_bytes()),
            "models_sha256": digest((root / "config/models.json").read_bytes()),
            "prompt_sha256": {f: digest((root / "prompts" / f).read_bytes())
                              for f in ("causal_cot_original.txt", "causal_cot_final.txt")},
            "inputs_sha256": digest(json_bytes([model_input(r) for r in train]))}
    if records is not None:
        plan["records_sha256"] = digest(Path(records).read_bytes())
    plan["plan_sha256"] = digest(json_bytes(plan))
    write_json(run_dir / "plan.json", plan)
    return plan, index


def run_teacher(root, run_dir, key="", budget_usd=None, note=None, workers=1, max_jobs=None, plan_only=False,
                transport=http_call, question_ids=None, records=None):
    plan, index = teacher_plan(root, run_dir, question_ids, records)
    if plan_only:
        return {"plan_sha256": plan["plan_sha256"], "items": len(plan["question_ids"]),
                "max_api_calls": plan["max_api_calls"], "estimated_cost_usd_from_pilot": plan["estimated_cost_usd_from_pilot"]}
    if budget_usd is not None or note is not None:
        require(budget_usd is not None and note is not None, "Informar --budget-usd e --authorization-note")
        budget = authorize_run(run_dir, plan, budget_usd, note)
    else:
        budget = load_authorization(run_dir, plan)
    require(key.strip(), "DEEPSEEK_API_KEY ausente")
    require(type(workers) is int and 1 <= workers <= 16, "workers deve estar entre 1 e 16")
    require(max_jobs is None or (type(max_jobs) is int and max_jobs > 0), "max_jobs deve ser positivo")
    lock = run_dir / "run.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(str(os.getpid()))
        ledger = CallLedger(run_dir, plan, budget, transport)
        results = checked_results(run_dir, plan, ledger.finishes)
        require(all(r.get("input_sha256") == index[r["question_id"]]["input_sha256"] for r in results),
                "input_sha256 diverge das questões do plano")
        completed, res_path = {r["job_id"] for r in results}, run_dir / "results.jsonl"
        model, templates, limits = plan["models"][0], load_templates(root), plan["settings"]["max_output_tokens"]
        pending = [j for j in plan["jobs"] if j["job_id"] not in completed][:max_jobs]
        stop, rec_lock, errors = threading.Event(), threading.Lock(), []

        def execute(job):
            if stop.is_set():
                return None
            ref, jid = index[job["question_id"]], job["job_id"]
            messages = initial_messages(ref, COT, templates)
            first = ledger.call(model, jid + "/reasoning", messages, limits["reasoning"], key)
            final = None
            if first["complete"]:
                messages += [{"role": "assistant", "content": first["text"]}, {"role": "user", "content": templates["final"].strip()}]
                final = ledger.call(model, jid + "/final", messages, limits["final"], key)
            return {**job, "input_sha256": ref["input_sha256"], "plan_sha256": plan["plan_sha256"],
                    "at_utc": now(), "model": model["model"], "reasoning": first, "final": final}

        with ThreadPoolExecutor(max_workers=workers) as pool:
            for future in as_completed([pool.submit(execute, job) for job in pending]):
                try:
                    res = future.result()
                except Exception as err:
                    stop.set()
                    errors.append(err)
                    continue
                if res is not None:
                    with rec_lock:
                        append_event(res_path, res)
                        completed.add(res["job_id"])
                        if len(completed) % 50 == 0 or len(completed) == len(plan["jobs"]):
                            print(f"Professor: {len(completed)}/{len(plan['jobs'])}; US$ {usd(ledger.known)}", flush=True)
        if errors:
            raise errors[0]
        complete = len(completed) == len(plan["jobs"])
        if complete:
            write_json(run_dir / "manifest.json", {
                "phase": plan["phase"], "model": model, "plan_sha256": plan["plan_sha256"],
                "dataset_manifest_sha256": plan["dataset_manifest_sha256"], "prompt_sha256": plan["prompt_sha256"],
                "results_sha256": digest(res_path.read_bytes()), "evaluations_completed": len(completed),
                "estimated_cost_usd": usd(ledger.known),
            })
        return {"completed": len(completed), "planned": len(plan["jobs"]),
                "is_complete": complete, "estimated_cost_usd": usd(ledger.known)}
    finally:
        lock.unlink(missing_ok=True)


def distill(root, work_dir, teacher_dir=None, variants=TRAIN_VARIANTS, train_size=None):
    tdir = teacher_dir or (work_dir / "teacher")
    has_teacher = (tdir / "manifest.json").is_file()
    require(has_teacher or all(v == "original" for v in variants), "Bundle completo do professor ausente; concluir 'teacher' primeiro")
    data_dir = work_dir / "data"
    distillation.prepare(root, data_dir, tdir if has_teacher else None)
    trained = {}
    for v in variants:
        out = work_dir / f"train-{run_name(v, train_size)}"
        rep = out / "report.json"
        trained[v] = read_json(rep) if rep.is_file() and read_json(rep).get("status") == "completed" else (
            train_student.run(root, data_dir, v, out, "full", max_questions=train_size))
    return trained


def evaluate(root, work_dir, variants=ALL_VARIANTS, backend="hf", device="cuda", batch_size=8, limit=None,
             conditions=CONDITIONS, adapters=None, train_size=None):
    adapters = adapters or {}
    for v in variants:
        name = run_name(v, train_size)
        adapter = None if v == "base" else Path(adapters.get(v, work_dir / f"train-{name}/adapter"))
        student_baseline.run(work_dir / f"eval-{name}", batch_size, device, limit, conditions, adapter, backend)
    return report(root, work_dir)


def mcnemar_exact(scores_a, scores_b, story_type=None):
    a = {s["question_id"]: s["correct"] for s in scores_a if story_type is None or s["story_type"] == story_type}
    b = {s["question_id"]: s["correct"] for s in scores_b if story_type is None or s["story_type"] == story_type}
    common = sorted(set(a) & set(b))
    if not common:
        return None
    n01, n10 = sum(not a[q] and b[q] for q in common), sum(a[q] and not b[q] for q in common)
    disc = n01 + n10
    p = 1.0 if disc == 0 else min(1.0, math.ldexp(sum(math.comb(disc, i) for i in range(min(n01, n10) + 1)), 1 - disc))
    return {"n": len(common), "a_only_correct": n10, "b_only_correct": n01,
            "delta_pp": round(100 * (n01 - n10) / len(common), 2), "p_value": round(p, 6), "significant_p05": p < 0.05}


def parse_runs(work_dir, specs):
    ordered = {v: (work_dir / f"eval-{v}", None) for v in ALL_VARIANTS if (work_dir / f"eval-{v}/results.jsonl").is_file()}
    curve = [(parts, d) for d in work_dir.glob("eval-*") if (d / "results.jsonl").is_file()
             and (parts := sized(d.name[len("eval-"):]))]
    for (v, n), d in sorted(curve, key=lambda item: (TRAIN_VARIANTS.index(item[0][0]), item[0][1])):
        ordered[run_name(v, n)] = (d, None)
    for spec in specs or ():
        label, target = spec.split("=", 1)
        head, sep, tail = target.rpartition(":")
        ordered[label.strip()] = (Path(head), tail) if sep and len(head) > 1 and not ({"/", "\\"} & set(tail)) else (Path(target), None)
    return ordered


def report(root, work_dir, run_specs=None):
    runs = parse_runs(work_dir, run_specs)
    require(runs, "Nenhuma execução encontrada para gerar relatório")
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
    aliases = read_json(root / "config/node-aliases-v3.json")
    groups, cot_scores, eval_seconds = {}, {}, {}
    for label, (rdir, provider_filter) in runs.items():
        results = read_jsonl(rdir / "results.jsonl")
        results = [r for r in results if r["provider"] == provider_filter] if provider_filter else results
        require(provider_filter or len({r["provider"] for r in results}) == 1, f"Múltiplos providers em {rdir}; especificar :provider")
        scores = [score_v4(r, references[r["question_id"]], aliases) for r in results]
        if not provider_filter:
            write_jsonl(rdir / "scores.jsonl", scores)
            eval_seconds[label] = round(sum(r.get("seconds_amortized", 0.0) for r in results), 1)
        for cond in CONDITIONS:
            sub = [s for s in scores if s["condition"] == cond]
            if not sub:
                continue
            summary = summarize_scores(sub, len(references), cond != "direct")
            summary["by_graph_type"] = {gid: {"n": len(g), "correct": sum(x["correct"] for x in g),
                                              "accuracy": sum(x["correct"] for x in g) / len(g)}
                                        for gid in sorted({s["graph_id"] for s in sub})
                                        for g in [[s for s in sub if s["graph_id"] == gid]]}
            if cond != "direct":
                cot_scores[label] = sub
                graphs = [s["graph"] for s in sub if s["graph"]["status"] == "scored"]
                summary.update(graph_correct_count=sum(g["correct"] for g in graphs),
                               sid_computed_count=sum(g["sid"] is not None for g in graphs),
                               finish_length=sum(not (r.get("reasoning") or {}).get("complete") for r in results if r["condition"] == cond))
                for field in STRUCTURAL_FIELDS:
                    vals = [g[field] for g in graphs if g.get(field) is not None]
                    summary["mean_" + field] = sum(vals) / len(vals) if vals else None
                st = {k: v["accuracy"] for k, v in summary["by_story_type"].items()}
                ga = summary["graph_answer"]
                gc_tot = ga.get("graph_correct_answer_correct", 0) + ga.get("graph_correct_answer_incorrect", 0)
                summary["transfer_diagnostics"] = {
                    "commonsense_minus_anticommonsense": st["commonsense"] - st["anticommonsense"] if {"commonsense", "anticommonsense"} <= set(st) else None,
                    "commonsense_minus_nonsense": st["commonsense"] - st["nonsense"] if {"commonsense", "nonsense"} <= set(st) else None,
                    "shortcut_rate": ga.get("graph_incorrect_answer_correct", 0) / len(sub),
                    "post_graph_bottleneck": ga.get("graph_correct_answer_incorrect", 0) / gc_tot if gc_tot else None,
                }
            groups[f"{label}/{cond}"] = summary
    pairs = ([("base", v) for v in TRAIN_VARIANTS] + [("original", v) for v in distillation.VARIANTS] +
             [("unfiltered", "answer_correct"), ("unfiltered", "answer_and_graph_correct"),
              ("answer_correct", "answer_and_graph_correct")])
    for label in cot_scores:
        if parts := sized(label):
            pairs += [("base", label), (label, parts[0])]
    comparisons = {f"{a}_vs_{b}": {k: mcnemar_exact(cot_scores[a], cot_scores[b], None if k == "overall" else k)
                                   for k in ("overall", "anticommonsense", "nonsense")}
                   for a, b in pairs if a in cot_scores and b in cot_scores}
    answers = [r["answer"] for r in references.values()]
    train_hours = {p.parent.name[len("train-"):]: round(read_json(p)["gpu_training_hours"], 4)
                   for p in sorted(work_dir.glob("train-*/report.json"))
                   if p.parent.name[len("train-"):] in TRAIN_VARIANTS or sized(p.parent.name[len("train-"):])}
    curve = {}
    for label in runs:
        variant, size = sized(label) or (label, None)
        if variant not in TRAIN_VARIANTS + ("base",) or f"{label}/{COT}" not in groups:
            continue
        plan_path = work_dir / f"train-{label}/plan.json"
        questions = 0 if variant == "base" else (len(read_json(plan_path)["selected_examples"]) // 2
                                                 if plan_path.is_file() else size)
        curve.setdefault(variant, []).append({"label": label, "train_questions": questions,
                                              "train_size_requested": size})
    curve = {v: sorted(rows, key=lambda r: (r["train_questions"] is None, r["train_questions"] or 0))
             for v, rows in curve.items() if v == "base" or any(r["train_size_requested"] for r in rows)}
    if set(curve) <= {"base"}:
        curve = {}
    t_manifest = read_json(work_dir / "teacher/manifest.json") if (work_dir / "teacher/manifest.json").is_file() else None
    out = {"phase": "stage3_distillation_evaluation", "generated_at_utc": now(), "groups": groups,
           "mcnemar_causal_cot": comparisons, "train_size_curve": curve,
           "no_model_baselines": {"always_yes": answers.count("yes") / len(answers),
                                  "always_no": answers.count("no") / len(answers), "random_expected": 0.5},
           "resources": {"teacher_api_cost_usd": t_manifest.get("estimated_cost_usd") if t_manifest else None,
                         "train_gpu_hours": train_hours, "eval_gpu_seconds": eval_seconds}}
    write_json(work_dir / "stage3_report.json", out)
    (work_dir / "stage3_report.md").write_text(render_markdown(out), encoding="utf-8", newline="\n")
    return out


def render_markdown(rep):
    num = lambda v: "—" if v is None else f"{v:.2f}"
    lines = ["# Etapa 3 — Avaliação da Destilação e Linhas de Base", "", "## Acurácia (%)", "",
             "| Variante | Prompt | n | Geral | Deg. 1 | Deg. 2 | Deg. 3 | Senso comum | Sem sentido | Anti-senso comum | Inválidas |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key, g in rep["groups"].items():
        label, cond = key.split("/")
        lines.append(f"| {label_text(label)} | {COND_LABELS[cond]} | {g['evaluated']} | {pct(g['accuracy'])}"
                     f" | {cell(g, 'by_rung', '1')} | {cell(g, 'by_rung', '2')} | {cell(g, 'by_rung', '3')}"
                     f" | {cell(g, 'by_story_type', 'commonsense')} | {cell(g, 'by_story_type', 'nonsense')}"
                     f" | {cell(g, 'by_story_type', 'anticommonsense')} | {g['invalid_answers']} |")
    lines += ["", "## CausalCoT: Estrutura, Atalho (G×A) e Transferência", "",
              "| Variante | Grafos certos | SHD | SID | F1 arestas | F1 consulta | G✓R✓ | G✓R✗ | G✗R✓ (atalho) | G✗R✗ | Sem grafo R✓/R✗ | Gap SC−Anti (p.p.) |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key, g in rep["groups"].items():
        label, cond = key.split("/")
        if cond == "direct":
            continue
        ga, td = g["graph_answer"], g["transfer_diagnostics"]
        lines.append(f"| {label_text(label)} | {g['graph_correct_count']}/{g['evaluated']}"
                     f" | {num(g.get('mean_shd_reversal_cost_1'))} | {num(g.get('mean_sid'))} | {pct(g.get('mean_edge_f1'))}"
                     f" | {pct(g.get('query_macro_f1_10_classes'))} | {ga.get('graph_correct_answer_correct', 0)}"
                     f" | {ga.get('graph_correct_answer_incorrect', 0)} | {ga.get('graph_incorrect_answer_correct', 0)}"
                     f" | {ga.get('graph_incorrect_answer_incorrect', 0)}"
                     f" | {ga.get('graph_unscorable_answer_correct', 0)}/{ga.get('graph_unscorable_answer_incorrect', 0)}"
                     f" | {pct(td['commonsense_minus_anticommonsense'])} |")
    if rep.get("train_size_curve"):
        lines += ["", "## CausalCoT: Curva de Tamanho do Treino", "",
                  "Subconjuntos aninhados e estratificados por degrau × tipo de história; demais hiperparâmetros fixos "
                  "(1 época, acumulação 16), logo menos questões também significam menos atualizações.", "",
                  "| Variante | Questões de treino | Geral | Inválidas | Cortadas no limite | Acerto nas válidas | Grafos certos | Horas de treino |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"]
        hours = rep["resources"]["train_gpu_hours"]
        for variant, rows in rep["train_size_curve"].items():
            for row in rows:
                g = rep["groups"][f"{row['label']}/{COT}"]
                valid = g["evaluated"] - g["invalid_answers"]
                lines.append(f"| {LABELS.get(variant, variant)} | {row['train_questions'] if row['train_questions'] is not None else '—'}"
                             f" | {pct(g['accuracy'])} | {g['invalid_answers']} | {g['finish_length']}"
                             f" | {pct(g['correct'] / valid if valid else None)} | {g['graph_correct_count']}/{g['evaluated']}"
                             f" | {num(hours.get(row['label']))} |")
    if rep["mcnemar_causal_cot"]:
        lines += ["", "## Testes Exatos de McNemar (CausalCoT)", "",
                  "| Comparação (A vs B) | Δ Geral (p.p.) | p Geral | Δ Anti-senso (p.p.) | p Anti-senso | Δ Sem sentido (p.p.) | p Sem sentido |",
                  "|---|---:|---:|---:|---:|---:|---:|"]
        fmt = lambda d: ("—", "—") if not d else (f"{d['delta_pp']:+.2f}", f"{d['p_value']:.4f}")
        for pair, scopes in rep["mcnemar_causal_cot"].items():
            if scopes["overall"]:
                cols = [v for k in ("overall", "anticommonsense", "nonsense") for v in fmt(scopes[k])]
                lines.append(f"| {pair} | " + " | ".join(cols) + " |")
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("teacher", "distill", "eval", "report"))
    p.add_argument("--work-dir", type=Path, default=ROOT / "runs/stage3")
    p.add_argument("--teacher-dir", type=Path)
    p.add_argument("--budget-usd")
    p.add_argument("--authorization-note")
    p.add_argument("--deepseek-key-file", type=Path)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--max-jobs", type=int)
    p.add_argument("--plan-only", action="store_true")
    p.add_argument("--variant", action="append", choices=ALL_VARIANTS)
    p.add_argument("--adapter", action="append", help="variante=caminho/adapter")
    p.add_argument("--backend", choices=("hf", "vllm"), default="hf")
    p.add_argument("--device", default="cuda")
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--limit", type=int)
    p.add_argument("--condition", choices=CONDITIONS, action="append")
    p.add_argument("--run", action="append", help="rotulo=diretorio[:provider] para report")
    p.add_argument("--train-size", type=int, help="Questões de treino (subconjunto aninhado); grava em train-/eval-<variante>-n<N>")
    a = p.parse_args()
    if a.command == "teacher":
        tdir = a.teacher_dir or (a.work_dir / "teacher")
        key = "" if a.plan_only else read_key(a.deepseek_key_file, "DEEPSEEK_API_KEY")
        out = run_teacher(ROOT, tdir, key, a.budget_usd, a.authorization_note, a.workers, a.max_jobs, a.plan_only)
    elif a.command == "distill":
        variants = tuple(a.variant or TRAIN_VARIANTS)
        require("base" not in variants, "Variante 'base' não passa por treino")
        out = distill(ROOT, a.work_dir, a.teacher_dir, variants, a.train_size)
    elif a.command == "eval":
        adapters = dict(item.split("=", 1) for item in (a.adapter or ()))
        out = evaluate(ROOT, a.work_dir, tuple(a.variant or ALL_VARIANTS), a.backend, a.device,
                       a.batch_size, a.limit, tuple(a.condition or CONDITIONS), adapters, a.train_size)
    else:
        out = report(ROOT, a.work_dir, a.run)
    print(json.dumps(out, ensure_ascii=False, indent=2)[:4000])


if __name__ == "__main__":
    main()
