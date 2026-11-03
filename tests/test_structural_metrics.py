"""Validação independente: exemplos publicados e oráculo probabilístico exato."""

import itertools
import random
import unittest
from fractions import Fraction

from cladder_lab.structural_metrics import (cladder_public_edge_edit_distance,
    fixed_label_ged, levenshtein, structural_intervention_distance, validate_dag)


def all_dags(nodes):
    possible = [(a, b) for a in nodes for b in nodes if a != b]
    for bits in itertools.product((False, True), repeat=len(possible)):
        edges = {edge for edge, selected in zip(possible, bits) if selected}
        try:
            validate_dag(nodes, edges)
        except ValueError:
            continue
        yield edges


def binary_interventions(nodes, edges, seed):
    """BN positiva de três variáveis; calcula distribuições por enumeração, não por caminhos."""
    rng = random.Random(seed)
    parents = {node: tuple(sorted(a for a, b in edges if b == node)) for node in nodes}
    cpt = {node: {values: Fraction(rng.randrange(1, 97), 97)
                  for values in itertools.product((0, 1), repeat=len(parents[node]))} for node in nodes}
    states = list(itertools.product((0, 1), repeat=len(nodes)))
    position = {node: i for i, node in enumerate(nodes)}
    def joint(intervention=None):
        result = {}
        for state in states:
            mass = Fraction(1)
            for node in nodes:
                value = state[position[node]]
                if intervention and node == intervention[0]:
                    mass *= int(value == intervention[1])
                else:
                    prob = cpt[node][tuple(state[position[parent]] for parent in parents[node])]
                    mass *= prob if value else 1 - prob
            result[state] = mass
        return result
    observational = joint()
    marginal_cache = {}
    def marginal(assignments):
        key = tuple(sorted(assignments.items()))
        if key not in marginal_cache:
            marginal_cache[key] = sum((mass for state, mass in observational.items()
                                       if all(state[position[n]] == value for n, value in key)), Fraction(0))
        return marginal_cache[key]
    truth = {(source, target, value): sum((mass for state, mass in joint((source, value)).items()
                                         if state[position[target]] == 1), Fraction(0))
             for source in nodes for target in nodes if source != target for value in (0, 1)}
    # Todos os conjuntos de ajuste possíveis, incluindo o caso de um outcome ser pai estimado.
    wrong = {}
    for source in nodes:
        others = [node for node in nodes if node != source]
        for bits in itertools.product((False, True), repeat=len(others)):
            adjustment = tuple(node for node, selected in zip(others, bits) if selected)
            for target in others:
                incorrect = False
                for value in (0, 1):
                    if target in adjustment:
                        inferred = marginal({target: 1})
                    else:
                        inferred = Fraction(0)
                        for values in itertools.product((0, 1), repeat=len(adjustment)):
                            z = dict(zip(adjustment, values))
                            condition = {**z, source: value}
                            inferred += marginal({**condition, target: 1}) / marginal(condition) * marginal(z)
                    incorrect |= inferred != truth[source, target, value]
                wrong[source, target, frozenset(adjustment)] = incorrect
    return wrong


class StructuralMetricTests(unittest.TestCase):
    def test_published_peters_buhlmann_example_0_and_8(self):
        nodes = set("ABCDE")
        true = {("A", "B"), ("A", "C"), ("A", "D"), ("A", "E"), ("B", "C"), ("B", "D"), ("B", "E")}
        self.assertEqual(structural_intervention_distance(nodes, true, true | {("C", "D")})["sid"], 0)
        self.assertEqual(structural_intervention_distance(nodes, true, (true - {("A", "B")}) | {("B", "A")})["sid"], 8)

    def test_sid_is_asymmetric_and_not_just_reachability(self):
        self.assertEqual(structural_intervention_distance("AB", {("A", "B")}, set())["sid"], 1)
        self.assertEqual(structural_intervention_distance("AB", set(), {("A", "B")})["sid"], 0)
        self.assertEqual(structural_intervention_distance("AB", {("A", "B")}, {("B", "A")})["sid"], 2)

    def test_invalid_dags_and_unknown_nodes_are_rejected(self):
        for estimate in ({("A", "B"), ("B", "A")}, {("A", "C")}, {("A", "A")}):
            with self.assertRaises(ValueError):
                structural_intervention_distance("AB", {("A", "B")}, estimate)

    def test_child_off_causal_path_is_a_valid_adjustment(self):
        # X->Z não torna Z automaticamente proibido para o efeito X->Y.
        result = structural_intervention_distance("XYZ", {("X", "Y"), ("X", "Z")}, {("Z", "X"), ("X", "Y")})
        bad_pairs = {(row["intervention"], row["outcome"]) for row in result["incorrect_pairs"]}
        self.assertNotIn(("X", "Y"), bad_pairs)

    def test_conditioning_on_collider_descendant_opens_a_noncausal_path(self):
        truth = {("A", "C"), ("B", "C"), ("C", "D")}
        estimate = {("D", "A")}
        result = structural_intervention_distance("ABCD", truth, estimate)
        pair = next(row for row in result["incorrect_pairs"] if row["intervention"] == "A" and row["outcome"] == "B")
        self.assertEqual(pair["reason"], "unblocked_noncausal_path")

    def test_625_dag_pairs_against_exact_binary_distribution_oracle(self):
        nodes = tuple("ABC")
        dags = list(all_dags(nodes))
        self.assertEqual(len(dags), 25)
        checked = 0
        for truth in dags:
            oracles = [binary_interventions(nodes, truth, seed) for seed in (7, 19, 43)]
            for estimate in dags:
                oracle_pairs = set()
                for source in nodes:
                    adjustment = frozenset(a for a, b in estimate if b == source)
                    for target in nodes:
                        if source != target and any(oracle[source, target, adjustment] for oracle in oracles):
                            oracle_pairs.add((source, target))
                result = structural_intervention_distance(nodes, truth, estimate)
                actual = {(row["intervention"], row["outcome"]) for row in result["incorrect_pairs"]}
                self.assertEqual(actual, oracle_pairs, (truth, estimate))
                self.assertEqual(result["sid"] == 0, truth <= estimate)
                self.assertLessEqual(result["sid"], 6)
                checked += 1
        self.assertEqual(checked, 625)

    def test_ged_preserves_directions_while_legacy_distance_does_not(self):
        truth = {("X", "Y")}; reverse = {("Y", "X")}
        self.assertEqual(fixed_label_ged("XY", truth, "XY", reverse), 2)
        self.assertEqual(cladder_public_edge_edit_distance(truth, reverse), 0)
        self.assertEqual(fixed_label_ged("XY", truth, "XYZ", truth | {("Y", "Z")}), 2)

    def test_legacy_levenshtein_known_cases(self):
        self.assertEqual(levenshtein("kitten", "sitting"), 3)
        self.assertEqual(levenshtein("", "abc"), 3)
        self.assertEqual(cladder_public_edge_edit_distance({("X", "V3"), ("Y", "V3")},
                                                          {("X", "V3"), ("Y", "V3"), ("X", "Y")}), 12)
