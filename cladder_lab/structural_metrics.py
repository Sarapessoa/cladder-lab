"""Distâncias para grafos pequenos; SID exata pela Proposição 2 de Peters (2015)."""

from .dataset import require


def validate_dag(nodes, edges):
    nodes, edges = set(nodes), set(edges)
    require(all(a in nodes and b in nodes and a != b for a, b in edges), "Aresta/nó inválido")
    parents = {node: {a for a, b in edges if b == node} for node in nodes}
    remaining = set(nodes)
    while remaining:
        roots = {node for node in remaining if not (parents[node] & remaining)}
        require(roots, "SID exige DAG; ciclo encontrado")
        remaining -= roots


def descendants(nodes, edges):
    result = {node: {node} for node in nodes}
    changed = True
    while changed:
        changed = False
        for a, b in edges:
            before = len(result[a])
            result[a] |= result[b]
            changed |= before != len(result[a])
    return result


def simple_paths(neighbors, source, target):
    pending = [[source]]
    while pending:
        path = pending.pop()
        if path[-1] == target:
            yield path
            continue
        for node in sorted(neighbors[path[-1]] - set(path), reverse=True):
            pending.append(path + [node])


def path_active(path, edges, adjustment, desc):
    for previous, node, following in zip(path, path[1:], path[2:]):
        collider = (previous, node) in edges and (following, node) in edges
        if collider:
            if not (desc[node] & adjustment):
                return False
        elif node in adjustment:
            return False
    return True


def structural_intervention_distance(nodes, true_edges, estimated_edges):
    """SID(G,H), assimétrica; mesmos nós, DAGs completos (inclusive latentes nomeados).

    Enumera caminhos simples: implementação exata para até 8 nós, sem CPDAGs.
    O conjunto de ajuste é PA_H(X), não os ancestrais nem descendentes em H.
    """
    nodes, truth, estimate = set(nodes), set(true_edges), set(estimated_edges)
    require(len(nodes) <= 8, "Enumeração exata limitada a oito nós")
    validate_dag(nodes, truth)
    validate_dag(nodes, estimate)
    desc = descendants(nodes, truth)
    neighbors = {node: {b if a == node else a for a, b in truth if node in (a, b)} for node in nodes}
    incorrect = []
    for source in sorted(nodes):
        adjustment = {a for a, b in estimate if b == source}
        for target in sorted(nodes - {source}):
            reason = None
            witness = None
            if target in adjustment:
                if target in desc[source]:
                    reason = "estimated_parent_is_true_descendant"
            else:
                for path in simple_paths(neighbors, source, target):
                    causal = all(edge in truth for edge in zip(path, path[1:]))
                    if causal:
                        forbidden = set().union(*(desc[node] for node in path[1:]))
                        if forbidden & adjustment:
                            reason, witness = "adjustment_contains_forbidden_descendant", path
                            break
                    elif path_active(path, truth, adjustment, desc):
                        reason, witness = "unblocked_noncausal_path", path
                        break
            if reason:
                incorrect.append({"intervention": source, "outcome": target, "adjustment": sorted(adjustment),
                                  "reason": reason, "witness_path": witness})
    return {"sid": len(incorrect), "ordered_pairs": len(nodes) * (len(nodes) - 1), "incorrect_pairs": incorrect}


def fixed_label_ged(true_nodes, true_edges, estimated_nodes, estimated_edges):
    """Custo unitário de inserção/remoção de nós e arestas; identidades fixas.

    Não admite renomeação/isomorfismo gratuito. Uma reversão custa 2 operações.
    """
    return len(set(true_nodes) ^ set(estimated_nodes)) + len(set(true_edges) ^ set(estimated_edges))


def levenshtein(a, b):
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        current = [i]
        for j, right in enumerate(b, 1):
            current.append(min(current[-1] + 1, row[j] + 1, row[j - 1] + (left != right)))
        row = current
    return row[-1]


def cladder_public_edge_edit_distance(true_edges, estimated_edges):
    """Reprodução do código público: endpoints ordenados, strings, Levenshtein.

    Não é GED estrutural, não é normalizado e não detecta inversão de uma aresta.
    Os rótulos aqui já estão alinhados; não reproduz os erros lexicais originais.
    """
    truth = {tuple(sorted(edge)) for edge in true_edges}
    estimate = {tuple(sorted(edge)) for edge in estimated_edges}
    return levenshtein(str(sorted(truth)), str(sorted(estimate)))
