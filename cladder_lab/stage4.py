"""Etapa 4 — explicabilidade: onde e por que os modelos erram (análises sobre saídas já geradas, sem custo).

    python -m cladder_lab.stage4 analyze --out runs/stage4

Usa os resultados brutos do professor e do GLM (runs/test-v2) e dos alunos (runs/stage3/eval-*), rescorados com
graph_reread.score_v4 (v3 + releitura v4), e os modelos causais completos do CLadder (cladder-v1-meta-models.json), que trazem, para cada
questão, o valor causal (ATE, ETT, NDE, NIE) e o contraste associacional P(Y=1|X=1) - P(Y=1|X=0).

1. Onde erra: cada erro com CausalCoT recebe a primeira etapa em que o erro aparece, por regras determinísticas
   (corte/laço, formato, grafo, tipo de consulta e, depois do grafo, valor do estimando). É uma pré-classificação; a
   amostra de 100 erros (annotation-sample.jsonl) é revisada manualmente pelo grupo.
2. H1 (P(Y|X) no lugar de P(Y|do(X))): nas consultas de degraus 2 e 3 com valor numérico, separa as questões em que
   associação e efeito causal têm o mesmo sinal (convergentes) das que têm sinais opostos (divergentes). Um modelo que
   usa a associação acerta as convergentes e erra as divergentes. Teste exato de Fisher entre os dois grupos.
3. H3 (erro aritmético e não causal): nos erros posteriores ao grafo e ao tipo de consulta, compara o valor final do
   modelo com o valor causal correto e audita as igualdades numéricas literais dos passos 5 e 6.
"""

import argparse
import hashlib
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path

import random

from .arithmetic_audit import numeric_value
from .dataset import (QUERY_RUNGS, digest, input_hash, read_jsonl, require, stratified_sample, validate_graph, write_json,
                      write_jsonl)
from .graph_reread import score_v4
from .experiment import ROOT
from .metrics import extract_steps

COT = "causal_cot_original_six_steps"
RUNS = {  # rótulo: (diretório, provider no results.jsonl ou None)
    "teacher": ("runs/test-v2", "deepseek"),
    "glm": ("runs/test-v2", "zai"),
    "base": ("runs/stage3/eval-base", None),
    "original": ("runs/stage3/eval-original", None),
    "unfiltered": ("runs/stage3/eval-unfiltered", None),
    "answer_correct": ("runs/stage3/eval-answer_correct", None),
    "answer_and_graph_correct": ("runs/stage3/eval-answer_and_graph_correct", None),
}
LABELS = {"teacher": "Professor (DeepSeek-V4-Pro)", "glm": "GLM-5.3", "base": "Aluno sem treino",
          "original": "Aluno (CLadder original)", "unfiltered": "Aluno (prof. sem filtro)",
          "answer_correct": "Aluno (prof. resp. certa)", "answer_and_graph_correct": "Aluno (prof. resp.+grafo)"}
CAUSAL_QUERIES = {"ate": "ATE(Y | X)", "ett": "ETT(Y | X)", "nde": "NDE(Y | X)", "nie": "NIE(Y | X)"}
NUMERIC_QUERIES = {"marginal", "correlation", "exp_away"} | set(CAUSAL_QUERIES)
VALUE_TOLERANCE = 0.02  # dados com 2 casas decimais; estimandos com vários termos acumulam arredondamento
CATEGORIES = (
    ("cut", "Laço ou corte no limite de tokens"),
    ("format", "Formato: grafo não extraível"),
    ("graph", "Passo 1: grafo"),
    ("query", "Passo 2: tipo de consulta"),
    ("decision", "Valor certo, resposta errada (decisão)"),
    ("sign", "Valor com sinal invertido"),
    ("associational", "Valor = associação (H1)"),
    ("arithmetic", "Passo 6: aritmética (H3)"),
    ("estimand", "Passos 3–5: formalização, dados ou estimando"),
    ("no_value", "Pós-grafo, valor não extraível"),
    ("non_numeric", "Pós-grafo, consulta sem valor numérico"),
)
SAMPLE_SEED = "stage4-annotation-v1"
# Enunciados ETT do CLadder em que a oração contrafactual repete o fato do grupo tratado ("For managers who sign...,
# ... if the manager had signed"; "For people getting the vaccine, ... if the person had not refused the vaccine").
# O gabarito supõe X=0, mas o texto descreve X=1. Encontrados ao revisar os erros de decisão do professor.
DEFECTIVE_ETT_ENDINGS = ("had signed the termination letter?", "had not refused the vaccine?")
STEP_NAMES = ("graph", "query_type", "formalization", "data", "estimand", "arithmetic", "final_decision", "gold_or_question")
ANNOTATION_FIELDS = ("first_error_step", "hypothesis_tags", "notes", "reviewer", "review_status", "reviewed_at")


def load_meta_models(root):
    spec = json.loads((root / "config/dataset.json").read_text(encoding="utf-8"))["sources"]["archive"]
    with zipfile.ZipFile(root / "data/raw" / spec["filename"]) as archive:
        return {m["model_id"]: m for m in json.loads(archive.read(spec["models_member"]))}


def contrasts(reference, models):
    """Valor causal da pergunta e contraste associacional do mesmo modelo causal."""
    truth = models[reference["meta"]["model_id"]]["groundtruth"]
    causal = reference["meta"].get("groundtruth")
    return {"causal": causal if isinstance(causal, (int, float)) and not isinstance(causal, bool) else None,
            "associational": truth["P(Y=1 | X=1)"] - truth["P(Y=1 | X=0)"]}


def clean_math(text):
    """Reduz LaTeX e símbolos comuns a expressões que arithmetic_audit.numeric_value consegue avaliar."""
    text = re.sub(r"\\text\{[^}]*\}", " ", text)
    for _ in range(3):
        text = re.sub(r"\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}", r"((\1)/(\2))", text)
    for old, new in ((r"\cdot", "*"), (r"\times", "*"), ("×", "*"), ("·", "*"), ("−", "-"), (r"\approx", "="),
                     ("≈", "="), (r"\left", ""), (r"\right", ""), (r"\[", ""), (r"\]", ""), (r"\(", ""), (r"\)", ""),
                     ("$", ""), ("**", ""), ("{", "("), ("}", ")"), ("\\", " ")):
        text = text.replace(old, new)
    return text


NUMBER = r"-?\d*\.?\d+"


def parse_number(token, percent):
    value = float(token)
    return value / 100 if percent else value


def final_value(steps):
    """Último valor após '=' no passo 6 (ou 5); senão, o último decimal do passo 6."""
    for step in (6, 5):
        text = clean_math(steps.get(step, ""))
        found = re.findall(rf"=\s*({NUMBER})\s*(%?)", text)
        if found:
            return parse_number(*found[-1])
    found = re.findall(rf"({NUMBER}\.\d+|-?0?\.\d+)\s*(%?)", clean_math(steps.get(6, "")))
    return parse_number(*found[-1]) if found else None


def arithmetic_flags(steps):
    """Igualdades 'expressão = número' com operador e erro acima do arredondamento declarado e de 0,005."""
    flags = []
    for step in (5, 6):
        for line in clean_math(steps.get(step, "")).splitlines():
            parts = [p.strip() for p in line.split("=")]
            for left, right in zip(parts, parts[1:]):
                if re.fullmatch(r"-?\d+\.", right):  # número interrompido ("= 0."), não uma conta
                    continue
                match = re.fullmatch(rf"({NUMBER})\s*(%?)", right.rstrip(".,;:"))
                left = re.sub(r"^[^\d(\-.]*", "", left)
                if not match or not re.search(r"\d\s*[-+*/]\s*[\d(.]", left):
                    continue
                try:
                    actual = numeric_value(left.replace("%", ""))
                except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError):
                    continue
                stated = Fraction(match[1]) / (100 if match[2] else 1)
                decimals = len(match[1].split(".", 1)[1]) if "." in match[1] else 0
                tolerance = max(Fraction(1, 2 * 10 ** decimals) / (100 if match[2] else 1), Fraction(1, 200))
                if abs(actual - stated) > tolerance:
                    flags.append({"step": step, "expression": left, "stated": match[1], "computed": round(float(actual), 6)})
    return flags


def classify(score, result, reference, values):
    """Primeira etapa em que o erro aparece (regras determinísticas, para revisão manual)."""
    reasoning = result.get("reasoning") or {}
    if not reasoning.get("complete"):
        return "cut", {}
    graph = score["graph"]
    if graph.get("status") != "scored":
        return "format", {}
    if not graph.get("correct"):
        return "graph", {}
    if score["query_prediction"] != reference["query_type"]:
        return "query", {"predicted_query": score["query_prediction"]}
    if reference["query_type"] not in NUMERIC_QUERIES or values["causal"] is None:
        return "non_numeric", {}
    steps = extract_steps(reasoning["text"])
    value, flags = final_value(steps), arithmetic_flags(steps)
    evidence = {"model_value": value, "causal_value": round(values["causal"], 4),
                "associational_value": round(values["associational"], 4), "arithmetic_flags": flags}
    if value is None:
        return "no_value", evidence
    causal, assoc = values["causal"], values["associational"]
    if abs(value - causal) <= VALUE_TOLERANCE:
        return "decision", evidence
    if abs(value + causal) <= VALUE_TOLERANCE and abs(causal) > VALUE_TOLERANCE:
        return "sign", evidence
    if reference["query_type"] in CAUSAL_QUERIES and abs(value - assoc) <= VALUE_TOLERANCE:
        return "associational", evidence
    return ("arithmetic" if flags else "estimand"), evidence


def fisher_exact(a, b, c, d):
    """Teste exato de Fisher bilateral para a tabela [[a, b], [c, d]]."""
    n, row, col = a + b + c + d, a + b, a + c
    def prob(x):
        return math.comb(col, x) * math.comb(n - col, row - x) / math.comb(n, row)
    observed = prob(a)
    lo, hi = max(0, row + col - n), min(row, col)
    return min(1.0, sum(p for x in range(lo, hi + 1) if (p := prob(x)) <= observed * (1 + 1e-9)))


def defective_verbalization(reference):
    return reference["query_type"] == "ett" and reference["question"].endswith(DEFECTIVE_ETT_ENDINGS)


def cmh_test(tables):
    """Cochran–Mantel–Haenszel (correção de continuidade) e razão de chances comum para tabelas [[a, b], [c, d]]."""
    a_sum = expected = variance = num = den = 0.0
    for a, b, c, d in tables:
        n = a + b + c + d
        if n < 2 or (a + b) == 0 or (c + d) == 0:
            continue
        a_sum += a
        expected += (a + b) * (a + c) / n
        variance += (a + b) * (c + d) * (a + c) * (b + d) / (n * n * (n - 1))
        num, den = num + a * d / n, den + b * c / n
    chi2 = (abs(a_sum - expected) - 0.5) ** 2 / variance if variance else 0.0
    return {"chi2": chi2, "p": math.erfc(math.sqrt(chi2 / 2)), "odds_ratio_mh": num / den if den else None}


def use_student_evals(directory):
    """Aponta os alunos de RUNS para outro diretório de avaliações; variantes ausentes ficam fora da análise."""
    base = Path(directory)
    for label, (path, provider) in list(RUNS.items()):
        if path.startswith("runs/stage3/eval-"):
            RUNS[label] = ((base / f"eval-{label}").as_posix(), provider)
            CASE_TAG[label] = "2"  # casos do aluno reavaliado: unfiltered2/<questão>


def load_run(root, label, references, aliases):
    directory, provider = RUNS[label]
    path = root / directory / "results.jsonl"
    if not path.is_file():
        return None
    results = [r for r in read_jsonl(path) if r["condition"] == COT and (provider is None or r["provider"] == provider)]
    require(len(results) == len(references), f"{label}: esperadas {len(references)} respostas CausalCoT")
    return {int(r["question_id"]): (r, score_v4(r, references[int(r["question_id"])], aliases)) for r in results}


def h1_table(run, references, models):
    """Acerto em questões convergentes × divergentes, sem os enunciados defeituosos; geral e por tipo de consulta."""
    cells = Counter()
    for qid, (_, score) in run.items():
        ref = references[qid]
        if ref["query_type"] not in CAUSAL_QUERIES or defective_verbalization(ref):
            continue
        values = contrasts(ref, models)
        divergent = (values["associational"] > 0) != (values["causal"] > 0)
        cells[(ref["query_type"], divergent, score["correct"])] += 1

    def summary(keys):
        co, ce, do, de = (sum(cells[(k, dv, ok)] for k in keys) for dv, ok in ((False, True), (False, False), (True, True), (True, False)))
        return {"convergent": [co, co + ce], "divergent": [do, do + de],
                "delta_pp": 100 * (do / (do + de) - co / (co + ce)) if do + de and co + ce else None,
                "fisher_p": fisher_exact(co, ce, do, de)}
    overall = summary(CAUSAL_QUERIES)
    overall["by_query"] = {q: summary([q]) for q in CAUSAL_QUERIES}
    # Estratos tipo de consulta × gabarito: controla o viés de resposta ("Yes"/"No") dos alunos.
    strata = Counter()
    for qid, (_, score) in run.items():
        ref = references[qid]
        if ref["query_type"] in CAUSAL_QUERIES and not defective_verbalization(ref):
            values = contrasts(ref, models)
            strata[(ref["query_type"], ref["answer"], (values["associational"] > 0) != (values["causal"] > 0), score["correct"])] += 1
    overall["cmh"] = cmh_test([(strata[(q, a, False, True)], strata[(q, a, False, False)], strata[(q, a, True, True)], strata[(q, a, True, False)])
                               for q in CAUSAL_QUERIES for a in ("yes", "no")])
    return overall


def stable_order(job_id):
    return hashlib.sha256(f"{SAMPLE_SEED}/{job_id}".encode()).hexdigest()


CASE_TAG = {}  # rótulo do aluno -> sufixo no case_id (ex.: "2" na reavaliação), para não misturar anotações de execuções diferentes


def annotation_case(label, qid, result, score, reference, category, evidence):
    return {"case_id": f"{label}{CASE_TAG.get(label, '')}/{qid}", "model": label, "job_id": result["job_id"], "question_id": qid,
            "rung": reference["rung"], "story_type": reference["story_type"], "query_type": reference["query_type"],
            "input": {k: reference[k] for k in ("background", "given_info", "question")},
            "gold_answer": reference["answer"], "gold_graph": reference["gold_graph"],
            "canonical_mapping": reference["canonical_mapping"], "reference_reasoning": reference.get("reasoning"),
            "model_reasoning": (result.get("reasoning") or {}).get("text"), "model_final": (result.get("final") or {}).get("text"),
            "model_answer": score["answer"], "graph_correct": bool(score["graph"].get("correct")),
            "defective_verbalization": defective_verbalization(reference),
            "query_prediction": score["query_prediction"],
            "suggested_category": category, "suggested_evidence": evidence,
            "first_error_step": None, "hypothesis_tags": [], "notes": None, "reviewer": None, "review_status": "pending",
            "allowed_first_error_steps": list(STEP_NAMES)}


def annotation_sample(runs, references, classified, per_model=50):
    """50 erros do professor e 50 do aluno sem filtro, sem laços (cuja etapa é trivial), em ordem SHA-256 fixa."""
    cases = []
    for label in ("teacher", "unfiltered"):
        pool = [(qid, cat, ev) for qid, (cat, ev) in classified[label].items() if cat != "cut"]
        pool.sort(key=lambda item: stable_order(runs[label][item[0]][0]["job_id"]))
        for qid, cat, ev in pool[:per_model]:
            result, score = runs[label][qid]
            cases.append(annotation_case(label, qid, result, score, references[qid], cat, ev))
    return cases


def analyze(root, out):
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
    aliases = json.loads((root / "config/node-aliases-v3.json").read_text(encoding="utf-8"))
    models = load_meta_models(root)
    runs = {label: run for label in RUNS if (run := load_run(root, label, references, aliases))}
    require({"teacher", "unfiltered"} <= set(runs), "Faltam as execuções do professor (runs/test-v2) ou do aluno sem filtro")
    classified, localization, h3 = {}, {}, {}
    for label, run in runs.items():
        classified[label] = {}
        for qid, (result, score) in run.items():
            if not score["correct"]:
                classified[label][qid] = classify(score, result, references[qid], contrasts(references[qid], models))
        counts = Counter(cat for cat, _ in classified[label].values())
        by_rung = {rung: Counter(cat for qid, (cat, _) in classified[label].items() if references[qid]["rung"] == rung)
                   for rung in (1, 2, 3)}
        localization[label] = {"errors": len(classified[label]), "counts": dict(counts),
                               "by_rung": {str(k): dict(v) for k, v in by_rung.items()}}
        post = [ev for cat, ev in classified[label].values() if cat in {"decision", "sign", "associational", "arithmetic", "estimand"}]
        h3[label] = {"post_graph_numeric_errors": len(post),
                     "with_arithmetic_flag": sum(bool(ev["arithmetic_flags"]) for ev in post),
                     "value_correct": sum(abs(ev["model_value"] - ev["causal_value"]) <= VALUE_TOLERANCE for ev in post)}
    h1 = {label: h1_table(run, references, models) for label, run in runs.items()}
    defective = sorted(q for q, r in references.items() if defective_verbalization(r))
    verbalization = {label: {"defective_correct": sum(run[q][1]["correct"] for q in defective), "defective_n": len(defective),
                             "accuracy_without_defective": sum(s["correct"] for q, (_, s) in run.items() if q not in defective)
                                                           / (len(run) - len(defective))}
                     for label, run in runs.items()}
    overlap = {}
    teacher_wrong = {q for q, (_, s) in runs["teacher"].items() if not s["correct"]}
    for label, run in runs.items():
        if label == "teacher":
            continue
        wrong = {q for q, (_, s) in run.items() if not s["correct"]}
        overlap[label] = {"p_wrong_given_teacher_wrong": len(wrong & teacher_wrong) / len(teacher_wrong),
                          "p_wrong_given_teacher_right": len(wrong - teacher_wrong) / (len(references) - len(teacher_wrong)),
                          "both_wrong": len(wrong & teacher_wrong)}
    by_query = {label: {qt: {"n": len(sub), "accuracy": sum(s["correct"] for _, s in sub) / len(sub)}
                        for qt in sorted({r["query_type"] for r in references.values()})
                        for sub in [[run[q] for q in run if references[q]["query_type"] == qt]]}
                for label, run in runs.items()}
    out.mkdir(parents=True, exist_ok=True)
    sample_path = out / "annotation-sample.jsonl"
    sample = annotation_sample(runs, references, classified)
    if sample_path.is_file():
        existing = [r["case_id"] for r in read_jsonl(sample_path)]
        require(existing == [c["case_id"] for c in sample], "annotation-sample.jsonl diverge da seleção; não sobrescrever anotações")
    else:
        write_jsonl(sample_path, sample)
    write_jsonl(out / "error-localization.jsonl", [
        {"model": label, "question_id": qid, "rung": references[qid]["rung"], "story_type": references[qid]["story_type"],
         "query_type": references[qid]["query_type"], "category": cat,
         "defective_verbalization": defective_verbalization(references[qid]), "evidence": ev}
        for label in runs for qid, (cat, ev) in sorted(classified[label].items())])
    report = {"value_tolerance": VALUE_TOLERANCE, "runs": {k: RUNS[k] for k in runs}, "localization": localization,
              "h1_divergence": h1, "h3": h3,
              "defective_ett": {"endings": DEFECTIVE_ETT_ENDINGS, "question_ids": defective, "by_model": verbalization}, "teacher_overlap": overlap, "accuracy_by_query_type": by_query,
              "annotation_sample": {"path": str(sample_path.relative_to(root)) if sample_path.is_relative_to(root) else str(sample_path),
                                    "cases": len(sample), "seed": SAMPLE_SEED}}
    write_json(out / "stage4_report.json", report)
    (out / "stage4_report.md").write_text(render(report), encoding="utf-8")
    return report


def render(rep):
    labels = list(rep["localization"])
    names = dict(CATEGORIES)
    lines = ["# Etapa 4 — Onde e por que erra (análises automáticas)", "",
             "Pré-classificação determinística dos erros com CausalCoT nas 900 questões de teste. A primeira etapa com "
             "erro é atribuída na ordem do CausalCoT; depois do grafo e do tipo de consulta corretos, o valor final do "
             f"modelo é comparado com o valor causal e o associacional do CLadder (tolerância {rep['value_tolerance']}).",
             "", "## Onde erra: primeira etapa com erro (contagem de erros)", "",
             "| Etapa | " + " | ".join(LABELS[l] for l in labels) + " |", "|---|" + "---:|" * len(labels)]
    for key, name in CATEGORIES:
        lines.append(f"| {name} | " + " | ".join(str(rep["localization"][l]["counts"].get(key, 0)) for l in labels) + " |")
    lines.append("| **Total de erros** | " + " | ".join(f"**{rep['localization'][l]['errors']}**" for l in labels) + " |")
    lines += ["", "## Enunciados ETT defeituosos no CLadder", "",
              f"{len(rep['defective_ett']['question_ids'])} das 97 questões ETT do teste verbalizam o contrafactual igual ao "
              "fato do grupo tratado (terminam em " + " ou ".join(f"“{e}”" for e in rep["defective_ett"]["endings"]) +
              "). O gabarito supõe X=0; o texto descreve X=1. Quem lê o texto literalmente responde contra o gabarito.", "",
              "| Modelo | Acerto nos defeituosos | Acerto geral sem eles |", "|---|---:|---:|"]
    for l, v in rep["defective_ett"]["by_model"].items():
        lines.append(f"| {LABELS[l]} | {v['defective_correct']}/{v['defective_n']} | {100 * v['accuracy_without_defective']:.2f}% |")
    lines += ["", "## H1: associação no lugar de intervenção", "",
              "Consultas ATE, ETT, NDE e NIE, sem os enunciados defeituosos. Convergentes: o contraste associacional "
              "P(Y=1|X=1) − P(Y=1|X=0) tem o mesmo sinal do efeito causal; divergentes: sinais opostos. Quem usa a "
              "associação acerta as convergentes e erra as divergentes. Fisher exato bilateral no agregado; "
              "Cochran–Mantel–Haenszel estratificado por tipo de consulta × gabarito, que controla o viés de resposta "
              "(RC < 1: pior nas divergentes).", "",
              "| Modelo | Convergentes | Divergentes | Δ (p.p.) | p Fisher | RC MH | p CMH | " +
              " | ".join(f"{q.upper()} conv./div." for q in CAUSAL_QUERIES) + " |", "|---|---:|---:|---:|---:|---:|---:|" + "---:|" * len(CAUSAL_QUERIES)]
    def frac(pair):
        return f"{pair[0]}/{pair[1]}"
    for l, h in rep["h1_divergence"].items():
        cmh = h["cmh"]
        orr = f"{1 / cmh['odds_ratio_mh']:.2f}" if cmh["odds_ratio_mh"] else "—"
        lines.append(f"| {LABELS[l]} | {100 * h['convergent'][0] / h['convergent'][1]:.1f}% ({h['convergent'][1]}) | "
                     f"{100 * h['divergent'][0] / h['divergent'][1]:.1f}% ({h['divergent'][1]}) | {h['delta_pp']:+.1f} | "
                     f"{h['fisher_p']:.4f} | {orr} | {cmh['p']:.4f} | " +
                     " | ".join(f"{frac(h['by_query'][q]['convergent'])} · {frac(h['by_query'][q]['divergent'])}" for q in CAUSAL_QUERIES) + " |")
    lines += ["", "## H3: aritmética ou raciocínio causal", "",
              "Erros com grafo e tipo de consulta corretos em consultas numéricas. Marcação aritmética: igualdade literal "
              "'expressão = número' nos passos 5–6 com diferença acima do arredondamento declarado e de 0,005.", "",
              "| Modelo | Erros pós-grafo numéricos | Com erro aritmético literal | Valor final correto |", "|---|---:|---:|---:|"]
    for l, h in rep["h3"].items():
        lines.append(f"| {LABELS[l]} | {h['post_graph_numeric_errors']} | {h['with_arithmetic_flag']} | {h['value_correct']} |")
    lines += ["", "## Professor × aluno: sobreposição dos erros", "",
              "| Modelo | P(erra \\| professor erra) | P(erra \\| professor acerta) | Erram ambos |", "|---|---:|---:|---:|"]
    for l, o in rep["teacher_overlap"].items():
        lines.append(f"| {LABELS[l]} | {100 * o['p_wrong_given_teacher_wrong']:.1f}% | {100 * o['p_wrong_given_teacher_right']:.1f}% | {o['both_wrong']} |")
    queries = sorted(next(iter(rep["accuracy_by_query_type"].values())))
    lines += ["", "## Acerto por tipo de consulta (CausalCoT)", "",
              "| Consulta | n | " + " | ".join(LABELS[l] for l in labels) + " |", "|---|---:|" + "---:|" * len(labels)]
    for q in queries:
        n = rep["accuracy_by_query_type"][labels[0]][q]["n"]
        lines.append(f"| {q} | {n} | " + " | ".join(f"{100 * rep['accuracy_by_query_type'][l][q]['accuracy']:.1f}" for l in labels) + " |")
    sample = rep["annotation_sample"]
    lines += ["", "## Amostra para anotação manual", "",
              f"{sample['cases']} erros em `{sample['path']}` (50 do professor e 50 do aluno sem filtro, sem laços; ordem "
              f"SHA-256 com a semente `{sample['seed']}`). Cada caso traz a sugestão automática (`suggested_category`) e "
              "campos vazios para o grupo: `first_error_step`, `hypothesis_tags`, `notes`, `reviewer`.", ""]
    return "\n".join(lines)


SWAP_OFFSET, ORDER_OFFSET = 1_000_000, 2_000_000  # IDs sintéticos: não colidem com os IDs do CLadder
ORDER_PER_STRATUM = 34  # ~300 questões (9 estratos degrau × tipo de história)
TWIN_FILES = {"commonsense": "cladder-v1-q-commonsense.json", "anticommonsense": "cladder-v1-q-anticommonsense.json"}


def twin_key(meta):
    return (meta["graph_id"], meta["query_type"], json.dumps(meta["given_info"], sort_keys=True), meta.get("treated"),
            meta.get("polarity"))


def perturbed_record(base, question_id, background, given_info, question, model, perturbation, meta=None, story_type=None):
    """Registro com os mesmos campos do conjunto de teste; o gabarito e o grafo continuam os do original."""
    mapping = {key[:-4]: value for key, value in model["variable_mapping"].items() if re.fullmatch(r"(?:X|Y|V\d+)name", key)}
    prompt = " ".join([background, given_info, question])
    record = dict(base, question_id=question_id, background=background, given_info=given_info, question=question,
                  prompt=prompt, input_sha256=input_hash(prompt), canonical_mapping=mapping,
                  gold_graph=validate_graph(model["structure"], mapping), model_id=model["model_id"],
                  mapping_details="; ".join(f"{k}={mapping[k]}" for k in sorted(mapping, key=lambda k: (k not in ("X", "Y"), k))),
                  story_type=story_type or base["story_type"], meta=meta or base["meta"], perturbation=perturbation)
    record.pop("source_question_ids", None)
    record.pop("source_question_properties", None)
    return record


def story_swaps(test, archive, models):
    """Gêmeo oficial do CLadder em outro tipo de história: mesmo grafo, números, consulta e gabarito."""
    indices = {}
    for story_type, member in TWIN_FILES.items():
        index = defaultdict(list)
        for q in json.loads(archive.read(member)):
            index[(models[q["meta"]["model_id"]]["story_id"], twin_key(q["meta"]))].append(q)
        indices[story_type] = index
    swaps = []
    for ref in test:
        if ref["story_type"] not in TWIN_FILES:
            continue
        target = "anticommonsense" if ref["story_type"] == "commonsense" else "commonsense"
        source = models[ref["model_id"]]
        # Mesmos parâmetros do modelo causal, mesma forma formal e mesmo gabarito; nos contrafactuais determinísticos
        # os dados são estruturais e só a chave numérica não identifica a questão.
        candidates = [q for q in indices[target][(ref["story_id"], twin_key(ref["meta"]))]
                      if models[q["meta"]["model_id"]]["params"] == source["params"]
                      and models[q["meta"]["model_id"]]["structure"] == source["structure"]
                      and q["meta"]["formal_form"] == ref["meta"]["formal_form"] and q["answer"] == ref["answer"]]
        require(candidates, f"Sem gêmeo para {ref['question_id']}")
        twin = min(candidates, key=lambda q: q["question_id"])
        model = models[twin["meta"]["model_id"]]
        swaps.append(perturbed_record(ref, SWAP_OFFSET + ref["question_id"], model["background"], twin["given_info"],
                                      twin["question"], model,
                                      {"kind": "story_swap", "source_question_id": ref["question_id"],
                                       "source_story_type": ref["story_type"], "twin_story_type": target,
                                       "twin_cladder_question_id": twin["question_id"], "twin_model_id": model["model_id"]},
                                      twin["meta"], target))
    return swaps


def order_permutations(test, models, seed=42):
    """Mesma questão com as frases de dados em outra ordem (permutação diferente da original)."""
    rng = random.Random(seed)
    chosen = stratified_sample(test, ORDER_PER_STRATUM, rng)
    out = []
    for ref in sorted(chosen, key=lambda r: r["question_id"]):
        sentences = re.split(r"(?<=\.)\s+", ref["given_info"].strip())
        if len(sentences) < 2:
            continue
        local = random.Random(f"{seed}/{ref['question_id']}")
        order = list(range(len(sentences)))
        while order == sorted(order):
            local.shuffle(order)
        out.append(perturbed_record(ref, ORDER_OFFSET + ref["question_id"], ref["background"],
                                    " ".join(sentences[i] for i in order), ref["question"], models[ref["model_id"]],
                                    {"kind": "order_permutation", "source_question_id": ref["question_id"], "order": order}))
    return out


def build_perturbations(root, out):
    test = read_jsonl(root / "data/processed/test.jsonl")
    spec = json.loads((root / "config/dataset.json").read_text(encoding="utf-8"))["sources"]["archive"]
    with zipfile.ZipFile(root / "data/raw" / spec["filename"]) as archive:
        models = {m["model_id"]: m for m in json.loads(archive.read(spec["models_member"]))}
        swaps = story_swaps(test, archive, models)
    # O teste balanceado já contém alguns gêmeos; esses pares usam a resposta já gerada e não são reexecutados.
    in_test = {r["input_sha256"]: r["question_id"] for r in test}
    references_by_id = {r["question_id"]: r for r in test}
    existing = [{"source_question_id": r["perturbation"]["source_question_id"], "twin_test_question_id": in_test[r["input_sha256"]]}
                for r in swaps if r["input_sha256"] in in_test]
    records = [r for r in swaps if r["input_sha256"] not in in_test] + order_permutations(test, models)
    require(len({r["question_id"] for r in records}) == len(records), "IDs perturbados repetidos")
    require(not {r["input_sha256"] for r in records} & set(in_test), "Perturbação igual a um item do teste")
    out.mkdir(parents=True, exist_ok=True)
    path = out / "perturbations.jsonl"
    write_jsonl(path, records)
    summary = {"records": len(records), "sha256": digest(path.read_bytes()),
               "kinds": dict(Counter(r["perturbation"]["kind"] for r in records)),
               "story_swap_directions": dict(Counter(f"{r['perturbation']['source_story_type']}->{r['story_type']}"
                                                     for r in swaps)),
               "story_swap_twins_already_in_test": existing,
               "order_by_rung": dict(Counter(str(QUERY_RUNGS[r["query_type"]]) for r in records
                                             if r["perturbation"]["kind"] == "order_permutation"))}
    # Reteste: as mesmas questões da permutação de ordem, sem alteração, para medir a instabilidade da própria API.
    retest = [dict(references_by_id[r["perturbation"]["source_question_id"]],
                   perturbation={"kind": "retest", "source_question_id": r["perturbation"]["source_question_id"]})
              for r in records if r["perturbation"]["kind"] == "order_permutation"]
    write_jsonl(out / "retest.jsonl", retest)
    summary["retest"] = {"records": len(retest), "sha256": digest((out / "retest.jsonl").read_bytes())}
    write_json(out / "perturbations-manifest.json", summary)
    return summary


STUDENT_ADAPTERS = {"base": None, "original": "runs/stage3/train-original/adapter",
                    "unfiltered": "runs/stage3/train-unfiltered/adapter"}
PERTURBED_RUNS = {"teacher": "teacher-perturb", **{v: f"student-{v}-perturb" for v in STUDENT_ADAPTERS}}
RETEST_RUN = "teacher-retest"
PAIRED_RUNS = {v: f"student-{v}-paired" for v in STUDENT_ADAPTERS}
PAIRED_QUESTIONS = "students-paired.jsonl"


def paired_questions(root, out):
    """Originais e perturbadas no mesmo arquivo, cada original seguida das suas versões, para rodar o aluno numa só execução.

    A comparação com a avaliação da etapa 3 mistura o efeito da perturbação com o da execução (outro pod, outros lotes)."""
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
    manifest = json.loads((out / "perturbations-manifest.json").read_text(encoding="utf-8"))
    children = defaultdict(list)
    for p in read_jsonl(out / "perturbations.jsonl"):
        children[p["perturbation"]["source_question_id"]].append(p)
    for e in manifest["story_swap_twins_already_in_test"]:
        children[e["source_question_id"]].append(references[e["twin_test_question_id"]])
    rows, seen = [], set()
    for source in sorted(children):
        for record in [references[source], *sorted(children[source], key=lambda r: r["question_id"])]:
            if record["question_id"] not in seen:
                seen.add(record["question_id"])
                rows.append(record)
    write_jsonl(out / PAIRED_QUESTIONS, rows)
    return len(rows)


def run_students(root, out, variants, backend="vllm", device="cuda", batch_size=8, paired=False):
    from . import student_baseline
    questions = out / (PAIRED_QUESTIONS if paired else "perturbations.jsonl")
    require(questions.is_file(), "Gerar o arquivo de questões antes (stage4 perturb / stage4 paired-questions)")
    for v in variants:
        adapter = root / STUDENT_ADAPTERS[v] if STUDENT_ADAPTERS[v] else None
        run_dir = out / (PAIRED_RUNS[v] if paired else PERTURBED_RUNS[v])
        student_baseline.run(run_dir, batch_size, device, None, (COT,), adapter, backend, questions)


def perturbation_report(root, out):
    """Pares original × perturbado, por modelo e tipo de perturbação: acerto, McNemar exato e taxa de troca de resposta."""
    from .stage3 import mcnemar_exact
    references = {r["question_id"]: r for r in read_jsonl(root / "data/processed/test.jsonl")}
    perturbed = {r["question_id"]: r for r in read_jsonl(out / "perturbations.jsonl")}
    manifest = json.loads((out / "perturbations-manifest.json").read_text(encoding="utf-8"))
    aliases = json.loads((root / "config/node-aliases-v3.json").read_text(encoding="utf-8"))
    pairs = [(p["perturbation"]["source_question_id"], qid, p["perturbation"]["kind"],
              f"{p['perturbation'].get('source_story_type', '')}->{p['story_type']}" if p["perturbation"]["kind"] == "story_swap" else "")
             for qid, p in perturbed.items()]
    pairs += [(e["source_question_id"], e["twin_test_question_id"], "story_swap",
               f"{references[e['source_question_id']]['story_type']}->{references[e['twin_test_question_id']]['story_type']}")
              for e in manifest["story_swap_twins_already_in_test"]]
    report = {}
    for label, directory in PERTURBED_RUNS.items():
        path = out / directory / "results.jsonl"
        if not path.is_file():
            continue
        original = {q: v[1] for q, v in load_run(root, label, references, aliases).items()}
        results = [r for r in read_jsonl(path) if r["condition"] == COT]
        scores = {int(r["question_id"]): score_v4(r, perturbed[int(r["question_id"])], aliases) for r in results}
        paired_path = out / PAIRED_RUNS.get(label, "-") / "results.jsonl"
        groups = defaultdict(list)
        if paired_path.is_file():  # originais e perturbadas na mesma execução
            same = {}
            for r in read_jsonl(paired_path):
                qid = int(r["question_id"])
                if r["condition"] == COT:
                    same[qid] = score_v4(r, perturbed.get(qid) or references[qid], aliases)
            for qid in sorted(q for q in same if q in references):
                groups["reexecução (mesmo enunciado, outra execução)"].append((qid, original[qid], same[qid]))
            original, scores = same, same
        for source, target, kind, direction in pairs:
            after = scores.get(target) if target in perturbed else original.get(target)
            before = original.get(source)
            if after is None or before is None:
                continue
            for key in {kind, f"{kind} {direction}".strip()}:
                groups[key].append((source, before, after))
        retest_path = out / RETEST_RUN / "results.jsonl"
        if label == "teacher" and retest_path.is_file():
            for r in read_jsonl(retest_path):
                qid = int(r["question_id"])
                groups["retest (mesmo enunciado)"].append((qid, original[qid], score_v4(r, references[qid], aliases)))
        report[label] = {}
        for key, items in sorted(groups.items()):
            a = [{"question_id": q, "correct": b["correct"], "story_type": ""} for q, b, _ in items]
            b = [{"question_id": q, "correct": x["correct"], "story_type": ""} for q, _, x in items]
            report[label][key] = {"n": len(items), "accuracy_original": sum(x["correct"] for _, x, _ in items) / len(items),
                                  "accuracy_perturbed": sum(x["correct"] for _, _, x in items) / len(items),
                                  "answer_changed": sum(x["answer"] != y["answer"] for _, x, y in items) / len(items),
                                  "invalid_perturbed": sum(not y["answer_valid"] for _, _, y in items),
                                  "mcnemar": mcnemar_exact(a, b)}
    write_json(out / "perturbation_report.json", report)
    lines = ["# Perturbações controladas (CausalCoT)", "",
             "Troca de história: gêmeo oficial do CLadder em outro tipo de história, com o mesmo grafo, os mesmos números e "
             "o mesmo gabarito (só o vocabulário muda). Ordem: as frases de dados do enunciado em outra ordem. Reteste: o mesmo "
             "enunciado reenviado, que mede a instabilidade da própria API com temperatura 0. Alunos: originais e perturbadas "
             "rodadas na mesma execução (vLLM, gulosa); a linha de reexecução compara a avaliação da etapa 3 com essa nova "
             "execução das mesmas questões. Um modelo "
             "que raciocina sobre o grafo e os números não deveria mudar a resposta. McNemar exato pareado.", "",
             "| Modelo | Perturbação | n | Acerto original | Acerto perturbado | Δ (p.p.) | p | Resposta mudou | Inválidas |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
    for label, groups in report.items():
        for key, g in groups.items():
            m = g["mcnemar"]
            lines.append(f"| {LABELS[label]} | {key} | {g['n']} | {100 * g['accuracy_original']:.1f}% | "
                         f"{100 * g['accuracy_perturbed']:.1f}% | {m['delta_pp']:+.1f} | {m['p_value']:.4f} | "
                         f"{100 * g['answer_changed']:.1f}% | {g['invalid_perturbed']} |")
    (out / "perturbation_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def annotation_site(root, out, site):
    """Página de anotação (tools/anotacao: página, função /api/annotations e package.json) mais cases.json com os 100 casos."""
    import shutil
    cases = read_jsonl(out / "annotation-sample.jsonl")
    keep = ("case_id", "model", "question_id", "rung", "story_type", "query_type", "input", "gold_answer", "gold_graph",
            "canonical_mapping", "reference_reasoning", "model_reasoning", "model_final", "model_answer", "graph_correct",
            "defective_verbalization", "query_prediction", "suggested_category", "suggested_evidence")
    shutil.copytree(root / "tools/anotacao", site, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules", ".vercel"))
    (site / "cases.json").write_text(json.dumps([{k: c.get(k) for k in keep} for c in cases], ensure_ascii=False), encoding="utf-8")
    return len(cases)


def apply_annotations(out, rows):
    """Reconstrói as anotações de annotation-sample.jsonl a partir de todas as revisões (idempotente).

    Por caso, a revisão mais antiga é a principal; as dos outros revisores ficam em second_annotations e,
    se divergirem na etapa ou nas hipóteses, também em conflicts. Rascunhos são ignorados."""
    path = out / "annotation-sample.jsonl"
    cases = read_jsonl(path)
    index = {c["case_id"]: c for c in cases}
    for case in cases:
        case.update({"first_error_step": None, "hypothesis_tags": [], "notes": None, "reviewer": None,
                     "review_status": "pending", "reviewed_at": None})
        case.pop("second_annotations", None)
    reviews, ignored = [], 0
    for row in rows:
        if row.get("case_id") not in index:  # anotação de outra amostra (ex.: casos do aluno antes da reavaliação)
            ignored += 1
            continue
        if row.get("review_status") != "reviewed":
            continue
        require(row.get("first_error_step") in STEP_NAMES, f"Etapa inválida em {row['case_id']}")
        require(set(row.get("hypothesis_tags") or []) <= {"H1", "H2", "H3"}, f"Hipótese inválida em {row['case_id']}")
        reviews.append(dict(row, hypothesis_tags=sorted(row.get("hypothesis_tags") or [])))
    latest = {}
    for row in reviews:  # um voto por revisor(a) e caso: o mais recente
        key = (row["case_id"], (row.get("reviewer") or "").strip().lower())
        if key not in latest or (row.get("reviewed_at") or "") >= (latest[key].get("reviewed_at") or ""):
            latest[key] = row
    merged, conflicts = 0, []
    for row in sorted(latest.values(), key=lambda r: (r.get("reviewed_at") or "", r.get("reviewer") or "")):
        case = index[row["case_id"]]
        entry = {k: row.get(k) for k in ANNOTATION_FIELDS}
        if case["review_status"] != "reviewed":
            case.update(entry)
            merged += 1
            continue
        case.setdefault("second_annotations", []).append(entry)
        if (case["first_error_step"], case["hypothesis_tags"]) != (entry["first_error_step"], entry["hypothesis_tags"]):
            conflicts.append({"case_id": row["case_id"], "kept": {k: case.get(k) for k in ANNOTATION_FIELDS}, "other": entry})
    write_jsonl(path, cases)
    reviewed = [c for c in cases if c.get("review_status") == "reviewed"]
    double = [c for c in reviewed if c.get("second_annotations")]
    pairs = [(c, o) for c in double for o in c["second_annotations"]]
    summary = {"ignored_other_sample": ignored, "merged": merged, "reviewed": len(reviewed), "double_annotated": len(double),
               "agreement": {"pairs": len(pairs),
                             "first_error_step": sum(c["first_error_step"] == o["first_error_step"] for c, o in pairs),
                             "hypothesis_tags": sum(c["hypothesis_tags"] == o["hypothesis_tags"] for c, o in pairs)},
               "conflicts": conflicts,
               "by_model_step": {m: dict(Counter(c["first_error_step"] for c in reviewed if c["model"] == m)) for m in ("teacher", "unfiltered")},
               "hypotheses": {m: dict(Counter(t for c in reviewed if c["model"] == m for t in c["hypothesis_tags"])) for m in ("teacher", "unfiltered")}}
    write_json(out / "annotation-summary.json", summary)
    return summary


def merge_annotations(out, exports):
    """Aplica anotações de arquivos JSONL (cópias de segurança ou exportações antigas da página)."""
    return apply_annotations(out, [row for export in exports for row in read_jsonl(Path(export))])


def pull_annotations(out, url, code):
    """Baixa as anotações do banco da página publicada e reconstrói annotation-sample.jsonl."""
    import urllib.request
    request = urllib.request.Request(url.rstrip("/") + "/api/annotations", headers={"x-annotation-code": code or "",
                                                                                     "User-Agent": "cladder-lab"})
    with urllib.request.urlopen(request, timeout=60) as response:
        rows = json.loads(response.read().decode("utf-8"))["annotations"]
    write_jsonl(out / "annotations-remote.jsonl", sorted(rows, key=lambda r: (r["case_id"], r.get("reviewer_slug") or "")))
    return apply_annotations(out, rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["analyze", "perturb", "teacher", "students", "perturb-report", "annotation-site",
                                            "merge-annotations", "pull-annotations", "paired-questions"])
    parser.add_argument("--site-dir", type=Path, default=ROOT / "build/anotacao")
    parser.add_argument("exports", nargs="*", help="JSONL de anotações (merge-annotations)")
    parser.add_argument("--site-url", default="https://cladder-anotacao.vercel.app", help="página publicada (pull-annotations)")
    parser.add_argument("--code-file", type=Path, help="arquivo com o código de acesso; senão usa ANNOTATION_CODE")
    parser.add_argument("--out", type=Path, default=ROOT / "runs/stage4")
    parser.add_argument("--variant", action="append", choices=sorted(STUDENT_ADAPTERS))
    parser.add_argument("--backend", choices=("hf", "vllm"), default="vllm")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--budget-usd")
    parser.add_argument("--authorization-note")
    parser.add_argument("--deepseek-key-file", type=Path)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--plan-only", action="store_true")
    parser.add_argument("--retest", action="store_true", help="professor nas questões originais da permutação (reteste)")
    parser.add_argument("--paired", action="store_true", help="alunos: originais e perturbadas na mesma execução")
    parser.add_argument("--student-evals", type=Path,
                        help="analyze: diretório com eval-<variante> dos alunos (ex.: runs/stage3-v2, reavaliação sem cache de prefixo)")
    args = parser.parse_args()
    if args.student_evals:
        use_student_evals(args.student_evals)
    if args.command == "perturb":
        print(json.dumps(build_perturbations(ROOT, args.out), indent=1))
    elif args.command == "teacher":
        from .experiment import read_key
        from .stage3 import run_teacher
        key = "" if args.plan_only else read_key(args.deepseek_key_file, "DEEPSEEK_API_KEY")
        run_dir, records = ((RETEST_RUN, "retest.jsonl") if args.retest else (PERTURBED_RUNS["teacher"], "perturbations.jsonl"))
        print(json.dumps(run_teacher(ROOT, args.out / run_dir, key, args.budget_usd, args.authorization_note,
                                     args.workers, None, args.plan_only, records=args.out / records), indent=1))
    elif args.command == "students":
        run_students(ROOT, args.out, tuple(args.variant or sorted(STUDENT_ADAPTERS)), args.backend, args.device, paired=args.paired)
    elif args.command == "paired-questions":
        print(f"{paired_questions(ROOT, args.out)} questões em {args.out / PAIRED_QUESTIONS}")
    elif args.command == "annotation-site":
        print(f"{annotation_site(ROOT, args.out, args.site_dir)} casos em {args.site_dir}")
    elif args.command == "merge-annotations":
        print(json.dumps(merge_annotations(args.out, args.exports), ensure_ascii=False, indent=1))
    elif args.command == "pull-annotations":
        import os
        code = args.code_file.read_text(encoding="utf-8").strip() if args.code_file else os.environ.get("ANNOTATION_CODE", "")
        print(json.dumps(pull_annotations(args.out, args.site_url, code), ensure_ascii=False, indent=1))
    elif args.command == "perturb-report":
        perturbation_report(ROOT, args.out)
        print((args.out / "perturbation_report.md").read_text(encoding="utf-8"))
    else:
        print(render(analyze(ROOT, args.out)))


if __name__ == "__main__":
    main()
