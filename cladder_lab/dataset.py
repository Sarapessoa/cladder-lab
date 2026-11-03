"""Pipeline sem dependências externas. Não executa inferência ou treinamento."""

import csv
import hashlib
import io
import json
import math
import platform
import random
import re
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path


STORY_TYPES = ("commonsense", "anticommonsense", "nonsense")
PROPERTY_TYPES = {"easy": "commonsense", "hard": "commonsense",
                  "commonsense": "commonsense", "anticommonsense": "anticommonsense",
                  "nonsense": "nonsense"}
STRATA = tuple((rung, story) for rung in (1, 2, 3) for story in STORY_TYPES)
QUERY_RUNGS = {"marginal": 1, "correlation": 1, "exp_away": 1, "ate": 2,
               "backadj": 2, "collider_bias": 2, "ett": 3, "nde": 3,
               "nie": 3, "det-counterfactual": 3}
INPUT_FIELDS = ("question_id", "background", "given_info", "question")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalized_text(text):
    return " ".join(text.split())


def input_hash(text):
    return digest(normalized_text(text).encode("utf-8"))


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def write_jsonl(path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for row in records:
            stream.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")


def read_jsonl(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def fetch_source(spec, raw_dir, offline=False):
    path = raw_dir / spec["filename"]
    if path.exists():
        content = path.read_bytes()
    else:
        require(not offline, f"Fonte local ausente: {path}")
        request = urllib.request.Request(spec["url"], headers={"User-Agent": "cladder-lab/1"})
        with urllib.request.urlopen(request, timeout=120) as response:
            content = response.read()
    require(digest(content) == spec["sha256"], f"SHA-256 divergente: {path}; fonte não utilizada")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return content


def graph_edges(graph):
    edges = []
    for part in graph.split(","):
        match = re.fullmatch(r"\s*(X|Y|V\d+)\s*->\s*(X|Y|V\d+)\s*", part)
        require(match is not None, f"Aresta inválida: {part!r}")
        edges.append(match.groups())
    require(len(set(edges)) == len(edges), "Arestas repetidas")
    return sorted(edges)


def validate_graph(graph, mapping):
    edges = graph_edges(graph)
    nodes = set(mapping)
    require(all(a in nodes and b in nodes for a, b in edges), "Nó ausente do mapeamento")
    require("X" in nodes and "Y" in nodes, "Tratamento/desfecho ausente")
    require(len(set(mapping.values())) == len(mapping), "Mapeamento não bijetivo")
    indegree = {node: 0 for node in nodes}
    children = defaultdict(list)
    for a, b in edges:
        indegree[b] += 1
        children[a].append(b)
    queue = sorted(node for node in nodes if indegree[node] == 0)
    visited = 0
    while queue:
        node = queue.pop()
        visited += 1
        for child in children[node]:
            indegree[child] -= 1
            if indegree[child] == 0:
                queue.append(child)
    require(visited == len(nodes), "Grafo contém ciclo")
    return ",".join(f"{a}->{b}" for a, b in edges)


def reasoning_available(value):
    if value is None:
        return False
    if isinstance(value, dict):
        return any(reasoning_available(v) for v in value.values())
    tokens = str(value).lower().split()
    return bool(tokens) and not all(token in {"nan", "none", "null", "n/a"} for token in tokens)


def load_records(csv_content, archive_content, archive_spec):
    rows = list(csv.DictReader(io.StringIO(csv_content.decode("utf-8-sig"))))
    with zipfile.ZipFile(io.BytesIO(archive_content)) as archive:
        questions = json.loads(archive.read(archive_spec["questions_member"]))
        models = json.loads(archive.read(archive_spec["models_member"]))
    questions_by_id = {str(row["question_id"]): row for row in questions}
    models_by_id = {row["model_id"]: row for row in models}
    require(len(questions_by_id) == len(questions), "IDs repetidos no JSON oficial")
    require(len(models_by_id) == len(models), "IDs de modelo repetidos")
    require(len({row["id"] for row in rows}) == len(rows), "IDs repetidos no CSV")
    require({row["id"] for row in rows} == set(questions_by_id), "CSV e JSON com IDs distintos")
    records = []
    for row in rows:
        question = questions_by_id[row["id"]]
        meta = question["meta"]
        model = models_by_id[meta["model_id"]]
        prompt = " ".join([model["background"], question["given_info"], question["question"]])
        require(normalized_text(row["prompt"]) == normalized_text(prompt),
                f"Enunciado divergente no ID {row['id']}; não conciliar apenas por ID")
        require(row["label"] == question["answer"], f"Gabarito divergente: {row['id']}")
        require(row["label"] in {"yes", "no"}, "Gabarito não binário")
        for field in ("rung", "query_type", "story_id", "graph_id", "formal_form"):
            require(str(meta[field]) == row[field], f"Metadado divergente: {row['id']}/{field}")
        for field in ("story_id", "graph_id"):
            require(model[field] == meta[field], f"Modelo incompatível: {row['id']}/{field}")
        require(QUERY_RUNGS[row["query_type"]] == int(row["rung"]), "Degrau incompatível")
        mapping = {key[:-4]: value for key, value in model["variable_mapping"].items()
                   if re.fullmatch(r"(?:X|Y|V\d+)name", key)}
        graph = validate_graph(model["structure"], mapping)
        available = reasoning_available(question.get("reasoning"))
        require(available == reasoning_available(row["reasoning"]), "Ausência de reasoning divergente")
        reasoning = question.get("reasoning") if available else None
        if reasoning and reasoning.get("step1"):
            require(graph_edges(reasoning["step1"]) == graph_edges(graph), "Grafo do reasoning divergente")
        story_type = PROPERTY_TYPES[row["question_property"]]
        expected_type = ("nonsense" if model.get("nonsense") else
                         "anticommonsense" if model.get("anticommonsense") else "commonsense")
        require(story_type == expected_type, f"Tipo de história divergente: {row['id']}")
        records.append({
            "question_id": int(row["id"]), "desc_id": question["desc_id"],
            "source": "cladder-v1.5-balanced", "rung": int(row["rung"]),
            "story_type": story_type, "question_property": row["question_property"],
            "query_type": row["query_type"], "story_id": row["story_id"],
            "graph_id": row["graph_id"], "model_id": meta["model_id"],
            "group_id": json.dumps([row["story_id"], row["graph_id"]], separators=(",", ":")),
            "background": model["background"], "given_info": question["given_info"],
            "question": question["question"], "prompt": prompt, "input_sha256": input_hash(prompt),
            "answer": row["label"], "gold_graph": graph, "canonical_mapping": mapping,
            "mapping_details": "; ".join(f"{key}={mapping[key]}" for key in sorted(mapping, key=lambda k: (k not in ('X', 'Y'), k))),
            "formal_form": row["formal_form"], "reasoning_available": available,
            "reasoning": reasoning, "meta": meta,
        })
    return sorted(records, key=lambda row: row["question_id"])


def deduplicate(records):
    grouped = defaultdict(list)
    for row in records:
        grouped[row["input_sha256"]].append(row)
    unique, aliases = [], []
    invariant_fields = ("answer", "rung", "story_type", "query_type", "group_id",
                        "gold_graph", "canonical_mapping")
    for members in grouped.values():
        members = sorted(members, key=lambda row: row["question_id"])
        representative = members[0]
        for other in members[1:]:
            for field in invariant_fields:
                require(other[field] == representative[field],
                        f"Entradas idênticas com {field} divergente: {representative['question_id']}/{other['question_id']}")
        result = dict(representative)
        result["source_question_ids"] = [row["question_id"] for row in members]
        result["source_question_properties"] = sorted({row["question_property"] for row in members})
        unique.append(result)
        if len(members) > 1:
            aliases.append({"retained_id": result["question_id"], "input_sha256": result["input_sha256"],
                            "source_question_ids": result["source_question_ids"],
                            "source_question_properties": result["source_question_properties"]})
    return sorted(unique, key=lambda row: row["question_id"]), sorted(aliases, key=lambda row: row["retained_id"])


def stratum(row):
    return row["rung"], row["story_type"]


def proportional_sample(pool, count, rng):
    """Cotas proporcionais por consulta; ao menos um item por consulta disponível."""
    by_query = defaultdict(list)
    for row in pool:
        by_query[row["query_type"]].append(row)
    keys = sorted(by_query)
    require(len(keys) <= count <= len(pool), "Amostra incompatível com o estrato")
    ideal = {key: count * len(by_query[key]) / len(pool) for key in keys}
    quotas = {key: max(1, int(ideal[key])) for key in keys}
    while sum(quotas.values()) > count:
        key = max((key for key in keys if quotas[key] > 1), key=lambda key: (quotas[key] - ideal[key], key))
        quotas[key] -= 1
    while sum(quotas.values()) < count:
        key = max((key for key in keys if quotas[key] < len(by_query[key])), key=lambda key: (ideal[key] - quotas[key], key))
        quotas[key] += 1
    return [row for key in keys for row in rng.sample(by_query[key], quotas[key])]


def stratified_sample(pool, per_stratum, rng):
    cells = defaultdict(list)
    for row in pool:
        cells[stratum(row)].append(row)
    if any(len(cells[cell]) < per_stratum for cell in STRATA):
        return None
    return sorted([row for cell in STRATA for row in proportional_sample(cells[cell], per_stratum, rng)],
                  key=lambda row: row["question_id"])


def make_splits(records, config):
    rng = random.Random(config["seed"])
    groups_by_graph = defaultdict(set)
    for row in records:
        groups_by_graph[row["graph_id"]].add(row["group_id"])
    expected_queries = {row["query_type"] for row in records}
    expected_graphs = set(groups_by_graph)
    for attempt in range(1, config["max_split_attempts"] + 1):
        assignment = {}
        for graph in sorted(groups_by_graph):
            groups = sorted(groups_by_graph[graph])
            rng.shuffle(groups)
            n_test = max(1, math.ceil(len(groups) * config["test_group_fraction"]))
            n_val = max(1, math.ceil(len(groups) * config["validation_group_fraction"]))
            require(n_test + n_val < len(groups), f"Grupos insuficientes para três partições: {graph}")
            for index, group in enumerate(groups):
                assignment[group] = "test" if index < n_test else "validation" if index < n_test + n_val else "train"
        pools = {name: [row for row in records if assignment[row["group_id"]] == name]
                 for name in ("train", "validation", "test")}
        test = stratified_sample(pools["test"], config["test_per_stratum"], rng)
        validation = stratified_sample(pools["validation"], config["validation_per_stratum"], rng)
        if test is None or validation is None:
            continue
        splits = {"train": pools["train"], "validation": validation, "test": test}
        if any({row["query_type"] for row in part} != expected_queries or
               {row["graph_id"] for row in part} != expected_graphs or
               {stratum(row) for row in part} != set(STRATA) for part in splits.values()):
            continue
        selected = {row["question_id"] for part in splits.values() for row in part}
        unused = [{**row, "reserved_for": assignment[row["group_id"]]} for row in records
                  if row["question_id"] not in selected]
        return splits, unused, assignment, attempt
    raise ValueError("Não foi possível atender às cotas sem vazamento; não relaxar os critérios silenciosamente")


def model_input(record, with_mapping=False):
    """Allowlist: nunca serializar o registro enriquecido inteiro como prompt."""
    result = {field: record[field] for field in INPUT_FIELDS}
    if with_mapping:
        result["mapping_details"] = record["mapping_details"]
    return result


def summarize(records):
    return {
        "items": len(records), "groups": len({row["group_id"] for row in records}),
        "reasoning_available": sum(row["reasoning_available"] for row in records),
        **{field: dict(sorted(Counter(str(row[field]) for row in records).items()))
           for field in ("rung", "story_type", "query_type", "graph_id", "answer")},
        "strata": [{"rung": rung, "story_type": story,
                    "items": sum(stratum(row) == (rung, story) for row in records)} for rung, story in STRATA],
    }


def write_report(reports_dir, stats, config, attempt):
    lines = ["# Etapa 1: relatório dos dados", "",
             "Gerado por `python -m cladder_lab prepare`. Fontes fixadas em [config/dataset.json](../config/dataset.json).", "",
             "## Partições", "",
             "| Conjunto | Itens | Grupos história–grafo | Explicação presente | Sim | Não |",
             "|---|---:|---:|---:|---:|---:|"]
    for name in ("original", "deduplicated", "train", "validation", "test", "reserved"):
        row = stats[name]
        lines.append(f"| {name} | {row['items']} | {row['groups']} | {row['reasoning_available']} | {row['answer'].get('yes', 0)} | {row['answer'].get('no', 0)} |")
    lines.extend(["", "Os grupos de `reserved` já pertencem a teste ou validação: não são grupos adicionais e não podem alimentar o treino.",
                  "Explicação presente não significa explicação matematicamente validada.", "",
                  "## Estratificação", "", "| Degrau | História | Treino | Validação | Teste |",
                  "|---|---|---:|---:|---:|"])
    for index, (rung, story) in enumerate(STRATA):
        counts = [stats[name]["strata"][index]["items"] for name in ("train", "validation", "test")]
        lines.append(f"| {rung} | {story} | {counts[0]} | {counts[1]} | {counts[2]} |")
    for field, label in (("query_type", "Tipos de consulta"), ("graph_id", "Tipos de grafo")):
        lines.extend(["", f"## {label}", "", "| Tipo | Original | Após deduplicação | Treino | Validação | Teste |",
                      "|---|---:|---:|---:|---:|---:|"])
        for key in sorted(stats["original"][field]):
            counts = [stats[name][field].get(key, 0) for name in ("original", "deduplicated", "train", "validation", "test")]
            lines.append(f"| {key} | " + " | ".join(map(str, counts)) + " |")
    lines.extend(["", "## Método e verificações", "",
                  f"- Semente: {config['seed']}. Primeira divisão viável encontrada na tentativa {attempt}.",
                  "- CSV e JSON oficiais conciliados por ID, enunciado, gabarito e metadados. Não houve divergência.",
                  "- `easy`, `hard` e `commonsense` agrupados como senso comum, preservando as propriedades originais.",
                  "- Duplicatas definidas pelo enunciado completo após normalizar somente espaços; conserva-se o menor ID e todos os aliases.",
                  "- Conflitos de gabarito, categoria, consulta, grafo ou mapeamento entre duplicatas interrompem a preparação.",
                  "- Grupos definidos por `(story_id, graph_id)`, reunindo as variantes da mesma família de história.",
                  f"- Reserva de grupos por tipo de grafo: {config['test_group_fraction']:.0%} para teste e {config['validation_group_fraction']:.0%} para validação, arredondando para cima. Restante para treino.",
                  "- Dentro de cada estrato, cotas proporcionais aos tipos de consulta disponíveis, com ao menos um item por consulta presente.",
                  "- São exigidos os dez tipos de consulta e os dez tipos de grafo em cada partição. Nenhuma resposta de LLM foi usada na seleção.",
                  "- Verificados: cotas, conservação dos registros, ausência de sobreposição por ID/enunciado/grupo, DAGs e mapeamentos.",
                  "- Entradas exportadas por lista permitida de campos, sem gabarito, reasoning ou metadados de referência.",
                  "- O manifesto registra hashes dos artefatos e a versão do Python. Execute `verify` após transportar os arquivos.", "",
                  "## Limitações e pendências", "",
                  "- A deduplicação altera a distribuição original, principalmente de `backadj`. Comparações com artigos devem declarar esse protocolo.",
                  "- Presença de reasoning e correspondência do grafo não certificam a correção das fórmulas e cálculos originais.",
                  "- Rótulos V1–V3 são identidades oficiais de nós; não se impõe um papel causal universal a cada rótulo.",
                  "- Este é o subconjunto do projeto, não a reprodução literal dos 900 exemplos históricos da professora.",
                  "- Candidatos e configurações estão em [modelos e recursos](../docs/modelos-e-recursos.md). Faltam teto de orçamento, VRAM, piloto, integrantes e as condições de prompt não enumeradas.", ""])
    (reports_dir / "dataset_report.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    labels = {"train": "Treino", "validation": "Validação", "test": "Teste", "reserved": "Reserva"}
    maximum = max(stats[name]["items"] for name in labels)
    chart_rows = []
    for index, (name, label) in enumerate(labels.items(), 1):
        count = stats[name]["items"]
        chart_rows.append(f'<div class="row"><span>{label}</span><div class="track"><div class="bar" '
                          f'style="width:{count / maximum * 100:.3f}%;background:var(--chart-{index})"></div></div>'
                          f'<strong>{count:,}</strong></div>'.replace(",", "."))
    html = '''<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><style>
*{box-sizing:border-box}body{margin:0;color:var(--foreground);font-family:var(--font-sans)}
.row{display:grid;grid-template-columns:90px 1fr 60px;gap:12px;align-items:center;margin:0 0 14px;font-size:14px}
.track{height:26px;background:var(--secondary);border-radius:4px;overflow:hidden}.bar{height:26px}
strong{text-align:right;font-variant-numeric:tabular-nums}.note{font-size:13px;color:var(--muted-foreground);line-height:1.6}
@media(max-width:420px){.row{grid-template-columns:70px 1fr 50px;gap:8px}}
</style></head><body><div role="img" aria-label="Itens únicos: treino 4779, validação 180, teste 900, reserva 3058.">
''' + "\n".join(chart_rows) + '''</div><p class="note">A reserva reúne itens dos grupos de teste e validação que não entraram nas amostras. Eles ficam fora do treino para impedir vazamento.</p></body></html>'''
    # O texto acessível acompanha mudanças nas cotas e nas fontes.
    accessible = "; ".join(f"{label}: {stats[name]['items']}" for name, label in labels.items())
    html = html.replace("Itens únicos: treino 4779, validação 180, teste 900, reserva 3058.", accessible)
    (reports_dir / "partition_chart.html").write_text(html, encoding="utf-8", newline="\n")


def validate_splits(splits, unused, records, config, assignment):
    require(set(splits) == {"train", "validation", "test"}, "Partições inesperadas")
    seen = {field: set() for field in ("question_id", "input_sha256", "group_id")}
    all_ids = []
    for name, part in splits.items():
        require(part, f"Partição vazia: {name}")
        for field in seen:
            values = {row[field] for row in part}
            require(not seen[field] & values, f"Vazamento entre partições: {field}")
            seen[field].update(values)
            if field != "group_id":
                require(len(values) == len(part), f"Duplicação interna: {name}/{field}")
        require(all(assignment[row["group_id"]] == name for row in part), "Grupo em partição incorreta")
        require({row["query_type"] for row in part} == set(QUERY_RUNGS), f"Consultas ausentes: {name}")
        require({row["graph_id"] for row in part} == {row["graph_id"] for row in records}, f"Grafos ausentes: {name}")
        require({stratum(row) for row in part} == set(STRATA), f"Estratos ausentes: {name}")
        if name != "train":
            count = config[f"{name}_per_stratum"]
            require(Counter(stratum(row) for row in part) == Counter({cell: count for cell in STRATA}), f"Cotas incorretas: {name}")
        all_ids.extend(row["question_id"] for row in part)
    all_ids.extend(row["question_id"] for row in unused)
    require(len(all_ids) == len(set(all_ids)) == len(records), "Partições não conservam o universo deduplicado")
    require(set(all_ids) == {row["question_id"] for row in records}, "IDs perdidos ou inventados")
    require(not {row["group_id"] for row in unused} & {row["group_id"] for row in splits["train"]}, "Reserva vazou para treino")
    require(all(row["reserved_for"] in {"test", "validation"} and
                row["reserved_for"] == assignment[row["group_id"]] for row in unused), "Reserva inconsistente")
    for row in records:
        require(row["group_id"] == json.dumps([row["story_id"], row["graph_id"]], separators=(",", ":")), "Identidade do grupo inconsistente")
        require(row["answer"] in {"yes", "no"}, "Gabarito não binário")
        require(QUERY_RUNGS[row["query_type"]] == row["rung"], "Degrau incompatível")
        require(all(PROPERTY_TYPES[prop] == row["story_type"] for prop in row["source_question_properties"]), "Tipo de história inconsistente")
        require(input_hash(row["prompt"]) == row["input_sha256"], "Hash de entrada incorreto")
        require(normalized_text(row["prompt"]) == normalized_text(" ".join(row[key] for key in INPUT_FIELDS[1:])), "Prompt inconsistente")
        validate_graph(row["gold_graph"], row["canonical_mapping"])
        require(row["reasoning_available"] == reasoning_available(row["reasoning"]), "Indicador de reasoning incorreto")
    return {"passed": True, "test_items": len(splits["test"]), "validation_items": len(splits["validation"]),
            "train_items": len(splits["train"]), "reserved_items": len(unused),
            "group_overlap": 0, "input_overlap": 0, "id_overlap": 0}


def prepare(config_path, raw_dir, output_dir, reports_dir, offline=False):
    config = json.loads(config_path.read_text(encoding="utf-8"))
    validate_config(config)
    sources = {name: fetch_source(spec, raw_dir, offline) for name, spec in config["sources"].items()}
    original = load_records(sources["csv"], sources["archive"], config["sources"]["archive"])
    records, aliases = deduplicate(original)
    splits, unused, assignment, attempt = make_splits(records, config)
    validation = validate_splits(splits, unused, records, config, assignment)
    write_jsonl(output_dir / "all.jsonl", records)
    write_jsonl(output_dir / "reserved.jsonl", unused)
    for name, rows in splits.items():
        write_jsonl(output_dir / f"{name}.jsonl", rows)
        write_jsonl(output_dir / "inputs" / f"{name}.jsonl", [model_input(row) for row in rows])
        write_json(output_dir / "ids" / f"{name}.json", [row["question_id"] for row in rows])
    write_json(output_dir / "duplicate_aliases.json", aliases)
    write_json(output_dir / "group_assignments.json", assignment)
    stats = {"original": summarize(original), "deduplicated": summarize(records),
             **{name: summarize(rows) for name, rows in splits.items()}, "reserved": summarize(unused)}
    write_json(reports_dir / "statistics.json", stats)
    write_json(reports_dir / "validation.json", validation)
    write_report(reports_dir, stats, config, attempt)
    reports_dir.mkdir(parents=True, exist_ok=True)
    with (reports_dir / "statistics.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["partition", "dimension", "category", "count"])
        for name, summary in stats.items():
            for field in ("rung", "story_type", "query_type", "graph_id", "answer"):
                writer.writerows((name, field, key, count) for key, count in summary[field].items())
            writer.writerows((name, "rung_story_type", f"{cell['rung']}:{cell['story_type']}", cell["items"]) for cell in summary["strata"])
            writer.writerow([name, "reasoning_available", "true", summary["reasoning_available"]])
            writer.writerow([name, "reasoning_available", "false", summary["items"] - summary["reasoning_available"]])
    manifest = {"schema_version": 1, "python_version": platform.python_version(),
                "implementation_sha256": {path.name: digest(path.read_bytes()) for path in sorted(Path(__file__).parent.glob("*.py"))},
                "config": config, "config_sha256": digest(config_path.read_bytes()),
                "split_attempt": attempt, "validation": validation,
                "outputs": {str(path.relative_to(output_dir)).replace("\\", "/"): digest(path.read_bytes())
                            for path in sorted(output_dir.rglob("*")) if path.is_file() and path.name != "manifest.json"}}
    write_json(output_dir / "manifest.json", manifest)
    return verify_outputs(output_dir, config_path)


def validate_config(config):
    for key in ("seed", "test_per_stratum", "validation_per_stratum", "max_split_attempts"):
        require(type(config[key]) is int, f"{key} deve ser inteiro")
    for key in ("test_per_stratum", "validation_per_stratum", "max_split_attempts"):
        require(config[key] > 0, f"{key} deve ser positivo")
    fractions = [config[key] for key in ("test_group_fraction", "validation_group_fraction")]
    require(all(0 < value < 1 for value in fractions) and sum(fractions) < 1,
            "Frações de grupos devem reservar espaço para treino")


def verify_outputs(output_dir, config_path):
    manifest = json.loads((output_dir / "manifest.json").read_text(encoding="utf-8"))
    require(digest(config_path.read_bytes()) == manifest["config_sha256"], "Configuração difere do manifesto")
    for name, expected in manifest["implementation_sha256"].items():
        require(digest((Path(__file__).parent / name).read_bytes()) == expected, f"Implementação alterada: {name}; execute prepare")
    for relative, expected in manifest["outputs"].items():
        require(digest((output_dir / relative).read_bytes()) == expected, f"Artefato alterado: {relative}")
    config = manifest["config"]
    records = read_jsonl(output_dir / "all.jsonl")
    splits = {name: read_jsonl(output_dir / f"{name}.jsonl") for name in ("train", "validation", "test")}
    unused = read_jsonl(output_dir / "reserved.jsonl")
    assignment = json.loads((output_dir / "group_assignments.json").read_text(encoding="utf-8"))
    result = validate_splits(splits, unused, records, config, assignment)
    index = {row["question_id"]: row for row in records}
    for row in unused:
        original = {key: value for key, value in row.items() if key != "reserved_for"}
        require(index[row["question_id"]] == original, "Registro reservado difere do universo")
    for name, rows in splits.items():
        require(all(index[row["question_id"]] == row for row in rows), f"Registro de {name} difere do universo")
        inputs = read_jsonl(output_dir / "inputs" / f"{name}.jsonl")
        require(inputs == [model_input(row) for row in rows], f"Entrada contém campos indevidos: {name}")
        ids = json.loads((output_dir / "ids" / f"{name}.json").read_text(encoding="utf-8"))
        require(ids == [row["question_id"] for row in rows], f"Lista de IDs divergente: {name}")
    return result
