"""Tabelas do Checkpoint 2 a partir de runs/test/report.json (sem chamadas de API).

Gera docs/checkpoint2-tabelas.md com os números; a discussão fica em docs/checkpoint2.md.
"""

import argparse
import json
from pathlib import Path

from .experiment import ROOT

LABELS = {"zai": "GLM-5.3", "deepseek": "DeepSeek-V4-Pro"}
CONDITIONS = {"direct": "Direta", "causal_cot_original_six_steps": "CausalCoT"}
STORIES = (("commonsense", "Senso comum"), ("nonsense", "Sem sentido"), ("anticommonsense", "Anti-senso comum"))
# Jin et al. (2023), Tabela 2, CLadder v1.5 completo (10.112 questões).
CLADDER_TABLE2 = [("GPT-4 (artigo)", 62.03, 63.01, 62.82, 60.55, 62.27, 63.09, 60.47),
                  ("GPT-4 + CausalCoT (artigo)", 70.40, 83.35, 67.47, 62.05, 69.25, 71.58, 70.12)]


def pct(value):
    return "—" if value is None else f"{100 * value:.2f}"


def cell(group, key, value):
    entry = group.get(key, {}).get(value)
    return pct(entry["accuracy"]) if entry else "—"


def story_key(group, name):
    keys = group.get("by_story_type", {})
    return name if name in keys else next((k for k in keys if k.replace("_", "").replace("-", "") == name), name)


def build(report):
    lines = ["<!-- Gerado por python -m cladder_lab.checkpoint2; não editar à mão. -->", "",
             f"Avaliações concluídas: {report['evaluations_completed']}/{report['evaluations_planned']}"
             f" ({'completo' if report['is_complete'] else 'parcial'}). Custo estimado pelas APIs: US$ {report['estimated_cost_usd_from_usage']}.", "",
             "## Acurácia (%)", "",
             "| Modelo | Prompt | n | Geral | Degrau 1 | Degrau 2 | Degrau 3 | Senso comum | Sem sentido | Anti-senso comum |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key, group in report["groups"].items():
        provider, condition = key.split("/")
        row = [LABELS.get(provider, provider), CONDITIONS[condition], str(group["evaluated"]), pct(group["accuracy"])]
        row += [cell(group, "by_rung", str(r)) for r in (1, 2, 3)]
        row += [cell(group, "by_story_type", story_key(group, s)) for s, _ in STORIES]
        lines.append("| " + " | ".join(row) + " |")
    for name, *values in CLADDER_TABLE2:
        lines.append(f"| {name} | — | 10.112 | " + " | ".join(f"{v:.2f}" for v in values) + " |")
    lines += ["", "No artigo, a ordem das colunas de alinhamento é Comm., Nonsens., Anti-C.; aqui foi mantida a mesma ordem.", "",
              "## Validade das respostas", "", "| Modelo | Prompt | Inválidas | Incompletas |", "|---|---|---:|---:|"]
    for key, group in report["groups"].items():
        provider, condition = key.split("/")
        lines.append(f"| {LABELS.get(provider, provider)} | {CONDITIONS[condition]} | {group['invalid_answers']} | {group['incomplete_responses']} |")
    lines += ["", "## CausalCoT: grafo e consulta", "",
              "| Modelo | Cobertura do parser | Grafos corretos | F1 nós | F1 arestas | SHD médio | SID médio | Distância CLadder | F1 macro consulta |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for key, group in report["groups"].items():
        provider, condition = key.split("/")
        if condition == "direct":
            continue
        fmt = lambda v: "—" if v is None else f"{v:.2f}"
        lines.append(f"| {LABELS.get(provider, provider)} | {pct(group.get('graph_coverage'))} | {group.get('graph_correct_count', 0)}/{group['evaluated']}"
                     f" | {pct(group.get('mean_node_f1'))} | {pct(group.get('mean_edge_f1'))} | {fmt(group.get('mean_shd_reversal_cost_1'))}"
                     f" | {fmt(group.get('mean_sid'))} | {fmt(group.get('mean_cladder_public_edge_edit_distance_canonical'))} | {pct(group.get('query_macro_f1_10_classes'))} |")
    lines += ["", "Referência (Jin et al., Tabela 3, GPT-4 + CausalCoT): F1 nós 99,34; F1 arestas 97,01; distância 1,69; F1 consulta 50,65.", "",
              "## Matriz grafo × resposta (CausalCoT)", "",
              "| Modelo | Grafo certo, resposta certa | Grafo certo, resposta errada | Grafo errado, resposta certa | Grafo errado, resposta errada | Grafo não avaliável |",
              "|---|---:|---:|---:|---:|---:|"]
    for key, group in report["groups"].items():
        provider, condition = key.split("/")
        if condition == "direct":
            continue
        m = group.get("graph_answer", {})
        unscorable = m.get("graph_unscorable_answer_correct", 0) + m.get("graph_unscorable_answer_incorrect", 0)
        lines.append(f"| {LABELS.get(provider, provider)} | {m.get('graph_correct_answer_correct', 0)} | {m.get('graph_correct_answer_incorrect', 0)}"
                     f" | {m.get('graph_incorrect_answer_correct', 0)} | {m.get('graph_incorrect_answer_incorrect', 0)} | {unscorable} |")
    lines += ["", "## Acurácia por tipo de consulta (%)", "", "| Consulta | " + " | ".join(
        f"{LABELS.get(k.split('/')[0])} {CONDITIONS[k.split('/')[1]]}" for k in report["groups"]) + " |",
              "|---|" + "---:|" * len(report["groups"])]
    queries = sorted({q for g in report["groups"].values() for q in g.get("by_query_type", {})})
    for q in queries:
        lines.append(f"| {q} | " + " | ".join(cell(g, "by_query_type", q) for g in report["groups"].values()) + " |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Tabelas do Checkpoint 2")
    parser.add_argument("--report", type=Path, default=ROOT / "runs/test/report.json")
    parser.add_argument("--output", type=Path, default=ROOT / "docs/checkpoint2-tabelas.md")
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    args.output.write_text(build(report), encoding="utf-8", newline="\n")
    print(args.output)


if __name__ == "__main__":
    main()
