"""Métricas do piloto, com cobertura explícita de parsing e alinhamento de nós."""

import re
from collections import Counter

from .dataset import QUERY_RUNGS, graph_edges, validate_graph


QUERY_NAMES = {
    "marginal": ("marginal probability",),
    "correlation": ("conditional probability",),
    "exp_away": ("explaining away effect",),
    "backadj": ("backdoor adjustment set",),
    "ate": ("average treatment effect", "ate"),
    "collider_bias": ("collider bias",),
    "det-counterfactual": ("normal counterfactual question", "deterministic counterfactual", "counterfactual probability"),
    "ett": ("average treatment effect on treated", "average treatment effect on the treated", "att", "ett"),
    "nde": ("natural direct effect", "nde"),
    "nie": ("natural indirect effect", "nie"),
}


def parse_answer(text):
    cleaned = text.strip().strip('`* _"\'').strip()
    match = re.fullmatch(r"(yes|no)[.!]?", cleaned, re.IGNORECASE)
    return match.group(1).lower() if match else None


def extract_steps(text):
    header = re.compile(r"(?im)^\s*(?:#{1,6}\s*)?(?:\*\*)?(?:Step\s+)?([1-6])\s*[).:]\s*")
    matches = list(header.finditer(text))
    if len({m.group(1) for m in matches}) != len(matches):
        return {}
    return {int(match.group(1)): text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            for i, match in enumerate(matches)}


def parse_query(text):
    normalized = re.sub(r"[-_]", " ", text.lower())
    # Casar expressões longas primeiro impede que ATT seja interpretado como ATE.
    aliases = sorted(((alias, key) for key, values in QUERY_NAMES.items() for alias in values), reverse=True, key=lambda pair: len(pair[0]))
    found = set()
    for alias, key in aliases:
        pattern = r"\b" + re.escape(alias) + r"\b"
        if re.search(pattern, normalized):
            found.add(key)
            normalized = re.sub(pattern, " ", normalized)
    return next(iter(found)) if len(found) == 1 else None


def node_name(text):
    value = re.sub(r"[`*_\"'\[\]{}]", "", text).strip().strip(". ")
    value = re.sub(r"^(?:[-•]\s*|\d+[).]\s*)", "", value)
    value = re.sub(r"^(?:the|a|an)\s+", "", value, flags=re.IGNORECASE)
    return " ".join(value.casefold().split())


def f1_sets(predicted, gold):
    intersection = len(predicted & gold)
    precision = intersection / len(predicted) if predicted else 0.0
    recall = intersection / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def score_graph(step, mapping, gold_graph):
    names = {}
    for key, value in mapping.items():
        normalized = node_name(value)
        if normalized in names:
            return {"status": "ambiguous_reference_names"}
        names[normalized] = key
    # Não presumir que X/Y/Z inventados pelo modelo sejam os rótulos oficiais.
    aliases = {}
    for alias, definition in re.findall(r"\b([A-Z]\d*)\s*=\s*([^,;\n]+)", step):
        resolved = names.get(node_name(definition))
        if resolved:
            if alias.casefold() in aliases and aliases[alias.casefold()] != resolved:
                return {"status": "ambiguous_model_alias"}
            aliases[alias.casefold()] = resolved
    def resolve(value):
        normalized = node_name(value)
        return aliases.get(normalized, names.get(normalized))
    edges = set()
    errors = []
    for part in re.split(r"[,;\n]", step.replace("→", "->")):
        if "->" not in part:
            continue
        if part.count("->") != 1:
            errors.append(part.strip())
            continue
        left, right = part.split("->")
        if ":" in left:
            left = left.rsplit(":", 1)[-1]
        a, b = resolve(left), resolve(right)
        if a is None or b is None:
            errors.append(part.strip())
        else:
            edges.add((a, b))
    if errors:
        return {"status": "unresolved_nodes_or_format", "unresolved": errors}
    if not edges:
        return {"status": "missing_edges"}
    gold = set(graph_edges(gold_graph))
    predicted_nodes = {node for edge in edges for node in edge}
    missing, extra = gold - edges, edges - gold
    reversals = sum((b, a) in extra for a, b in missing)
    dag = True
    try:
        validate_graph(",".join(f"{a}->{b}" for a, b in edges), mapping)
    except ValueError:
        dag = False
    return {"status": "scored", "is_dag": dag, "edges": [list(edge) for edge in sorted(edges)],
            "correct": edges == gold and dag, "shd_reversal_cost_1": len(missing) + len(extra) - reversals,
            "nodes": f1_sets(predicted_nodes, set(mapping)), "edges_metrics": f1_sets(edges, gold)}


def score_item(result, reference):
    final = result.get("final") or {}
    answer = parse_answer(final.get("text", "")) if final.get("complete") else None
    scored = {"question_id": reference["question_id"], "provider": result["provider"],
              "condition": result["condition"], "rung": reference["rung"],
              "story_type": reference["story_type"], "query_type": reference["query_type"],
              "answer": answer, "answer_valid": answer is not None, "correct": answer == reference["answer"],
              "response_complete": bool(final.get("complete")), "query_prediction": None,
              "graph": {"status": "not_requested"}}
    if result["condition"] != "direct":
        rationale = result.get("reasoning") or {}
        if not rationale.get("complete"):
            scored["graph"] = {"status": "incomplete_reasoning"}
        else:
            steps = extract_steps(rationale["text"])
            scored["steps_detected"] = sorted(steps)
            scored["query_prediction"] = parse_query(steps.get(2, ""))
            scored["graph"] = score_graph(steps[1], reference["canonical_mapping"], reference["gold_graph"]) if 1 in steps else {"status": "missing_step_1"}
    return scored


def summarize_scores(rows, planned_count, graph_requested):
    correct = sum(row["correct"] for row in rows)
    summary = {"planned": planned_count, "evaluated": len(rows), "pending": planned_count - len(rows),
               "correct": correct, "accuracy": correct / len(rows) if rows else None,
               "invalid_answers": sum(not row["answer_valid"] for row in rows),
               "incomplete_responses": sum(not row["response_complete"] for row in rows)}
    summary["by_rung"] = {}
    summary["by_story_type"] = {}
    summary["by_query_type"] = {}
    for field in ("rung", "story_type", "query_type"):
        for value in sorted({row[field] for row in rows}):
            selected = [row for row in rows if row[field] == value]
            summary[f"by_{field}"][str(value)] = {"n": len(selected), "correct": sum(row["correct"] for row in selected),
                                                 "accuracy": sum(row["correct"] for row in selected) / len(selected)}
    if graph_requested:
        graph_rows = [row for row in rows if row["graph"]["status"] == "scored"]
        summary["graph_status"] = dict(Counter(row["graph"]["status"] for row in rows))
        summary["graph_scored"] = len(graph_rows)
        summary["graph_coverage"] = len(graph_rows) / len(rows) if rows else None
        summary["mean_shd_reversal_cost_1"] = sum(row["graph"]["shd_reversal_cost_1"] for row in graph_rows) / len(graph_rows) if graph_rows else None
        summary["mean_node_f1"] = sum(row["graph"]["nodes"]["f1"] for row in graph_rows) / len(graph_rows) if graph_rows else None
        summary["mean_edge_f1"] = sum(row["graph"]["edges_metrics"]["f1"] for row in graph_rows) / len(graph_rows) if graph_rows else None
        matrix = Counter()
        for row in rows:
            graph = row["graph"]
            g = "correct" if graph.get("correct") else "incorrect" if graph["status"] == "scored" else "unscorable"
            matrix[f"graph_{g}_answer_{'correct' if row['correct'] else 'incorrect'}"] += 1
        summary["graph_answer"] = dict(matrix)
        scores = []
        for label in QUERY_RUNGS:
            tp = sum(row["query_type"] == label and row["query_prediction"] == label for row in rows)
            fp = sum(row["query_type"] != label and row["query_prediction"] == label for row in rows)
            fn = sum(row["query_type"] == label and row["query_prediction"] != label for row in rows)
            scores.append(2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else 0.0)
        summary["query_macro_f1_10_classes"] = sum(scores) / len(scores) if rows else None
        summary["query_parse_coverage"] = sum(row["query_prediction"] is not None for row in rows) / len(rows) if rows else None
    return summary
