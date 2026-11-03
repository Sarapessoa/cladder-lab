"""Parser v3: formato explícito e aliases textuais auditáveis, sem consultar arestas gold."""

import re
from collections import defaultdict


def extract_steps(text):
    # Preferir 'Step N' evita confundir listas numeradas internas com passos novos.
    explicit = re.compile(r"(?im)^\s*[#>*_ ]*Step\s+([1-6])\s*[).:]\s*")
    matches = list(explicit.finditer(text))
    if not matches:
        matches = list(re.finditer(r"(?m)^\s*[#>*_ ]*([1-6])\s*[).:]\s+(?=[A-Za-z])", text))
    if len(matches) != len({match.group(1) for match in matches}):
        return {}
    return {int(match.group(1)): text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
            for i, match in enumerate(matches)}


def lexical_key(value):
    value = re.sub(r"[`*\"'\[\]{}]", "", value).strip().casefold()
    value = re.sub(r"^(?:and\s+)?(?:the\s+|a\s+|an\s+)?", "", value)
    return re.sub(r"[^a-z0-9]", "", value)


def parse_graph(step, reference_names, catalog):
    """Retorna as arestas emitidas. Não recebe respostas, query_type ou gold_graph."""
    lookup = defaultdict(set)
    mechanisms = {}
    for label, name in reference_names.items():
        lookup[lexical_key(name)].add(label)
        mechanisms[(lexical_key(name), label)] = "reference_name"
    for entry in catalog["entries"]:
        targets = [label for label, name in reference_names.items() if lexical_key(name) == lexical_key(entry["canonical_name"])]
        for target in targets:
            for alias in entry["aliases"]:
                lookup[lexical_key(alias)].add(target)
                mechanisms.setdefault((lexical_key(alias), target), "reviewed_alias:" + entry["canonical_name"])
    def resolve_name(value):
        key = lexical_key(value)
        targets = lookup.get(key, set())
        if len(targets) == 1:
            target = next(iter(targets))
            return target, mechanisms.get((key, target), "declared_alias")
        return None, "ambiguous_name" if len(targets) > 1 else "unknown_name"

    declarations = []
    cleaned = step.replace("\\(", "").replace("\\)", "")
    definitions = [(alias, name, match.group(0))
                   for match in re.finditer(r"\b([A-Z](?:_?\d+)?)\s*=\s*([^,;\n]+)", cleaned)
                   for alias, name in [match.groups()]]
    # Ex.: 'liking spicy food (let’s call it S)' e 'the forest being on fire (F)'.
    for match in re.finditer(r"([A-Za-z][A-Za-z ]+?)\s*\(\s*(?:let[’']s call it\s*)?([A-Z](?:_?\d+)?)\s*\)", cleaned):
        name, alias = match.groups()
        definitions.append((alias, name.strip(), match.group(0)))
    for alias, name, evidence in definitions:
        target, mechanism = resolve_name(name)
        if target:
            key = lexical_key(alias)
            lookup[key].add(target)
            mechanisms[(key, target)] = "explicit_model_declaration"
            declarations.append({"alias": alias, "name": name, "canonical_node": target,
                                 "evidence": evidence, "name_alignment": mechanism})

    # A declaração final do próprio modelo prevalece sobre exemplos explicativos anteriores.
    markers = list(re.finditer(r"(?i)(?:so\s+)?(?:the\s+)?causal graph is\s*:?[ \t]*", step))
    graph_text = step[markers[-1].end():] if markers else step
    selection = "after_explicit_graph_marker" if markers else "whole_step_1"
    fenced = re.findall(r"```[^\n]*\n(.*?)```", graph_text, re.DOTALL)
    candidates = [value for value in fenced if "->" in value or "→" in value]
    if len(candidates) > 1:
        return {"status": "ambiguous_graph_blocks", "selected_text": graph_text}
    if candidates:
        graph_text = candidates[0]
        selection += "/fenced_block"
    edges, aligned, unresolved = set(), [], []
    for segment in re.split(r"[,;\n]", graph_text.replace("→", "->")):
        if "->" not in segment:
            continue
        parts = segment.split("->")
        parts[0] = re.sub(r"^\s*[-•]\s*", "", parts[0])
        if ":" in parts[0]:
            parts[0] = parts[0].rsplit(":", 1)[-1]
        resolved = []
        for part in parts:
            value = part.strip().strip('`*"\' .')
            target, mechanism = resolve_name(value)
            if target is None and re.search(r"\s+\(.*\)\s*$", value):
                value_without_note = re.sub(r"\s+\(.*\)\s*$", "", value)
                target, mechanism = resolve_name(value_without_note)
                if target:
                    mechanism += "/trailing_annotation_removed"
            if target is None:
                unresolved.append({"text": value, "reason": mechanism, "segment": segment.strip()})
            else:
                aligned.append({"text": value, "canonical_node": target, "method": mechanism})
            resolved.append(target)
        if all(node is not None for node in resolved):
            edges.update(zip(resolved, resolved[1:]))
    result = {"selection": selection, "selected_text": graph_text.strip(), "declarations": declarations,
              "alignments": aligned, "edges": [list(edge) for edge in sorted(edges)]}
    if unresolved:
        return {**result, "status": "unresolved_nodes_or_format", "unresolved": unresolved}
    if not edges:
        return {**result, "status": "missing_edges"}
    return {**result, "status": "parsed"}
