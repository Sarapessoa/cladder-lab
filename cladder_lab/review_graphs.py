"""Reanálise versionada de formatação dos nós, sem novas chamadas às APIs."""

import argparse
import csv
import json
import re
from pathlib import Path

from .dataset import digest, read_jsonl, require, write_json, write_jsonl
from .experiment import CONDITIONS, ROOT, load_plan
from .metrics import extract_steps, score_graph, score_item, summarize_scores


def expand_identifier_words(text):
    # Apenas separadores lexicais: não adiciona sinônimos, papéis ou arestas.
    text = text.replace("_", " ")
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    return text


def review_graph(step, mapping, gold_graph):
    expanded_mapping = {label: expand_identifier_words(name) for label, name in mapping.items()}
    return score_graph(expand_identifier_words(step), expanded_mapping, gold_graph)


def review(root, run_dir):
    plan, index = load_plan(root, run_dir)
    results = read_jsonl(run_dir / "results.jsonl")
    require(len(results) == len(plan["jobs"]), "Concluir o piloto antes da reanálise final")
    require(len({row["job_id"] for row in results}) == len(results), "Resultados duplicados")
    calls_hash = digest((run_dir / "calls.jsonl").read_bytes())
    scores, changes, unresolved = [], [], []
    for result in results:
        require(result["plan_sha256"] == plan["plan_sha256"], "Resultado de outro plano")
        reference = index[result["question_id"]]
        scored = score_item(result, reference)
        scored["graph_original"] = scored["graph"]
        rationale = result.get("reasoning")
        if rationale and rationale["complete"]:
            steps = extract_steps(rationale["text"])
            if 1 in steps:
                scored["graph"] = review_graph(steps[1], reference["canonical_mapping"], reference["gold_graph"])
        if scored["graph"] != scored["graph_original"]:
            changes.append({"question_id": scored["question_id"], "provider": scored["provider"],
                            "condition": scored["condition"], "previous_status": scored["graph_original"]["status"],
                            "reviewed_status": scored["graph"]["status"], "reviewed_correct": scored["graph"].get("correct"),
                            "reviewed_shd": scored["graph"].get("shd_reversal_cost_1")})
        if result["condition"] != "direct" and scored["graph"]["status"] != "scored":
            unresolved.append({"question_id": result["question_id"], "provider": result["provider"],
                               "status": scored["graph"]["status"], "details": scored["graph"],
                               "reasoning_text": (rationale or {}).get("text"),
                               "canonical_mapping": reference["canonical_mapping"], "gold_graph": reference["gold_graph"],
                               "review_status": "pending"})
        scores.append(scored)
    groups = {}
    for model in plan["models"]:
        for condition in CONDITIONS:
            selected = [row for row in scores if row["provider"] == model["provider"] and row["condition"] == condition]
            groups[f"{model['provider']}/{condition}"] = summarize_scores(selected, len(plan["question_ids"]), condition != "direct")
    original = json.loads((run_dir / "report.json").read_text(encoding="utf-8"))
    costs = {}
    for event in read_jsonl(run_dir / "calls.jsonl"):
        if event["event"] != "finished":
            continue
        provider = event["call_id"].split("/", 1)[0]
        subtotal = costs.setdefault(provider, {"calls": 0, "estimated_cost_micro_usd": 0})
        subtotal["calls"] += 1
        subtotal["estimated_cost_micro_usd"] += event.get("cost_micro_usd") or 0
    report = {**original, "analysis_version": "node_format_v2", "groups": groups,
              "analysis_code_sha256": digest(Path(__file__).read_bytes()), "calls_sha256": calls_hash,
              "format_normalization": "Separate camelCase and snake_case words in both output and reference names; no semantic aliases inferred",
              "changed_graph_scores": len(changes), "unresolved_graphs": len(unresolved),
              "costs_by_provider": costs, "new_api_calls": 0}
    destination = run_dir / "review-v2"
    write_json(destination / "report.json", report)
    write_jsonl(destination / "scores.jsonl", scores)
    write_jsonl(destination / "graph_unresolved.jsonl", unresolved)
    with (destination / "graph_changes.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["question_id", "provider", "condition", "previous_status", "reviewed_status", "reviewed_correct", "reviewed_shd"]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(changes)
    lines = ["# Piloto: reanálise de formatação dos grafos", "",
             "Versão `node_format_v2`. As respostas, prompts e chamadas do piloto não foram alterados.",
             "Esta reanálise separa palavras em camelCase e snake_case, tanto na saída como nos nomes de referência. Não infere sinônimos nem rótulos ausentes.",
             f"Novas chamadas na reanálise: 0. Casos com pontuação/status de grafo alterado: {len(changes)}. Grafos ainda pendentes de revisão: {len(unresolved)}.",
             f"O piloto original concluiu {original['evaluations_completed']} avaliações em {original['calls_finished']} chamadas, com custo estimado de US$ {original['estimated_cost_usd_from_usage']} e teto de US$ {original['budget_usd']}.",
             "A estimativa DeepSeek usa tarifas de pico; a cobrança efetiva fora de pico pode ser menor.", "",
             "| Modelo / condição | Corretas | Total | Acurácia | Grafos interpretáveis |",
             "|---|---:|---:|---:|---:|"]
    for key, value in groups.items():
        accuracy = f"{value['accuracy']:.1%}" if value["accuracy"] is not None else "indisponível"
        lines.append(f"| {key} | {value['correct']} | {value['evaluated']} | {accuracy} | {value.get('graph_scored', 'não solicitado')} |")
    lines += ["", "## Custos estimados por provedor", "", "| Provedor | Chamadas | US$ |", "|---|---:|---:|"]
    for provider, subtotal in costs.items():
        lines.append(f"| {provider} | {subtotal['calls']} | {subtotal['estimated_cost_micro_usd'] / 1_000_000:.6f} |")
    lines += ["", "## Limites", "", "- Amostra de validação, 36 questões por modelo/condição. Não é a avaliação dos 900 itens de teste.",
              "- A regra de formatação foi desenvolvida com a validação; deve ser congelada antes da avaliação final.",
              "- O relatório original permanece em `../report.json`; alterações por item estão em `graph_changes.csv`.",
              "- Grafos não interpretáveis têm categoria própria, sem SHD inventado. SID e GED normalizado do artigo continuam pendentes.",
              "- Temperatura zero não garante repetibilidade absoluta dos provedores. O alias DeepSeek pode mudar entre datas.", ""]
    (destination / "report.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    chart_rows = []
    model_labels = {"openai": "GPT-5.4", "deepseek": "DeepSeek-V4-Pro"}
    for key, value in groups.items():
        provider, condition = key.split("/", 1)
        label = model_labels[provider] + (" · direta" if condition == "direct" else " · CausalCoT")
        percent = 100 * value["accuracy"] if value["accuracy"] is not None else 0
        color = "--chart-1" if condition == "direct" else "--chart-2"
        chart_rows.append(f'<div class="row"><span>{label}</span><div class="track"><div class="bar" style="width:{percent:.3f}%;background:var({color})"></div></div><strong>{percent:.1f}%<small>{value["correct"]}/{value["evaluated"]}</small></strong></div>')
    html = '''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;color:var(--foreground);font-family:var(--font-sans)}
.row{display:grid;grid-template-columns:195px 1fr 68px;align-items:center;gap:12px;margin-bottom:16px;font-size:13px}
.track{height:26px;background:var(--secondary);border-radius:4px;overflow:hidden}.bar{height:26px}
strong{text-align:right;font-variant-numeric:tabular-nums}small{display:block;font-size:11px;font-weight:400;color:var(--muted-foreground)}
.note{font-size:13px;line-height:1.6;color:var(--muted-foreground);margin:10px 0 0}
@media(max-width:500px){.row{grid-template-columns:125px 1fr 58px;gap:8px;font-size:12px}}
</style></head><body><div role="img" aria-label="Acurácia no piloto de validação, nas mesmas 36 questões por modelo e condição">'''
    html += "\n".join(chart_rows) + '</div><p class="note">Piloto na validação: 36 questões por condição. Os 900 itens de teste ainda não foram avaliados. A reanálise de formatação afeta somente métricas de grafo, não a acurácia das respostas.</p></body></html>'
    (destination / "accuracy.html").write_text(html, encoding="utf-8", newline="\n")
    require(digest((run_dir / "calls.jsonl").read_bytes()) == calls_hash, "Histórico de chamadas mudou durante a revisão")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Reanalisar formatação dos grafos sem executar modelos")
    parser.add_argument("--run-dir", type=Path, default=Path("runs/pilot"))
    args = parser.parse_args()
    report = review(ROOT, args.run_dir.resolve())
    print(f"Reanálise concluída: {report['changed_graph_scores']} casos alterados, nenhuma chamada de API")
