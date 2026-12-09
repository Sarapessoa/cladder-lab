"""Releitura v4 dos grafos que a v3 não conseguiu ler (análise post-hoc).

A v3 (graph_parser.parse_graph + evaluation.score_v3) segue congelada: ela faz parte do protocolo
registrado em runs/test-v2/plan.json e não é alterada aqui. A v4 é aplicada só quando a v3 não lê o
grafo (status diferente de 'parsed'). Ela não consulta as arestas gold nem a resposta: usa os nomes das
variáveis do enunciado (canonical_mapping) e as declarações do próprio modelo. O grafo só é aceito
quando todos os nomes casam com uma única variável. As regras são genéricas, sem aliases por história.

A v4 foi escrita depois de ver os grafos ilegíveis das avaliações de teste. Por isso ela é uma
análise post-hoc, e os relatórios mostram as duas leituras lado a lado.
"""

import argparse
import difflib
import json
import re
from collections import Counter
from pathlib import Path

from .dataset import read_jsonl
from .evaluation import read_json, score_v3
from .experiment import ROOT
from .graph_parser import extract_steps
from .review_structural import score_parsed_graph


READ_STOPWORDS = {"the", "a", "an", "of", "to", "my", "s", "status", "is", "being", "has", "have", "having"}
GRAPH_MARKERS = re.compile(r"(?i)(?:causal\s+graph(?:\s+is)?|causal\s+edges|graph\s+is|graph)\s*:?[ \t]*")


def read_words(text):
    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text)
    text = text.replace("_", " ").replace("'s", "").replace("’s", "")
    words = [w for w in re.sub(r"[^A-Za-z0-9 ]", " ", text).casefold().split() if w not in READ_STOPWORDS]
    # Plural simples (confounder × confounders); a mesma regra vale para os dois lados da comparação.
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words]


def clean_math(text):
    text = text.replace("\\rightarrow", "->").replace("\\to", "->").replace("→", "->").replace("⟶", "->")
    text = re.sub(r"\\[()\[\]]", " ", text)
    text = text.replace("\\ ", " ").replace("\\,", " ").replace("\\;", " ").replace("\\_", "_")
    return re.sub(r"[`*$]", "", text)


def model_declarations(text):
    """Símbolos definidos pelo próprio modelo: 'S: nome', 'Let X = nome; V2 = nome' ou 'nome (S)'. Vale a primeira definição."""
    found = {}
    symbol = r"([A-Za-z](?:_\{?[A-Za-z0-9]+\}?|\d+)?)"
    for match in re.finditer(r"(?im)(?:^[\s\-•]*|;\s*|\blet\s+)\(?\s*" + symbol + r"\s*\)?\s*[:=]\s*([^\n,;]+)", text):
        found.setdefault(match.group(1).replace("{", "").replace("}", ""), match.group(2))
    for match in re.finditer(r"([A-Za-z][A-Za-z'/\- ]+?)\s*\(\s*([A-Z](?:_?[A-Za-z0-9]+)?)\s*\)", text):
        found.setdefault(match.group(2), match.group(1))
    return found


def match_variable(value, reference_names):
    """Casa um nome com exatamente uma variável do enunciado; devolve (rótulo, regra) ou (None, motivo)."""
    words = read_words(value)
    if not words:
        return None, "empty_name"
    for rule, test in (("same_words", lambda w, v: w == v),
                       ("contained_words", lambda w, v: set(w) <= set(v) or set(v) <= set(w))):
        hits = [label for label, name in reference_names.items() if test(words, read_words(name))]
        if len(hits) == 1:
            return hits[0], rule
        if len(hits) > 1:
            return None, "ambiguous_name"
    joined = " ".join(words)
    ratios = sorted(((difflib.SequenceMatcher(None, joined, " ".join(read_words(name))).ratio(), label)
                     for label, name in reference_names.items()), reverse=True)
    runner_up = ratios[1][0] if len(ratios) > 1 else 0.0
    if ratios and (ratios[0][0] >= 0.85 > runner_up or ratios[0][0] >= 0.75 and runner_up < 0.5):
        return ratios[0][1], "spelling"
    overlap = [label for label, name in reference_names.items() if set(words) & set(read_words(name))]
    if len(overlap) == 1:
        return overlap[0], "shared_word"
    return None, "ambiguous_name" if overlap else "unknown_name"


def step_one_text(text):
    """Passo 1 mesmo quando extract_steps desiste (cabeçalhos de passo repetidos mais adiante)."""
    match = re.search(r"(?is)Step\s*1\b[^\n]*\n(.*?)(?=^\s*[#>*_ ]*Step\s*2\b|\Z)", text, re.M)
    return match.group(1).strip() if match else ""


def reread_graph(step, full_text, reference_names):
    step = step or step_one_text(full_text)
    if not step.strip():
        return {"status": "missing_step_1", "reader": "v4"}
    cleaned = clean_math(step)
    declared = model_declarations(cleaned)
    for symbol, name in model_declarations(clean_math(full_text)).items():
        declared.setdefault(symbol, name)

    def resolve(value):
        value = re.sub(r"\(.*?\)", "", value).strip().strip("\"'.: ")
        value = re.sub(r"^[\s\-•\d.)]+", "", value).strip()
        exact_name = any(read_words(value) == read_words(name) for name in reference_names.values())
        if value in declared and not exact_name:
            label, rule = match_variable(declared[value], reference_names)
            if label:
                return label, f"model_declaration:{value}={declared[value].strip()}/{rule}"
        label, rule = match_variable(value, reference_names)
        return label, rule

    markers = list(GRAPH_MARKERS.finditer(cleaned))
    windows = ([("after_last_graph_marker", cleaned[markers[-1].end():])] if markers else []) + [("whole_step_1", cleaned)]
    attempts = []
    for selection, window in windows:
        edges, aligned, unresolved = set(), [], []
        for segment in re.split(r"[,;\n]", window):
            segment = re.sub(r"\(.*?\)", "", segment)
            if "->" not in segment:
                continue
            parts = segment.split("->")
            if ":" in parts[0]:
                parts[0] = parts[0].rsplit(":", 1)[-1]
            if any(not part.strip() for part in parts):
                continue
            resolved = []
            for part in parts:
                label, rule = resolve(part)
                (aligned if label else unresolved).append({"text": part.strip(), "canonical_node": label, "method": rule})
                resolved.append(label)
            if all(resolved):
                edges.update(zip(resolved, resolved[1:]))
        result = {"reader": "v4", "selection": selection, "selected_text": window.strip(), "alignments": aligned,
                  "edges": [list(edge) for edge in sorted(edges)]}
        if edges and not unresolved:
            return {**result, "status": "parsed"}
        attempts.append({**result, "unresolved": unresolved})
    last = attempts[-1]
    return {**last, "status": "unresolved_nodes_or_format" if last["unresolved"] else "missing_edges", "attempts": len(attempts)}


def score_v4(result, reference, aliases):
    """score_v3 + releitura v4 quando a v3 não lê o grafo. Guarda a leitura v3 em graph['v3_status']."""
    scored = score_v3(result, reference, aliases)
    graph = scored.get("graph")
    if not graph:
        return scored
    if graph["status"] == "scored":
        scored["graph"] = {**graph, "reader": "v3"}
        return scored
    if result["condition"] == "direct" or not (result.get("reasoning") or {}).get("complete"):
        return scored  # raciocínio truncado ou pergunta direta: não há passo 1 para reler
    steps = extract_steps(result["reasoning"]["text"])
    reread = reread_graph(steps.get(1, ""), result["reasoning"]["text"], reference["canonical_mapping"])
    if reread["status"] == "parsed":
        scored["graph"] = {**score_parsed_graph(reread, reference), "reader": "v4", "v3_status": graph["status"]}
    else:
        scored["graph"] = {**graph, "reader": "none", "v3_status": graph["status"], "v4": reread}
    return scored


def graph_answer(scores):
    """Matriz grafo × resposta (CausalCoT): G/A = grafo certo/resposta certa, ~G = grafo errado; 'unread' = sem grafo."""
    cells = Counter()
    for s in scores:
        g = s["graph"]
        key = "unread" if g["status"] != "scored" else ("G" if g["correct"] else "~G") + ("/A" if s["correct"] else "/~A")
        cells[key] += 1
    return {k: cells.get(k, 0) for k in ("G/A", "~G/A", "G/~A", "~G/~A", "unread")}


def compare(root, runs):
    """Compara a leitura v3 com a v3+v4 para cada execução CausalCoT. Não altera nenhum arquivo de execução."""
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
    aliases = read_json(root / "config/node-aliases-v3.json")
    report = {"analysis_version": "graph_reread_v4", "runs": {}}
    for label, spec in runs.items():
        path, _, provider = spec.partition(":")
        results = [r for r in read_jsonl(Path(path) / "results.jsonl")
                   if r["condition"] != "direct" and (not provider or r["provider"] == provider)]
        v3 = [score_v3(r, references[r["question_id"]], aliases) for r in results]
        v4 = [score_v4(r, references[r["question_id"]], aliases) for r in results]
        rungs = sorted({references[s["question_id"]]["rung"] for s in v4})
        report["runs"][label] = {
            "n": len(results),
            "v3": graph_answer(v3), "v4": graph_answer(v4),
            "v4_by_rung": {str(rung): graph_answer([s for s in v4 if references[s["question_id"]]["rung"] == rung]) for rung in rungs},
            "v3_unread_status": dict(Counter(s["graph"]["status"] for s in v3 if s["graph"]["status"] != "scored")),
            "v4_unread_status": dict(Counter(s["graph"]["status"] for s in v4 if s["graph"]["status"] != "scored")),
            "v4_rescued": sum(s["graph"].get("reader") == "v4" for s in v4),
            "v4_unread_question_ids": sorted(s["question_id"] for s in v4 if s["graph"]["status"] != "scored"),
        }
    return report


def write_markdown(report, path):
    lines = ["# Releitura v4 dos grafos (post-hoc)", "",
             "Leitura v3 congelada × v3 + releitura v4 dos grafos que a v3 não leu. CausalCoT apenas.", "",
             "| Execução | Leitura | Grafo certo / resposta certa | Grafo errado / resposta certa | Grafo certo / resposta errada | Grafo errado / resposta errada | Sem grafo |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for label, run in report["runs"].items():
        for reader in ("v3", "v4"):
            m = run[reader]
            lines.append(f"| {label} | {reader} | {m['G/A']} | {m['~G/A']} | {m['G/~A']} | {m['~G/~A']} | {m['unread']} |")
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", action="append", required=True, help="rótulo=diretório[:provider]")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    runs = dict(spec.split("=", 1) for spec in args.run)
    report = compare(ROOT, runs)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "graph-reread-v4.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    write_markdown(report, args.out / "graph-reread-v4.md")
    for label, run in report["runs"].items():
        print(label, "v3", run["v3"], "v4", run["v4"])


if __name__ == "__main__":
    main()
