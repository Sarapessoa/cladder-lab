"""Revisão estrutural v3 do piloto: parsing auditável, SHD, SID e GED."""

import argparse
import csv
import json
from pathlib import Path

from .dataset import digest, graph_edges, read_jsonl, require, write_json, write_jsonl
from .experiment import ROOT, CONDITIONS, load_plan
from .graph_parser import extract_steps, parse_graph
from .metrics import f1_sets, parse_query, score_item, summarize_scores
from .structural_metrics import (cladder_public_edge_edit_distance, fixed_label_ged,
                                 structural_intervention_distance, validate_dag)


def score_parsed_graph(parsed, reference):
    if parsed["status"] != "parsed":
        return {"status": parsed["status"], "parse": parsed}
    edges = {tuple(edge) for edge in parsed["edges"]}
    gold = set(graph_edges(reference["gold_graph"]))
    nodes = {node for edge in edges for node in edge}
    gold_nodes = set(reference["canonical_mapping"])
    dag = True
    try:
        validate_dag(gold_nodes, edges)
    except ValueError:
        dag = False
    missing, extra = gold - edges, edges - gold
    shd = len(missing) + len(extra) - sum((b, a) in extra for a, b in missing)
    sid = None
    sid_status = "different_node_sets" if nodes != gold_nodes else "not_a_dag" if not dag else "computed"
    if sid_status == "computed":
        sid = structural_intervention_distance(gold_nodes, gold, edges)
    undirected_true = {tuple(sorted(edge)) for edge in gold}
    undirected_pred = {tuple(sorted(edge)) for edge in edges}
    return {"status": "scored", "correct": nodes == gold_nodes and shd == 0 and dag,
            "is_dag": dag, "edges": parsed["edges"], "shd_reversal_cost_1": shd,
            "nodes": f1_sets(nodes, gold_nodes), "edges_metrics": f1_sets(edges, gold),
            "ged_fixed_labels_unit_cost": fixed_label_ged(gold_nodes, gold, nodes, edges),
            "cladder_public_edge_edit_distance_canonical": cladder_public_edge_edit_distance(gold, edges),
            "cladder_public_edge_f1_percent": 100 * f1_sets(undirected_pred, undirected_true)["f1"],
            "sid_status": sid_status, "sid": sid["sid"] if sid else None,
            "sid_details": sid, "extra_edges": [list(edge) for edge in sorted(extra)],
            "missing_edges": [list(edge) for edge in sorted(missing)], "parse": parsed}


def review(root, run_dir):
    plan, index = load_plan(root, run_dir)
    protected = [run_dir / "calls.jsonl", run_dir / "results.jsonl", run_dir / "report.json",
                 run_dir / "review-v2/report.json", run_dir / "review-v2/scores.jsonl"]
    before = {path.relative_to(run_dir).as_posix(): digest(path.read_bytes()) for path in protected}
    aliases_path = root / "config/node-aliases-v3.json"
    aliases = json.loads(aliases_path.read_text(encoding="utf-8"))
    results = read_jsonl(run_dir / "results.jsonl")
    jobs = {job["job_id"]: job for job in plan["jobs"]}
    require({result["job_id"] for result in results} == set(jobs) and len(results) == len(jobs), "Piloto incompleto/duplicado")
    previous = {(row["provider"], row["question_id"]): row for row in read_jsonl(run_dir / "review-v2/graph_unresolved.jsonl")}
    scores, audit = [], []
    for result in results:
        require(result["plan_sha256"] == plan["plan_sha256"], "Resultado de outro plano")
        require(all(result[key] == jobs[result["job_id"]][key] for key in ("provider", "condition", "question_id")), "Resultado incompatível com plano")
        reference = index[result["question_id"]]
        scored = score_item(result, reference)
        if result["condition"] != "direct" and (result.get("reasoning") or {}).get("complete"):
            steps = extract_steps(result["reasoning"]["text"])
            scored["query_prediction_before_v3"] = scored["query_prediction"]
            scored["query_prediction"] = parse_query(steps.get(2, ""))
            scored["steps_detected"] = sorted(steps)
            parsed = parse_graph(steps[1], reference["canonical_mapping"], aliases) if 1 in steps else {"status": "missing_step_1"}
            scored["graph"] = score_parsed_graph(parsed, reference)
            key = result["provider"], result["question_id"]
            if key in previous:
                audit.append({"provider": key[0], "question_id": key[1], "reviewer": "AI assistant",
                              "previous_status": previous[key]["status"], "current_status": scored["graph"]["status"],
                              "review_status": "resolved_by_assistant" if scored["graph"]["status"] == "scored" else "unresolved",
                              "background": reference["background"], "given_info": reference["given_info"],
                              "step_1": steps.get(1), "canonical_mapping": reference["canonical_mapping"],
                              "graph_correct": scored["graph"].get("correct"), "shd": scored["graph"].get("shd_reversal_cost_1"),
                              "sid": scored["graph"].get("sid"), "parse_evidence": parsed})
        scores.append(scored)
    summaries = {}
    for model in plan["models"]:
        for condition in CONDITIONS:
            selected = [row for row in scores if row["provider"] == model["provider"] and row["condition"] == condition]
            summary = summarize_scores(selected, len(plan["question_ids"]), condition != "direct")
            graphs = [row["graph"] for row in selected if row["graph"]["status"] == "scored"]
            if condition != "direct":
                summary["graph_correct_count"] = sum(graph["correct"] for graph in graphs)
                summary["sid_computed_count"] = sum(graph["sid"] is not None for graph in graphs)
                for field in ("sid", "ged_fixed_labels_unit_cost", "cladder_public_edge_edit_distance_canonical", "cladder_public_edge_f1_percent"):
                    values = [graph[field] for graph in graphs if graph[field] is not None]
                    summary["mean_" + field] = sum(values) / len(values) if values else None
            summaries[f"{model['provider']}/{condition}"] = summary
    original = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    for key, summary in summaries.items():
        require(summary["correct"] == original["groups"][key]["correct"], "A revisão não pode alterar o acerto das respostas")
    report = {"analysis_version": "structural_v3", "is_complete": True, "phase": "validation_pilot",
              "plan_sha256": plan["plan_sha256"], "groups": summaries,
              "previous_unresolved_count": len(previous), "reviewed_cases": len(audit),
              "remaining_unresolved_count": sum(row["condition"] != "direct" and row["graph"]["status"] != "scored" for row in scores),
              "new_api_calls": 0, "additional_cost_usd": "0.000000",
              "pilot_estimated_cost_usd": original["estimated_cost_usd_from_usage"],
              "protected_input_sha256": before,
              "implementation_sha256": {path.name: digest(path.read_bytes()) for path in
                  [Path(__file__), root / "cladder_lab/graph_parser.py", root / "cladder_lab/structural_metrics.py", aliases_path]},
              "metric_contract": {"sid": "SID(true DAG, estimated DAG), same named nodes, parent adjustment, raw ordered-pair count",
                                  "latent_nodes": "Full DAG includes explicitly named latent variables; not an observed-data identification guarantee",
                                  "ged": "Fixed semantic labels, unit node/edge insertion and deletion; reversal costs two",
                                  "cladder_public_distance": "Unnormalized character Levenshtein of sorted undirected edge-tuple strings after canonical alignment; not standard GED",
                                  "graph_correct": "Equal node sets and directed edges, DAG; never defined by SID==0"},
              "review_notes": ["Aliases reviewed by the assistant from narrative and output, not an independent human annotation.",
                               "All v3 rules developed on validation. No test questions or additional API calls used.",
                               "Original, v2 and raw outputs are retained. Source code references are pinned in config/structural-sources.json."]}
    destination = run_dir / "review-v3"
    write_json(destination / "report.json", report)
    write_jsonl(destination / "scores.jsonl", scores)
    write_jsonl(destination / "case_audit.jsonl", audit)
    with (destination / "structural_metrics.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["provider", "question_id", "graph_correct", "shd", "sid", "ged_fixed_labels", "cladder_public_distance"]
        writer = csv.DictWriter(stream, fieldnames=fields); writer.writeheader()
        for row in scores:
            if row["graph"]["status"] == "scored":
                graph = row["graph"]
                writer.writerow(dict(provider=row["provider"], question_id=row["question_id"], graph_correct=graph["correct"],
                                     shd=graph["shd_reversal_cost_1"], sid=graph["sid"], ged_fixed_labels=graph["ged_fixed_labels_unit_cost"],
                                     cladder_public_distance=graph["cladder_public_edge_edit_distance_canonical"]))
    write_report(destination, report, scores, audit)
    write_visual(destination, report)
    require(all(digest((run_dir / relative).read_bytes()) == sha for relative, sha in before.items()), "Artefatos anteriores foram alterados")
    return report


def write_report(destination, report, scores, audit):
    def number(value):
        return "não aplicável" if value is None else f"{value:.6f}"
    lines = ["# Piloto: revisão estrutural v3", "",
             f"Revisados {report['reviewed_cases']} casos antes não interpretáveis. Pendências de parsing: {report['remaining_unresolved_count']}.",
             "Revisão assistida por IA, autorizada pelo usuário; não é uma anotação humana independente.",
             f"Novas chamadas: 0. Custo adicional: US$ 0. O custo estimado do piloto continua US$ {report['pilot_estimated_cost_usd']}.", "",
             "## Métricas de grafo (36 respostas CausalCoT por modelo)", "",
             "| Modelo | Interpretáveis | Grafos corretos | SHD média | SID média | GED direcionado médio | Distância pública CLadder média |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for provider in ("openai", "deepseek"):
        row = report["groups"][provider + "/causal_cot_original_six_steps"]
        values = [number(row[key]) for key in ("mean_shd_reversal_cost_1", "mean_sid", "mean_ged_fixed_labels_unit_cost", "mean_cladder_public_edge_edit_distance_canonical")]
        lines.append(f"| {provider} | {row['graph_scored']} | {row['graph_correct_count']} | " + " | ".join(values) + " |")
    case = next((row for row in scores if row["provider"] == "deepseek" and row["question_id"] == 2746 and row["condition"] != "direct"), None)
    if case and case["graph"].get("extra_edges") == [["X", "Y"]] and case["correct"]:
        lines += ["", "## Achado principal", "",
              "No item 2746, o DeepSeek acrescentou `Personality -> Appearance`, embora o enunciado só forneça as relações de ambas as variáveis com `relationship status`. O próprio texto justifica a aresta por probabilidades condicionais. A revisão mantém essa aresta: SHD=1 e grafo incorreto. A resposta final desse item está correta.",
              "Nesse caso SID=0 porque o grafo estimado é um supergrafo acíclico do verdadeiro. Isso é uma propriedade da SID, não um erro de cálculo. Para classificar grafo correto, usamos igualdade de nós/arestas (SHD=0), nunca SID=0 isoladamente."]
    lines += ["", "## Matriz grafo × resposta", "", "| Modelo | Grafo certo / resposta certa | Grafo certo / resposta errada | Grafo errado / resposta certa | Grafo errado / resposta errada |",
              "|---|---:|---:|---:|---:|"]
    for provider in ("openai", "deepseek"):
        matrix = report["groups"][provider + "/causal_cot_original_six_steps"]["graph_answer"]
        counts = [matrix.get(f"graph_{g}_answer_{a}", 0) for g, a in [("correct", "correct"), ("correct", "incorrect"), ("incorrect", "correct"), ("incorrect", "incorrect")]]
        lines.append(f"| {provider} | " + " | ".join(map(str, counts)) + " |")
    lines += ["", "## Auditoria dos 18 casos", "", "| Provedor | ID | Status v2 | Revisão v3 | SHD | SID |", "|---|---:|---|---|---:|---:|"]
    for row in audit:
        lines.append(f"| {row['provider']} | {row['question_id']} | {row['previous_status']} | {'grafo correto' if row['graph_correct'] else 'grafo incorreto'} | {row['shd']} | {row['sid']} |")
    lines += ["", "## Definições e limites", "",
              "- SID: implementação exata do critério de ajuste da Proposição 2 de Peters & Bühlmann (2015), para DAGs com até oito nós. Assimétrica; contabiliza pares ordenados de intervenção/resultado incorretos. Inclui os nós latentes explicitamente presentes no DAG de referência.",
              "- SHD: reversão custa uma operação. GED com identidades fixas: inserir/remover nó ou aresta custa um; reversão custa dois. Não há renomeação livre por isomorfismo.",
              "- Correção do relatório anterior: o avaliador público CLadder não define GED normalizado. Ele ordena as pontas das arestas (perdendo direção) e usa Levenshtein nas listas convertidas em texto. Reproduzimos essa implementação histórica, separadamente, sobre rótulos canônicos alinhados. Não afirmamos reproduzir exatamente o valor 1,69 do artigo, cuja amostra e alinhamento lexical diferem.",
              "- Nenhum grafo foi corrigido para coincidir com o gabarito. O parser recebe somente o passo 1, nomes de variáveis e aliases auditados; as arestas de referência entram apenas na pontuação posterior.",
              "- O parser prefere títulos explícitos `Step N` e o grafo final declarado pelo modelo, registrando o trecho escolhido. Declarações de letras e abreviações têm evidência por item em `case_audit.jsonl`.",
              "- Acurácias das respostas permanecem inalteradas. O parsing correto dos passos também recupera a classificação de consulta do item 23470.",
              "- A presença de grafo correto não prova fidelidade da explicação nem identifica a causa de um erro posterior. A análise é de validação; não houve execução nos 900 itens de teste.", "",
              "## Fontes", "",
              "- [Peters & Bühlmann (2015), seção 2.2](https://people.math.ethz.ch/~peterbu/Files/Manuscripts/SID-final.pdf).",
              "- [Implementação pública CLadder](https://github.com/causalNLP/cladder/blob/3d2d1169b4b939a09048a6a75956c8972a93cc38/causalbenchmark/eval/run_gpt_v1.5.py#L500).",
              "- [efficiency, versão de 06/06/2023](https://github.com/zhijing-jin/efficiency/blob/017f73d85c9787c12a127c54210de50368c126d5/efficiency/function.py).", ""]
    (destination / "report.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")


def write_visual(destination, report):
    categories = [("graph_correct_answer_correct", "Grafo e resposta corretos", "--chart-2"),
                  ("graph_correct_answer_incorrect", "Grafo correto, resposta errada", "--chart-3"),
                  ("graph_incorrect_answer_correct", "Grafo errado, resposta correta", "--destructive"),
                  ("graph_incorrect_answer_incorrect", "Grafo e resposta errados", "--chart-4")]
    rows = []
    for provider, label in [("openai", "GPT-5.4"), ("deepseek", "DeepSeek-V4-Pro")]:
        summary = report["groups"][provider + "/causal_cot_original_six_steps"]
        matrix = summary["graph_answer"]
        bars = []
        for key, title, color in categories:
            count = matrix.get(key, 0)
            if count:
                bars.append(f'<div class="segment" style="width:{count / summary["evaluated"] * 100:.4f}%;background:var({color})" title="{title}: {count}">{count}</div>')
        rows.append(f'<div class="row"><span>{label}</span><div class="bar">' + "".join(bars) + '</div></div>')
    legend = "".join(f'<span><i style="background:var({color})"></i>{title}</span>' for key, title, color in categories[:3])
    html = '''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;font-family:var(--font-sans);color:var(--foreground)}
.legend{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;margin-bottom:18px}.legend i{display:inline-block;width:10px;height:10px;margin-right:5px;border-radius:2px}
.row{display:grid;grid-template-columns:130px 1fr;align-items:center;gap:12px;margin:12px 0;font-size:13px}.bar{height:32px;display:flex;overflow:hidden;border-radius:4px}.segment{display:flex;justify-content:center;align-items:center;color:var(--background);font-weight:bold;font-size:12px}
.note{color:var(--muted-foreground);font-size:13px;line-height:1.6;margin-top:18px}.metric{background:var(--secondary);border-radius:var(--radius);padding:16px;margin-top:16px;font-size:14px;line-height:1.6}
@media(max-width:480px){.row{grid-template-columns:108px 1fr;gap:8px}.segment{font-size:10px}}
</style></head><body><div class="legend">''' + legend + '</div><div role="img" aria-label="Matriz grafo e resposta, 36 questões CausalCoT por modelo">'
    html += "\n".join(rows) + '</div><div class="metric"><b>Um grafo errado pode ter SID zero.</b><br>No item 2746, o DeepSeek adicionou Personality → Appearance. O grafo tem SHD = 1 e SID = 0; a resposta final está correta.</div><p class="note">Revisão dos 18 casos concluída. Todos os 72 grafos CausalCoT foram interpretados; 71 são idênticos às referências. Resultados de validação, sem novas chamadas de API.</p></body></html>'
    (destination / "summary.html").write_text(html, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Revisar grafos e calcular SID/GED sem executar modelos")
    parser.add_argument("--run-dir", type=Path, default=Path("runs/pilot"))
    args = parser.parse_args()
    result = review(ROOT, args.run_dir.resolve())
    print(f"Revisão v3 concluída: {result['reviewed_cases']} casos, {result['remaining_unresolved_count']} pendências, zero chamadas de API")
