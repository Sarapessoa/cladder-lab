"""Etapa 4 — probing das representações internas do aluno (técnica de acesso interno).

    # na GPU (pod): estados ocultos do último token do prompt CausalCoT, em todas as camadas
    python -m cladder_lab.probing extract --variant base
    python -m cladder_lab.probing extract --variant unfiltered
    python -m cladder_lab.probing extract --variant original
    # em qualquer máquina (CPU basta): sondas lineares por camada
    python -m cladder_lab.probing fit

Perguntas: (1) o degrau causal e o tipo de consulta são decodificáveis linearmente nas camadas, e em que profundidade?
(2) H1: nas consultas causais (ATE, ETT, NDE, NIE), uma sonda treinada para prever a resposta correta acompanha o
efeito causal ou o contraste associacional nas questões em que os dois discordam?

As representações são do último token do prompt (depois de "<start_of_turn>model"), antes de qualquer geração, com o
mesmo template e prompt da avaliação. Sondas: regressão logística multinomial com L2, atributos padronizados no
treino, validação cruzada em 5 partes agrupadas por história–grafo (group_id), como na separação treino/teste.
Controles: classe majoritária, sonda com rótulos permutados (seletividade) e saco de palavras do enunciado (o que é
decodificável só pelo texto).
"""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .dataset import digest, read_jsonl, require, write_json
from .experiment import ROOT, initial_messages, load_templates, now

COT = "causal_cot_original_six_steps"
ADAPTERS = {"base": None, "original": "runs/stage3/train-original/adapter",
            "unfiltered": "runs/stage3/train-unfiltered/adapter"}
CAUSAL = ("ate", "ett", "nde", "nie")
FOLDS = 5


def extract(variant, out, batch_size=8, device="cuda"):
    import numpy as np
    import torch
    import transformers
    from .student_baseline import adapter_info, load_model
    config = json.loads((ROOT / "config/student-local.json").read_text(encoding="utf-8"))
    records = read_jsonl(ROOT / "data/processed/test.jsonl")
    require(len(records) == 900, "Esperadas 900 questões de teste")
    adapter = ROOT / ADAPTERS[variant] if ADAPTERS[variant] else None
    tokenizer, model = load_model(config, device, adapter)
    templates = load_templates(ROOT)
    out.mkdir(parents=True, exist_ok=True)
    hidden, lengths = [], []
    order = sorted(range(len(records)), key=lambda i: len(records[i]["prompt"]))  # menos padding
    with torch.no_grad():
        for start in range(0, len(order), batch_size):
            idx = order[start:start + batch_size]
            conversations = [initial_messages(records[i], COT, templates) for i in idx]
            batch = tokenizer.apply_chat_template(conversations, add_generation_prompt=True, return_tensors="pt",
                                                  return_dict=True, padding=True).to(device)
            output = model(**batch, output_hidden_states=True, use_cache=False)
            # padding à esquerda: a última posição é o último token do prompt em todas as linhas
            states = torch.stack(output.hidden_states, dim=1)[:, :, -1, :].float().cpu().numpy()
            hidden.extend(zip(idx, states))
            lengths.extend(zip(idx, batch["attention_mask"].sum(dim=1).tolist()))
            print(f"{variant}: {min(start + batch_size, len(order))}/{len(order)}", flush=True)
    hidden = np.stack([h for _, h in sorted(hidden, key=lambda item: item[0])])
    np.save(out / "hidden_last.npy", hidden)
    write_json(out / "meta.json", {
        "variant": variant, "adapter": adapter_info(adapter) if adapter else None, "model": config["model"],
        "revision": config["revision"], "dtype": "bfloat16 (salvo em float32)", "position": "último token do prompt",
        "prompt": COT, "question_ids": [r["question_id"] for r in records], "shape": list(hidden.shape),
        "prompt_tokens": [n for _, n in sorted(lengths)], "hidden_sha256": digest((out / "hidden_last.npy").read_bytes()),
        "torch": torch.__version__, "transformers": transformers.__version__, "extracted_at_utc": now()})
    return hidden.shape


def group_folds(groups, folds=FOLDS):
    """Partes por grupo história–grafo, atribuídas por hash estável (sem sorteio dependente de ordem)."""
    unique = sorted(set(groups), key=lambda g: hashlib.sha256(g.encode()).hexdigest())
    fold_of = {g: i % folds for i, g in enumerate(unique)}
    return [fold_of[g] for g in groups]


def logistic_cv(features, labels, folds, l2=1e-2, max_iter=200, device="cpu"):
    """Acerto fora da parte de uma regressão logística multinomial L2 (LBFGS) e as previsões de cada item."""
    import torch
    x = torch.as_tensor(features, dtype=torch.float32, device=device)
    classes = sorted(set(labels))
    y = torch.as_tensor([classes.index(v) for v in labels], device=device)
    fold = torch.as_tensor(folds, device=device)
    predictions = torch.empty_like(y)
    for k in sorted(set(folds)):
        train, test = fold != k, fold == k
        mean, std = x[train].mean(0), x[train].std(0) + 1e-6
        xt, xs = (x[train] - mean) / std, (x[test] - mean) / std
        w = torch.zeros(x.shape[1], len(classes), device=device, requires_grad=True)
        b = torch.zeros(len(classes), device=device, requires_grad=True)
        opt = torch.optim.LBFGS([w, b], lr=1, max_iter=max_iter, line_search_fn="strong_wolfe")

        def closure():
            opt.zero_grad()
            loss = torch.nn.functional.cross_entropy(xt @ w + b, y[train]) + l2 * (w * w).sum() / 2
            loss.backward()
            return loss
        opt.step(closure)
        with torch.no_grad():
            predictions[test] = (xs @ w + b).argmax(1)
    predicted = [classes[i] for i in predictions.tolist()]
    return sum(p == t for p, t in zip(predicted, labels)) / len(labels), predicted


def bag_of_words(texts):
    import numpy as np
    vocab = {w: i for i, w in enumerate(sorted({w for t in texts for w in re.findall(r"[a-z']+", t.lower())}))}
    matrix = np.zeros((len(texts), len(vocab)), dtype=np.float32)
    for row, text in enumerate(texts):
        for word, count in Counter(re.findall(r"[a-z']+", text.lower())).items():
            matrix[row, vocab[word]] = count
    return matrix


def fit(root, probe_dir, variants=("base", "original", "unfiltered"), device="cpu"):
    import numpy as np
    import random
    from .stage4 import contrasts, defective_verbalization, load_meta_models
    records = read_jsonl(root / "data/processed/test.jsonl")
    folds = group_folds([r["group_id"] for r in records])
    models = load_meta_models(root)
    targets = {"rung": [str(r["rung"]) for r in records], "query_type": [r["query_type"] for r in records]}
    rng = random.Random(42)
    shuffled = {k: rng.sample(v, len(v)) for k, v in targets.items()}
    texts = [r["prompt"] for r in records]
    lexical = bag_of_words(texts)
    report = {"folds": FOLDS, "position": "último token do prompt CausalCoT", "baselines": {}, "variants": {}}
    for name, labels in targets.items():
        report["baselines"][name] = {"majority": Counter(labels).most_common(1)[0][1] / len(labels),
                                     "bag_of_words": logistic_cv(lexical, labels, folds, device=device)[0]}
    # H1: sonda da resposta correta nas consultas causais sem enunciado defeituoso
    causal = [i for i, r in enumerate(records) if r["query_type"] in CAUSAL and not defective_verbalization(r)]
    divergent = []
    for i in causal:
        values = contrasts(records[i], models)
        divergent.append((values["associational"] > 0) != (values["causal"] > 0))
    answers = [records[i]["answer"] for i in causal]
    causal_folds = [folds[i] for i in causal]
    for variant in variants:
        path = probe_dir / f"probe-{variant}" / "hidden_last.npy"
        if not path.is_file():
            continue
        hidden = np.load(path).astype(np.float32)
        # Extrações antigas foram salvas em float16: ativações acima de 65504 viraram ±inf. Satura no limite
        # do float16 (a direção do canal se mantém) e registra quantos valores foram afetados por camada.
        saturated = {str(l): int(n) for l, n in enumerate(np.isinf(hidden).sum(axis=(0, 2))) if n}
        hidden = np.nan_to_num(hidden, nan=0.0, posinf=65504.0, neginf=-65504.0)
        meta = json.loads((path.parent / "meta.json").read_text(encoding="utf-8"))
        require(meta["question_ids"] == [r["question_id"] for r in records], f"IDs divergentes em {path}")
        layers = {}
        for layer in range(hidden.shape[1]):
            row = {}
            for name, labels in targets.items():
                row[name] = logistic_cv(hidden[:, layer], labels, folds, device=device)[0]
                row[name + "_control"] = logistic_cv(hidden[:, layer], shuffled[name], folds, device=device)[0]
            acc, predicted = logistic_cv(hidden[causal, layer], answers, causal_folds, device=device)
            div = [p == a for p, a, d in zip(predicted, answers, divergent) if d]
            conv = [p == a for p, a, d in zip(predicted, answers, divergent) if not d]
            row["answer_causal"] = {"accuracy": acc, "convergent": sum(conv) / len(conv), "divergent": sum(div) / len(div),
                                    "divergent_n": len(div)}
            layers[str(layer)] = row
            print(f"{variant} camada {layer}: degrau {row['rung']:.3f} consulta {row['query_type']:.3f} "
                  f"resposta conv/div {row['answer_causal']['convergent']:.2f}/{row['answer_causal']['divergent']:.2f}", flush=True)
        report["variants"][variant] = {"layers": layers, "hidden_sha256": meta["hidden_sha256"], "shape": meta["shape"],
                                       "float16_saturated": saturated}
    write_json(probe_dir / "probing_report.json", report)
    (probe_dir / "probing_report.md").write_text(render(report), encoding="utf-8")
    return report


def render(rep):
    lines = ["# Probing do aluno (último token do prompt CausalCoT)", "",
             f"Regressão logística L2 por camada, validação cruzada em {rep['folds']} partes agrupadas por história–grafo. "
             "Controle: mesma sonda com rótulos permutados. Linha de base lexical: saco de palavras do enunciado.", "",
             "| Alvo | Classe majoritária | Saco de palavras |", "|---|---:|---:|"]
    for name, b in rep["baselines"].items():
        lines.append(f"| {name} | {100 * b['majority']:.1f}% | {100 * b['bag_of_words']:.1f}% |")
    for variant, data in rep["variants"].items():
        lines += ["", f"## {variant}", ""]
        if data.get("float16_saturated"):
            lines += ["Valores saturados no float16 (±inf → ±65504) por camada: " +
                      ", ".join(f"{k}: {v}" for k, v in data["float16_saturated"].items()) + ".", ""]
        lines += [
                  "| Camada | Degrau | Controle | Tipo de consulta | Controle | Resposta causal: convergentes | Divergentes |",
                  "|---:|---:|---:|---:|---:|---:|---:|"]
        for layer, row in data["layers"].items():
            ans = row["answer_causal"]
            lines.append(f"| {layer} | {100 * row['rung']:.1f} | {100 * row['rung_control']:.1f} | {100 * row['query_type']:.1f} | "
                         f"{100 * row['query_type_control']:.1f} | {100 * ans['convergent']:.1f} | {100 * ans['divergent']:.1f} |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["extract", "fit"])
    parser.add_argument("--variant", choices=sorted(ADAPTERS), action="append")
    parser.add_argument("--out", type=Path, default=ROOT / "runs/stage4")
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--device", default=None)
    args = parser.parse_args()
    if args.command == "extract":
        for variant in args.variant or sorted(ADAPTERS):
            print(extract(variant, args.out / f"probe-{variant}", args.batch_size, args.device or "cuda"))
    else:
        rep = fit(ROOT, args.out, tuple(args.variant or ("base", "original", "unfiltered")), args.device or "cpu")
        print(render(rep))


if __name__ == "__main__":
    main()
